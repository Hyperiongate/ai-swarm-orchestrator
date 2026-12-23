"""
Site Leads — tests for the bot screen, the lead record and the email to Jim
File: tests/leads/test_site_leads.py
Created: December 22, 2026
Last Updated: December 22, 2026
Author: Claude for Jim @ Shiftwork Solutions LLC

PURPOSE:
    Checks routes/site_leads.py and the three additions to routes/newsletter.py
    on a small app that holds only the newsletter, site-events and site-leads
    blueprints. No email is sent: the Formspree call is replaced by a recorder.
    Nothing in the Swarm imports this file.

    Run from the repo root. With no DATABASE_URL it uses a throwaway SQLite file:
        python -m pytest tests/leads/test_site_leads.py
    Do NOT run it against the live database: it deletes rows from
    newsletter_subscribers, site_leads, signup_rejections and site_events.

I did no harm and this file is not truncated
"""

import importlib.util
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

if os.environ.get("DATABASE_URL") and not os.environ.get("LEADS_TEST_ALLOW_DATABASE_URL"):
    pytest.skip("DATABASE_URL is set. These tests delete rows; run them without it "
                "(SQLite) or set LEADS_TEST_ALLOW_DATABASE_URL=1 for a throwaway database.",
                allow_module_level=True)

from flask import Flask  # noqa: E402
from db_engine import get_db_connection, get_db_type  # noqa: E402


