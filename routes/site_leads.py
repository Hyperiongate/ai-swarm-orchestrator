"""
AI SWARM ORCHESTRATOR — Site Leads: sign-up screening, lead record, notifications
File: routes/site_leads.py
Created: December 22, 2026
Last Updated: December 22, 2026
Author: Claude for Jim @ Shiftwork Solutions LLC

CHANGE LOG:
    2026-12-22  Initial build, per Jim. Three things he asked for:
                1. Stronger protection against bots signing up.
                2. An email to him every time a real person signs up for the
                   newsletter or gives an email to download a guide.
                3. Every one of those saved in one place he can open easily.

PURPOSE:
    One module that every email-collecting form on shift-work.com goes through.

    A. SCREENING (screen_signup). Refuses requests that cannot have come from a
       person using a shift-work.com page:
         - no Origin/Referer, or one that is not a shift-work.com page
         - a missing or malformed User-Agent (for example one wrapped in quotes,
           which is what the December 2026 bot sends)
         - a Gmail address with three or more dots in the name (a.b.c.d@gmail.com)
         - for the guide form only: a missing or stale "timestamp" field
       A refused request is answered with the same "thank you" a real one gets,
       so the sender learns nothing, and is written to signup_rejections.
       Screening FAILS OPEN: if screening itself errors, the sign-up is accepted.

    B. LEAD RECORD (site_leads table). Every accepted newsletter sign-up and
       every accepted guide download is one row: who, what, when, which page,
       and whether a page visit was seen from the same address beforehand.
       This is separate from newsletter_subscribers, which stays the list of
       people who agreed to the newsletter. A guide download with the
       newsletter box unticked is a lead but is NOT added to that list.

    C. NOTIFICATION (notify_lead). Each new lead is emailed to Jim through the
       same Formspree form the contact form uses (FORMSPREE_FORM_ID). The
       subject always starts with "Website lead:" so the daily tracker's
       morning task can find these emails and file them on its Leads tab.
       Sent from a background thread: a slow or failed Formspree call never
       delays or fails the visitor's request. Set LEAD_NOTIFY_ENABLED=false in
       Render to switch the emails off.

ENDPOINTS:
    POST /api/site-leads/guide-download          PUBLIC (listed in swarm_security.py)
        Body: { email, guide, newsletter_opt_in, page_url?, honeypot, timestamp }
        Returns 201 (saved), 200 (same person, same guide, already saved today),
                400 (bad email / submitted too fast), 403 (blocked IP), 429.
    GET  /site-leads                           admin page: table of leads
    GET  /api/site-leads?limit=200                admin: leads as JSON
    GET  /api/site-leads/export.csv               admin: leads as a spreadsheet file
    GET  /api/site-leads/rejections?limit=100     admin: what the screen refused

    (These addresses start with /api/site-leads and /site-leads because
    /api/leads already belongs to the proactive agent in routes/proactive.py.)

USED BY:
    routes/newsletter.py subscribe() calls screen_signup(), log_rejection(),
    record_lead() and notify_lead(). This file imports the shared helpers
    (IP, user agent, email validation, CORS) from routes/newsletter.py; the
    import in the other direction is done inside the function, so there is no
    circular import at start-up.

TABLES (created by migrations/migration_009_site_leads.py):
    site_leads, signup_rejections

GOLDEN RULES FOLLOWED:
    - All SQL uses %s placeholders via db_engine.py; never imports sqlite3
    - Uses RETURNING id (not lastrowid)
    - Nothing here changes what an existing endpoint returns to a real visitor

I did no harm and this file is not truncated
"""

import csv
import io
import logging
import os
import re
import threading
import time
from datetime import datetime
from urllib.parse import urlparse

from flask import Blueprint, Response, jsonify, request
from markupsafe import escape

from routes.newsletter import (
    ALLOWED_ORIGINS,
    _cors_headers,
    _validate_email,
    extract_email_domain,
    get_client_ip,
    get_user_agent,
    is_ip_blocked,
)

logger = logging.getLogger(__name__)

site_leads_bp = Blueprint('site_leads', __name__)

FORMSPREE_FORM_ID = os.environ.get('FORMSPREE_FORM_ID', 'xwvwnwea')
FORMSPREE_URL = f'https://formspree.io/f/{FORMSPREE_FORM_ID}'
SUBJECT_PREFIX = 'Website lead:'

GUIDE_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,79}$')
MAX_LEADS_PER_IP_PER_HOUR = 10
MIN_FORM_MS = 2000                 # same threshold the newsletter endpoint uses
MAX_FORM_MS = 24 * 60 * 60 * 1000  # a form left open longer than a day is not a person


def _since(hours):
    """SQL for 'this many hours ago' on the DATABASE's own clock. created_at is
    filled by the database (NOW()), so the comparison must use the same clock:
    a time computed in Python is wrong whenever the database's time zone is not UTC."""
    from db_engine import get_db_type
    hours = int(hours)
    if get_db_type() == 'postgresql':
        return f"NOW() - INTERVAL '{hours} hours'"
    return f"datetime('now', '-{hours} hours')"


def _notify_enabled():
    return os.environ.get('LEAD_NOTIFY_ENABLED', 'true').strip().lower() != 'false'


@site_leads_bp.after_request
def add_cors_headers(response):
    """Same CORS policy as the newsletter endpoint."""
    origin = request.headers.get('Origin', '')
    for key, value in _cors_headers(origin).items():
        response.headers[key] = value
    return response


# ════════════════════════════════════════════════════════════════════════════
# A. SCREENING
# ════════════════════════════════════════════════════════════════════════════

def _origin_is_ours(origin):
    """True when the origin is a shift-work.com page (or a dev / Render origin
    that the newsletter CORS policy already trusts)."""
    if not origin or origin == 'null':
        return False
    if origin in ALLOWED_ORIGINS:
        return True
    host = (urlparse(origin).hostname or '').lower()
    return host == 'shift-work.com' or host.endswith('.shift-work.com') or host.endswith('.onrender.com')


def _request_origin():
    """Origin header, or the origin part of Referer when Origin is absent."""
    origin = (request.headers.get('Origin') or '').strip()
    if origin:
        return origin
    referer = (request.headers.get('Referer') or '').strip()
    if referer:
        parts = urlparse(referer)
        if parts.scheme and parts.netloc:
            return f'{parts.scheme}://{parts.netloc}'
    return ''


def _scrambled_gmail(email):
    """a.b.c.d@gmail.com — three or more dots in a Gmail name. Gmail ignores
    dots, so bots use them to turn one mailbox into many 'different' addresses."""
    if not email or '@' not in email:
        return False
    local, _, domain = email.strip().lower().rpartition('@')
    if domain not in ('gmail.com', 'googlemail.com'):
        return False
    return local.split('+', 1)[0].count('.') >= 3


def screen_signup(data, email, require_timestamp=False):
    """
    Decide whether a sign-up request came from a person on a shift-work.com page.
    Returns ('ok', None), ('bot', reason) or ('too_fast', None).
    'too_fast' is only returned when require_timestamp is True; the caller
    answers it with the same 400 the newsletter endpoint uses.
    Never raises: on an internal error it returns ('ok', None).
    """
    try:
        if not _origin_is_ours(_request_origin()):
            return 'bot', 'not_from_our_site'

        ua = (request.headers.get('User-Agent') or '').strip()
        if len(ua) < 20 or ua[0] in '"\'' or ua[-1] in '"\'':
            return 'bot', 'bad_user_agent'

        if _scrambled_gmail(email if isinstance(email, str) else ''):
            return 'bot', 'scrambled_gmail'

        if require_timestamp:
            raw = (data or {}).get('timestamp', None) or (data or {}).get('_loaded', None)
            try:
                opened_at = int(raw)
            except (TypeError, ValueError):
                return 'bot', 'no_timestamp'
            elapsed = int(time.time() * 1000) - opened_at   # epoch milliseconds, same clock as the browser's Date.now()
            if elapsed > MAX_FORM_MS or elapsed < -60000:
                return 'bot', 'stale_timestamp'
            if elapsed < MIN_FORM_MS:
                return 'too_fast', None

        return 'ok', None
    except Exception as e:  # screening must never cost a real sign-up
        logger.warning(f"Sign-up screening failed (accepting request): {e}")
        return 'ok', None