def _migrate(name):
    path = os.path.join(ROOT, "migrations", name)
    spec = importlib.util.spec_from_file_location(name[:-3], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.run_migration()


for _name in ("migration_006_newsletter.py", "migration_007_security.py",
              "migration_008_site_events.py", "migration_009_site_leads.py"):
    _migrate(_name)

from routes.newsletter import newsletter_bp  # noqa: E402
from routes.site_events import site_events_bp  # noqa: E402
import routes.site_leads as leads  # noqa: E402

SITE = "https://shift-work.com"
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/162.0.0.0 Safari/537.36"
GOOD = {"Origin": SITE, "User-Agent": BROWSER, "X-Forwarded-For": "203.0.113.7"}


class _Now:
    """Runs the 'background' notification at once so tests can see it."""
    def __init__(self, target=None, args=(), daemon=None):
        self._target, self._args = target, args

    def start(self):
        self._target(*self._args)


class _Reply:
    status_code = 200
    text = "ok"


@pytest.fixture()
def web(monkeypatch):
    app = Flask(__name__)
    app.register_blueprint(newsletter_bp)
    app.register_blueprint(site_events_bp)
    app.register_blueprint(leads.site_leads_bp)
    sent = []
    import requests
    monkeypatch.setattr(requests, "post", lambda url, json=None, **kw: sent.append((url, json)) or _Reply())
    monkeypatch.setattr(leads.threading, "Thread", _Now)
    monkeypatch.delenv("LEAD_NOTIFY_ENABLED", raising=False)
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        for table in ("newsletter_subscribers", "site_leads", "signup_rejections", "site_events"):
            cur.execute(f"DELETE FROM {table}")
        conn.commit()
    finally:
        conn.close()
    client = app.test_client()
    client.sent = sent
    return client


def rows(table):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT * FROM {table} ORDER BY id")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def opened(seconds_ago=5):
    return int(time.time() * 1000) - seconds_ago * 1000


def subscribe(web, email, headers=GOOD, **extra):
    body = {"email": email, "source": "homepage-footer-nl"}
    body.update(extra)
    return web.post("/api/newsletter/subscribe", json=body, headers=headers)


def download(web, email, headers=GOOD, **extra):
    body = {"email": email, "guide": "overtime-management-guide", "newsletter_opt_in": True,
            "page_url": SITE + "/resources/overtime-management-guide/", "honeypot": "", "timestamp": opened()}
    body.update(extra)
    return web.post("/api/site-leads/guide-download", json=body, headers=headers)


# ── the newsletter endpoint: real people ────────────────────────────────────

def test_real_newsletter_signup_is_saved_recorded_and_emailed(web):
    reply = subscribe(web, "Pat.Lee@Plant.com")
    assert reply.status_code == 201 and reply.get_json()["success"] is True
    assert [r["email"] for r in rows("newsletter_subscribers")] == ["pat.lee@plant.com"]
    lead = rows("site_leads")
    assert len(lead) == 1 and lead[0]["kind"] == "newsletter" and lead[0]["email"] == "pat.lee@plant.com"
    assert lead[0]["source"] == "homepage-footer-nl" and bool(lead[0]["newsletter_opt_in"]) and bool(lead[0]["notified"])
    assert len(web.sent) == 1
    url, mail = web.sent[0]
    assert url.startswith("https://formspree.io/f/")
    assert mail["_subject"] == "Website lead: Newsletter sign-up" and mail["email"] == "pat.lee@plant.com"
    assert mail["company_domain"] == "plant.com"


def test_already_subscribed_answers_as_before_and_sends_nothing(web):
    subscribe(web, "pat@plant.com")
    web.sent.clear()
    reply = subscribe(web, "pat@plant.com")
    assert reply.status_code == 200 and reply.get_json() == {"success": False, "error": "This email is already subscribed."}
    assert len(rows("site_leads")) == 1 and web.sent == []


def test_invalid_and_disposable_addresses_are_refused_as_before(web):
    assert subscribe(web, "not-an-email").status_code == 400
    for domain in ("mailinator.com", "mailchuwee.com", "sigismail.com", "inboxorigin.com", "stesting.com"):
        reply = subscribe(web, f"someone@{domain}")
        assert reply.status_code == 400 and "permanent email" in reply.get_json()["error"]
    assert rows("newsletter_subscribers") == [] and rows("site_leads") == [] and web.sent == []


def test_two_dots_in_a_gmail_name_is_a_real_person(web):
    assert subscribe(web, "j.b.dillingham@gmail.com").status_code == 201
    assert len(rows("newsletter_subscribers")) == 1 and rows("signup_rejections") == []


def test_referer_alone_is_enough_and_www_is_ours(web):
    headers = {"Referer": "https://www.shift-work.com/our_team/", "User-Agent": BROWSER}
    assert subscribe(web, "a@plant.com", headers=headers).status_code == 201
    assert len(rows("newsletter_subscribers")) == 1


# ── the newsletter endpoint: bots ───────────────────────────────────────────

@pytest.mark.parametrize("email,headers,reason", [
    ("hern.an.de.ze.v.el.y@gmail.com", GOOD, "scrambled_gmail"),
    ("ru.li.ru.bo43@gmail.com", GOOD, "scrambled_gmail"),
    ("real@plant.com", {"Origin": SITE, "User-Agent": '"' + BROWSER + '"'}, "bad_user_agent"),
    ("real@plant.com", {"Origin": SITE, "User-Agent": ""}, "bad_user_agent"),
    ("real@plant.com", {"Origin": SITE, "User-Agent": "curl/8.4.0"}, "bad_user_agent"),
    ("real@plant.com", {"User-Agent": BROWSER}, "not_from_our_site"),
    ("real@plant.com", {"Origin": "https://evil.example", "User-Agent": BROWSER}, "not_from_our_site"),
    ("real@plant.com", {"Origin": "null", "User-Agent": BROWSER}, "not_from_our_site"),
    ("real@plant.com", {"Origin": "https://shift-work.com.evil.example", "User-Agent": BROWSER}, "not_from_our_site"),
])
def test_bots_get_a_fake_thank_you_and_nothing_is_saved(web, email, headers, reason):
    reply = subscribe(web, email, headers=headers)
    assert reply.status_code == 201 and reply.get_json()["success"] is True     # looks like success
    assert rows("newsletter_subscribers") == [] and rows("site_leads") == [] and web.sent == []
    refused = rows("signup_rejections")
    assert len(refused) == 1 and refused[0]["reason"] == reason and refused[0]["email"] == email


def test_honeypot_still_fakes_success(web):
    reply = subscribe(web, "real@plant.com", honeypot="http://spam")
    assert reply.status_code == 201 and rows("newsletter_subscribers") == [] and web.sent == []


def test_if_the_screen_breaks_the_signup_is_still_accepted(web, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("screen is broken")
    monkeypatch.setattr(leads, "_origin_is_ours", boom)
    assert subscribe(web, "real@plant.com", headers={"User-Agent": BROWSER}).status_code == 201
    assert len(rows("newsletter_subscribers")) == 1


def test_if_the_lead_record_breaks_the_signup_is_still_accepted(web, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("lead table is broken")
    monkeypatch.setattr(leads, "record_lead", boom)
    reply = subscribe(web, "real@plant.com")
    assert reply.status_code == 201 and len(rows("newsletter_subscribers")) == 1


def test_a_failed_email_to_jim_does_not_fail_the_signup(web, monkeypatch):
    import requests

    def down(*a, **k):
        raise requests.exceptions.ConnectionError("formspree is down")
    monkeypatch.setattr(requests, "post", down)
    assert subscribe(web, "real@plant.com").status_code == 201
    lead = rows("site_leads")
    assert len(lead) == 1 and not lead[0]["notified"]


def test_emails_can_be_switched_off(web, monkeypatch):
    monkeypatch.setenv("LEAD_NOTIFY_ENABLED", "false")
    assert subscribe(web, "real@plant.com").status_code == 201
    assert len(rows("site_leads")) == 1 and web.sent == []


# ── the guide download endpoint ─────────────────────────────────────────────

def test_guide_download_with_the_box_ticked(web):
    reply = download(web, "pat@plant.com")
    assert reply.status_code == 201 and reply.get_json()["success"] is True
    lead = rows("site_leads")
    assert len(lead) == 1 and lead[0]["kind"] == "guide_download" and lead[0]["detail"] == "overtime-management-guide"
    assert bool(lead[0]["newsletter_opt_in"]) and lead[0]["page_url"].endswith("/overtime-management-guide/")
    subs = rows("newsletter_subscribers")
    assert len(subs) == 1 and subs[0]["source"] == "guide-download:overtime-management-guide"
    assert len(web.sent) == 1                                   # one email, not two
    mail = web.sent[0][1]
    assert mail["_subject"] == "Website lead: Guide download: Overtime Management Guide"
    assert mail["newsletter"].startswith("Yes") and mail["email"] == "pat@plant.com"


def test_guide_download_with_the_box_unticked_is_a_lead_but_not_a_subscriber(web):
    reply = download(web, "pat@plant.com", newsletter_opt_in=False)
    assert reply.status_code == 201
    assert rows("newsletter_subscribers") == []
    lead = rows("site_leads")
    assert len(lead) == 1 and not lead[0]["newsletter_opt_in"]
    assert web.sent[0][1]["newsletter"].startswith("No")


def test_only_a_real_true_counts_as_ticking_the_box(web):
    download(web, "pat@plant.com", newsletter_opt_in="yes")
    assert rows("newsletter_subscribers") == [] and len(rows("site_leads")) == 1


def test_an_existing_subscriber_downloading_a_guide_is_still_a_lead(web):
    subscribe(web, "pat@plant.com")
    web.sent.clear()
    assert download(web, "pat@plant.com").status_code == 201
    assert len(rows("newsletter_subscribers")) == 1
    assert [r["kind"] for r in rows("site_leads")] == ["newsletter", "guide_download"]
    assert len(web.sent) == 1


def test_same_person_same_guide_same_day_is_saved_once(web):
    assert download(web, "pat@plant.com").status_code == 201
    again = download(web, "pat@plant.com")
    assert again.status_code == 200 and again.get_json()["success"] is True
    assert len(rows("site_leads")) == 1 and len(web.sent) == 1
    assert download(web, "pat@plant.com", guide="shift-schedule-design-guide").status_code == 201
    assert len(rows("site_leads")) == 2


@pytest.mark.parametrize("extra,headers,status,reason", [
    ({"timestamp": None}, GOOD, 201, "no_timestamp"),
    ({"timestamp": "abc"}, GOOD, 201, "no_timestamp"),
    ({"timestamp": opened(60 * 60 * 30)}, GOOD, 201, "stale_timestamp"),
    ({"honeypot": "x"}, GOOD, 201, "honeypot"),
    ({}, {"User-Agent": BROWSER}, 201, "not_from_our_site"),
    ({}, {"Origin": SITE, "User-Agent": '"' + BROWSER + '"'}, 201, "bad_user_agent"),
])
def test_guide_download_bots_are_refused_quietly(web, extra, headers, status, reason):
    reply = download(web, "pat@plant.com", headers=headers, **extra)
    assert reply.status_code == status and reply.get_json()["success"] is True
    assert rows("site_leads") == [] and rows("newsletter_subscribers") == [] and web.sent == []
    assert [r["reason"] for r in rows("signup_rejections")] == [reason]


def test_guide_download_submitted_too_fast_is_asked_to_wait(web):
    reply = download(web, "pat@plant.com", timestamp=opened(0))
    assert reply.status_code == 400 and "take a moment" in reply.get_json()["error"]
    assert rows("site_leads") == [] and rows("signup_rejections") == []


def test_guide_download_refuses_bad_and_disposable_addresses(web):
    assert download(web, "nope").status_code == 400
    reply = download(web, "x@mailinator.com")
    assert reply.status_code == 400 and "permanent email" in reply.get_json()["error"]
    assert download(web, None).status_code == 400
    assert web.post("/api/site-leads/guide-download", data="not json", headers=GOOD).status_code == 400
    assert rows("site_leads") == []


def test_guide_name_cannot_carry_anything_odd(web):
    download(web, "pat@plant.com", guide="<script>alert(1)</script>")
    assert rows("site_leads")[0]["detail"] == "unknown"


def test_guide_download_rate_limit_per_address(web):
    for i in range(leads.MAX_LEADS_PER_IP_PER_HOUR):
        assert download(web, f"person{i}@plant.com").status_code == 201
    assert download(web, "onemore@plant.com").status_code == 429
    other = dict(GOOD, **{"X-Forwarded-For": "203.0.113.99"})
    assert download(web, "elsewhere@plant.com", headers=other).status_code == 201


def test_preflight_and_cors(web):
    reply = web.open("/api/site-leads/guide-download", method="OPTIONS", headers={"Origin": SITE})
    assert reply.status_code == 200 and reply.headers["Access-Control-Allow-Origin"] == SITE
    assert download(web, "pat@plant.com").headers["Access-Control-Allow-Origin"] == SITE


# ── did they visit a page first ─────────────────────────────────────────────

def test_page_visit_is_reported_on_the_lead(web):
    download(web, "novisit@plant.com")
    assert web.sent[-1][1]["visited_the_site_first"].startswith("No page visit")
    web.post("/api/events/log", json={"event_type": "landing_page", "page_url": SITE + "/"},
             headers={"Origin": SITE, "User-Agent": BROWSER, "X-Forwarded-For": "198.51.100.20"})
    if get_db_type() != "postgresql":       # the SQLite fallback stores an ISO 'T' time; use a plain one
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE site_events SET created_at = %s", (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),))
            conn.commit()
        finally:
            conn.close()
    visited = dict(GOOD, **{"X-Forwarded-For": "198.51.100.20"})
    download(web, "visited@plant.com", headers=visited)
    assert web.sent[-1][1]["visited_the_site_first"] == "Yes"
    assert [bool(r["page_visit_seen"]) for r in rows("site_leads")] == [False, True]


# ── the admin views ─────────────────────────────────────────────────────────

def test_leads_page_json_and_spreadsheet(web):
    subscribe(web, "news@plant.com")
    download(web, "<b>guide</b>@plant.com".replace("<b>", "").replace("</b>", ""), newsletter_opt_in=False)
    subscribe(web, "a.b.c.d@gmail.com")                                   # refused
    data = web.get("/api/site-leads").get_json()
    assert data["success"] and data["count"] == 2
    assert [l["what"] for l in data["leads"]] == ["Guide download: Overtime Management Guide", "Newsletter sign-up"]
    page = web.get("/site-leads")
    text = page.get_data(as_text=True)
    assert page.status_code == 200 and "news@plant.com" in text and "guide@plant.com" in text
    assert "Sign-ups refused as bots so far: 1" in text
    sheet = web.get("/api/site-leads/export.csv")
    assert sheet.status_code == 200 and sheet.mimetype == "text/csv"
    lines = sheet.get_data(as_text=True).strip().splitlines()
    assert lines[0].startswith("Received (UTC),What,Email") and len(lines) == 3
    refused = web.get("/api/site-leads/rejections").get_json()
    assert refused["total_refused"] == 1 and refused["rejections"][0]["reason"] == "scrambled_gmail"


def test_leads_page_escapes_what_visitors_typed(web):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO site_leads (kind, email, detail, source) VALUES (%s, %s, %s, %s)",
                    ("newsletter", "<script>x</script>@plant.com", None, "<img src=x>"))
        conn.commit()
    finally:
        conn.close()
    text = web.get("/site-leads").get_data(as_text=True)
    assert "<script>x</script>" not in text and "&lt;script&gt;" in text

# I did no harm and this file is not truncated