def log_rejection(reason, email, source, ip_address, user_agent):
    """Record a refused sign-up. Never raises."""
    from db_engine import get_db_connection
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO signup_rejections
                   (reason, email, source, ip_address, user_agent, origin)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                ((reason or '')[:50], (email or '')[:255] if isinstance(email, str) else None,
                 (source or '')[:100], ip_address, user_agent, _request_origin()[:255])
            )
            conn.commit()
        finally:
            conn.close()
        logger.warning(f"Sign-up refused ({reason}) from {ip_address}")
    except Exception as e:
        logger.warning(f"Could not record a refused sign-up: {e}")


def page_visit_seen(ip_address):
    """
    True when the site's event tracker recorded any event from this IP in the
    last 24 hours, False when it did not, None when that cannot be checked.
    A real visitor's browser loads a page (and so logs events) before it can
    sign up; a script posting straight to the API does not. This is reported
    on the lead, not used to refuse it: ad blockers can stop the tracker.
    """
    from db_engine import get_db_connection
    if not ip_address or ip_address == 'unknown':
        return None
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"SELECT COUNT(*) AS cnt FROM site_events WHERE ip_address = %s AND created_at > {_since(24)}",
                (ip_address,)
            )
            row = cursor.fetchone()
            return bool(row and row['cnt'])
        finally:
            conn.close()
    except Exception as e:
        logger.warning(f"Page-visit check failed: {e}")
        return None


# ════════════════════════════════════════════════════════════════════════════
# B. LEAD RECORD
# ════════════════════════════════════════════════════════════════════════════

def record_lead(kind, email, detail, newsletter_opt_in, source, page_url, ip_address, user_agent):
    """
    Save one lead. kind is 'newsletter' or 'guide_download'; detail is the guide
    name for a download. Returns the lead as a dict (with its id), or None if it
    could not be saved. Never raises.
    """
    from db_engine import get_db_connection
    try:
        visit = page_visit_seen(ip_address)
        lead = {
            'kind': kind,
            'email': email,
            'detail': (detail or '')[:100] or None,
            'newsletter_opt_in': bool(newsletter_opt_in),
            'source': (source or '')[:100] or None,
            'page_url': (page_url or '')[:500] or None,
            'ip_address': ip_address,
            'user_agent': user_agent,
            'email_domain': extract_email_domain(email),
            'page_visit_seen': visit,
        }
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO site_leads
                   (kind, email, detail, newsletter_opt_in, source, page_url,
                    ip_address, user_agent, email_domain, page_visit_seen)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING id""",
                (lead['kind'], lead['email'], lead['detail'], lead['newsletter_opt_in'],
                 lead['source'], lead['page_url'], lead['ip_address'], lead['user_agent'],
                 lead['email_domain'], lead['page_visit_seen'])
            )
            lead['id'] = cursor.fetchone()['id']
            conn.commit()
        finally:
            conn.close()
        logger.info(f"Lead saved: {kind} {email} (id={lead['id']})")
        return lead
    except Exception as e:
        logger.error(f"Could not save lead ({kind}, {email}): {e}")
        return None


def _guide_title(slug):
    return ' '.join(word.capitalize() for word in (slug or '').split('-')) or 'Unknown guide'


# ════════════════════════════════════════════════════════════════════════════
# C. NOTIFICATION
# ════════════════════════════════════════════════════════════════════════════

def build_notification(lead):
    """The Formspree payload for one lead. Separate from sending so it can be tested."""
    if lead['kind'] == 'guide_download':
        what = f"Guide download: {_guide_title(lead.get('detail'))}"
        newsletter = 'Yes, asked for the newsletter' if lead.get('newsletter_opt_in') else 'No, guide only'
    else:
        what = 'Newsletter sign-up'
        newsletter = 'Yes'
    visit = lead.get('page_visit_seen')
    visit_text = ('Yes' if visit else
                  'No page visit was recorded from this address beforehand. This can be a bot, '
                  'or a visitor whose browser blocks tracking.' if visit is False else 'Could not be checked')
    return {
        '_subject': f"{SUBJECT_PREFIX} {what}",
        'email': lead['email'],
        'what': what,
        'newsletter': newsletter,
        'company_domain': lead.get('email_domain') or '',
        'page': lead.get('page_url') or lead.get('source') or '',
        'visited_the_site_first': visit_text,
        'received_utc': datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC'),
        'lead_id': str(lead.get('id') or ''),
        'see_all_leads': 'https://ai-swarm-orchestrator.onrender.com/site-leads',
    }


def _send_notification(lead):
    """Runs in a background thread. Posts to Formspree and records the outcome."""
    from db_engine import get_db_connection
    import requests
    ok = False
    try:
        response = requests.post(
            FORMSPREE_URL, json=build_notification(lead),
            headers={'Accept': 'application/json', 'Content-Type': 'application/json'},
            timeout=10
        )
        ok = response.status_code in (200, 201, 302)
        if not ok:
            logger.error(f"Lead notification failed ({response.status_code}): {response.text[:200]}")
    except Exception as e:
        logger.error(f"Lead notification exception: {e}")
    if ok and lead.get('id'):
        try:
            conn = get_db_connection()
            try:
                cursor = conn.cursor()
                cursor.execute("UPDATE site_leads SET notified = TRUE WHERE id = %s", (lead['id'],))
                conn.commit()
            finally:
                conn.close()
        except Exception as e:
            logger.warning(f"Could not mark lead {lead.get('id')} as notified: {e}")


def notify_lead(lead):
    """Email Jim about one lead, without making the visitor wait. Never raises."""
    if not lead or not _notify_enabled():
        return
    try:
        threading.Thread(target=_send_notification, args=(lead,), daemon=True).start()
    except Exception as e:
        logger.error(f"Could not start lead notification: {e}")


# ════════════════════════════════════════════════════════════════════════════
# GUIDE DOWNLOAD ENDPOINT (public)
# ════════════════════════════════════════════════════════════════════════════

def _lead_rate_ok(ip_address):
    """At most MAX_LEADS_PER_IP_PER_HOUR leads from one IP per hour. Fails open."""
    from db_engine import get_db_connection
    if not ip_address or ip_address == 'unknown':
        return True
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"SELECT COUNT(*) AS cnt FROM site_leads WHERE ip_address = %s AND created_at > {_since(1)}",
                (ip_address,)
            )
            row = cursor.fetchone()
            return (row['cnt'] if row else 0) < MAX_LEADS_PER_IP_PER_HOUR
        finally:
            conn.close()
    except Exception as e:
        logger.warning(f"Lead rate check failed (allowing request): {e}")
        return True


def _already_saved_today(email, guide):
    from db_engine import get_db_connection
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"""SELECT COUNT(*) AS cnt FROM site_leads
                    WHERE email = %s AND kind = 'guide_download' AND detail = %s AND created_at > {_since(24)}""",
                (email, guide)
            )
            row = cursor.fetchone()
            return bool(row and row['cnt'])
        finally:
            conn.close()
    except Exception:
        return False


def _add_to_newsletter(email, source, ip_address, user_agent):
    """
    Put a guide downloader who ticked the box on the newsletter list.
    Returns 'new', 'reactivated', 'existing' or 'failed'. Never raises.
    """
    from db_engine import get_db_connection
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id, is_active FROM newsletter_subscribers WHERE email = %s", (email,))
            existing = cursor.fetchone()
            if existing:
                if existing['is_active']:
                    return 'existing'
                cursor.execute(
                    """UPDATE newsletter_subscribers
                       SET is_active = TRUE, source = %s, subscribed_at = NOW(), ip_address = %s,
                           user_agent = %s, email_domain = %s
                       WHERE email = %s""",
                    (source, ip_address, user_agent, extract_email_domain(email), email)
                )
                conn.commit()
                return 'reactivated'
            cursor.execute(
                """INSERT INTO newsletter_subscribers
                   (email, name, source, ip_address, user_agent, email_domain)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (email, None, source, ip_address, user_agent, extract_email_domain(email))
            )
            conn.commit()
            return 'new'
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"Could not add guide downloader to the newsletter list: {e}")
        return 'failed'


@site_leads_bp.route('/api/site-leads/guide-download', methods=['POST', 'OPTIONS'])
def guide_download():
    """A visitor gave an email to open a guide PDF. Save it, tell Jim."""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'}), 200

    thanks = (jsonify({'success': True, 'message': 'Thank you.'}), 201)
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'success': False, 'error': 'Invalid request.'}), 400

        ip_address = get_client_ip()
        user_agent = get_user_agent()
        blocked, _reason = is_ip_blocked(ip_address)
        if blocked:
            return jsonify({'success': False, 'error': 'Something went wrong. Please try again later.'}), 403

        raw_email = data.get('email', '')
        guide = str(data.get('guide') or '').strip().lower()
        if not GUIDE_RE.match(guide):
            guide = 'unknown'
        source = f'guide-download:{guide}'[:100]

        if data.get('honeypot') or data.get('_gotcha'):
            log_rejection('honeypot', raw_email, source, ip_address, user_agent)
            return thanks

        verdict, reason = screen_signup(data, raw_email, require_timestamp=True)
        if verdict == 'bot':
            log_rejection(reason, raw_email, source, ip_address, user_agent)
            return thanks
        if verdict == 'too_fast':
            return jsonify({'success': False, 'error': 'Please take a moment before submitting.'}), 400

        is_valid, result = _validate_email(raw_email)
        if not is_valid:
            return jsonify({'success': False, 'error': result}), 400
        email = result

        if not _lead_rate_ok(ip_address):
            return jsonify({'success': False, 'error': 'Too many requests from this address. Please try again later.'}), 429

        opt_in = data.get('newsletter_opt_in') is True
        if opt_in:
            _add_to_newsletter(email, source, ip_address, user_agent)

        if _already_saved_today(email, guide):
            return jsonify({'success': True, 'message': 'Thank you.'}), 200

        lead = record_lead('guide_download', email, guide, opt_in, source,
                           str(data.get('page_url') or ''), ip_address, user_agent)
        notify_lead(lead)
        return thanks

    except Exception as e:
        logger.error(f"Guide download lead error: {e}")
        return jsonify({'success': False, 'error': 'Something went wrong. Please try again later.'}), 500


# ════════════════════════════════════════════════════════════════════════════
# ADMIN: the list of leads (private; the admin gate asks for the passcode)
# ════════════════════════════════════════════════════════════════════════════

def _fetch_leads(limit):
    from db_engine import get_db_connection
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """SELECT id, created_at, kind, email, detail, newsletter_opt_in, source, page_url,
                      email_domain, ip_address, page_visit_seen, notified
               FROM site_leads ORDER BY id DESC LIMIT %s""",
            (limit,)
        )
        leads = []
        for row in cursor.fetchall():
            leads.append({
                'id': row['id'],
                'received_utc': str(row['created_at'])[:19] if row['created_at'] else None,
                'what': ('Guide download: ' + _guide_title(row['detail'])) if row['kind'] == 'guide_download' else 'Newsletter sign-up',
                'kind': row['kind'],
                'email': row['email'],
                'guide': row['detail'],
                'newsletter': bool(row['newsletter_opt_in']),
                'source': row['source'],
                'page_url': row['page_url'],
                'company_domain': row['email_domain'],
                'ip_address': row['ip_address'],
                'page_visit_seen': None if row['page_visit_seen'] is None else bool(row['page_visit_seen']),
                'emailed_to_jim': bool(row['notified']),
            })
        return leads
    finally:
        conn.close()


def _limit_arg(default, maximum):
    try:
        return min(maximum, max(1, int(request.args.get('limit', default))))
    except (TypeError, ValueError):
        return default


@site_leads_bp.route('/api/site-leads', methods=['GET'])
def list_leads():
    try:
        leads = _fetch_leads(_limit_arg(200, 2000))
        return jsonify({'success': True, 'count': len(leads), 'leads': leads})
    except Exception as e:
        logger.error(f"Lead list error: {e}")
        return jsonify({'success': False, 'error': 'Could not read the leads.'}), 500


@site_leads_bp.route('/api/site-leads/export.csv', methods=['GET'])
def export_leads():
    try:
        leads = _fetch_leads(_limit_arg(5000, 20000))
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(['Received (UTC)', 'What', 'Email', 'Company domain', 'Newsletter',
                         'Page', 'Visited the site first', 'Emailed to Jim', 'Lead id'])
        for lead in leads:
            visit = lead['page_visit_seen']
            writer.writerow([lead['received_utc'], lead['what'], lead['email'], lead['company_domain'],
                             'Yes' if lead['newsletter'] else 'No', lead['page_url'] or lead['source'] or '',
                             'Unknown' if visit is None else ('Yes' if visit else 'No'),
                             'Yes' if lead['emailed_to_jim'] else 'No', lead['id']])
        return Response(out.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename="shiftwork-leads.csv"'})
    except Exception as e:
        logger.error(f"Lead export error: {e}")
        return jsonify({'success': False, 'error': 'Could not export the leads.'}), 500


@site_leads_bp.route('/api/site-leads/rejections', methods=['GET'])
def list_rejections():
    from db_engine import get_db_connection
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """SELECT id, created_at, reason, email, source, ip_address, user_agent, origin
                   FROM signup_rejections ORDER BY id DESC LIMIT %s""",
                (_limit_arg(100, 1000),)
            )
            rows = [{'id': r['id'], 'refused_utc': str(r['created_at'])[:19] if r['created_at'] else None,
                     'reason': r['reason'], 'email': r['email'], 'source': r['source'],
                     'ip_address': r['ip_address'], 'user_agent': r['user_agent'], 'origin': r['origin']}
                    for r in cursor.fetchall()]
            cursor.execute("SELECT COUNT(*) AS cnt FROM signup_rejections")
            total = cursor.fetchone()['cnt']
        finally:
            conn.close()
        return jsonify({'success': True, 'total_refused': total, 'rejections': rows})
    except Exception as e:
        logger.error(f"Rejection list error: {e}")
        return jsonify({'success': False, 'error': 'Could not read the refused sign-ups.'}), 500


@site_leads_bp.route('/site-leads', methods=['GET'])
def leads_page():
    """A plain page: every lead, newest first."""
    from db_engine import get_db_connection
    try:
        leads = _fetch_leads(500)
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) AS cnt FROM signup_rejections")
            refused = cursor.fetchone()['cnt']
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"Leads page error: {e}")
        return Response('<p>The leads could not be read. See the Render log.</p>', status=500, mimetype='text/html')

    rows = []
    for lead in leads:
        visit = lead['page_visit_seen']
        visit_text = 'Unknown' if visit is None else ('Yes' if visit else 'No')
        rows.append(
            '<tr>'
            f"<td>{escape(lead['received_utc'] or '')}</td>"
            f"<td>{escape(lead['what'])}</td>"
            f"<td><a href=\"mailto:{escape(lead['email'])}\">{escape(lead['email'])}</a></td>"
            f"<td>{escape(lead['company_domain'] or '')}</td>"
            f"<td>{'Yes' if lead['newsletter'] else 'No'}</td>"
            f"<td>{escape(visit_text)}</td>"
            f"<td>{'Yes' if lead['emailed_to_jim'] else 'No'}</td>"
            '</tr>'
        )
    body = ''.join(rows) or '<tr><td colspan="7">No leads yet.</td></tr>'
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Website leads — Shiftwork Solutions</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{font-family:Arial,Helvetica,sans-serif;color:#1A1A1A;margin:28px;background:#F4F6F8}}
h1{{color:#1F4E79;font-size:24px;margin:0 0 6px}}
p{{margin:0 0 14px;font-size:14px;color:#444}}
a{{color:#1F4E79}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:14px}}
th{{background:#1F4E79;color:#fff;text-align:left;padding:9px 10px;position:sticky;top:0}}
td{{padding:8px 10px;border-bottom:1px solid #e0e0e0;vertical-align:top}}
tr:hover td{{background:#EEF3F8}}
</style></head><body>
<h1>Website leads</h1>
<p>Everyone who signed up for the newsletter or gave an email to open a guide on shift-work.com,
newest first. Showing {len(leads)}. Times are UTC. Sign-ups refused as bots so far: {refused}
(<a href="/api/site-leads/rejections">see them</a>). <a href="/api/site-leads/export.csv">Download as a spreadsheet</a>.</p>
<table><thead><tr><th>Received (UTC)</th><th>What</th><th>Email</th><th>Company domain</th>
<th>Newsletter</th><th>Visited the site first</th><th>Emailed to you</th></tr></thead>
<tbody>{body}</tbody></table>
</body></html>"""
    return Response(html, mimetype='text/html')

# I did no harm and this file is not truncated
