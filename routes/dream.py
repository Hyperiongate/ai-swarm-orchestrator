"""
The Dream Team — Flask Routes
File: routes/dream.py
Created: December 26, 2026
Last Updated: December 26, 2026 — Initial implementation

PURPOSE:
    Flask blueprint for the Dream Team page and its small API. Every route
    returns in milliseconds: it hands a dream to the queue, reads a dream, or
    reads/writes the idea, the dreamers or the journal. The AI work runs in
    the separate helper process (dream_runner.py). See dream_engine.py.

    The engine is imported lazily inside handlers (the Swarm's pattern), so a
    missing module degrades to a clean 503, not a failed start.

ENDPOINTS:
    GET   /dream                       the page
    GET   /api/dream/health            is it ready? (keys, passcode, services, helper)
    GET   /api/dream/setup             the idea, the dreamers and where each runs, suggested questions
    POST  /api/dream/brief             save the idea {brief}, or go back to the original {reset: true}
    POST  /api/dream/roster            save the dreamers {roster: [...]}, or the original five {reset: true}
    POST  /api/dream/start             queue a dream {question}
    POST  /api/dream/retry             send a failed dream back to work {id} (dreamers are not asked twice)
    GET   /api/dream/session/<id>      one dream in full: progress, both rounds, the journal entry
    GET   /api/dream/journal           every dream, newest first (summaries)
    POST  /api/dream/answer            keep Jim's answer to the judge's question {id, answer}
    POST  /api/dream/delete            {id}

PASSCODE (the same rule as the Humanity Index: just Jim, with a passcode):
    Every /api/dream/* route except /health needs the passcode in the
    X-App-Passcode header (the page asks for it once per browser session).
    The passcode is DREAM_PASSCODE, or HUMANITY_PASSCODE, or FACTCHECK_PASSCODE,
    whichever is set first in that order. If NONE is set the API is locked for
    everyone, on purpose: no one can spend the Swarm's AI budget through this
    page by accident. The Admin Gate (swarm_security.py) lists this blueprint
    as having its own login.

CHANGELOG:
- December 26, 2026: INITIAL IMPLEMENTATION
  * New blueprint dream_bp. Registered in app.py (see app.py changelog).
    No existing route touched. Rule 1 (do no harm) preserved.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import hmac
import logging
import os
import re
from functools import wraps

from flask import Blueprint, jsonify, request, send_from_directory

logger = logging.getLogger(__name__)

dream_bp = Blueprint('dream', __name__)

_TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates')
_MAX_BODY_BYTES = 48 * 1024
_ID = re.compile(r'^[0-9a-f]{32}$')
_PASSCODE_SETTINGS = ('DREAM_PASSCODE', 'HUMANITY_PASSCODE', 'FACTCHECK_PASSCODE')


def _engine():
    import dream_engine
    return dream_engine


def _not_ready():
    return jsonify({'error': 'The Dream Team is not installed correctly on the server. '
                             'The details are in the Render log.'}), 503


def _db_error(what, e):
    logger.error(f"Dream: {what} failed: {e}")
    return jsonify({'error': 'The server could not reach its database. The details are in the Render log.'}), 500


def _not_understood():
    return jsonify({'error': 'The request was not understood.'}), 400


# ============================================================================
# PASSCODE
# ============================================================================

def _expected_passcode():
    for name in _PASSCODE_SETTINGS:
        value = os.environ.get(name, '').strip()
        if value:
            return value
    return ''


def _passcode_ok():
    expected = _expected_passcode()
    if not expected:
        return False           # locked until a passcode is set (see the note at the top)
    given = request.headers.get('X-App-Passcode', '')
    return hmac.compare_digest(given.encode('utf-8'), expected.encode('utf-8'))


def _locked_message():
    if not _expected_passcode():
        return ('No passcode has been set for the Dream Team, so it is locked. In Render > '
                'Environment, add DREAM_PASSCODE, then redeploy.')
    return 'Passcode needed.'


def needs_passcode(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not _passcode_ok():
            return jsonify({'error': _locked_message()}), 401
        if (request.content_length or 0) > _MAX_BODY_BYTES:
            return jsonify({'error': 'That request is too large.'}), 413
        return view(*args, **kwargs)
    return wrapper


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _id_from(data):
    value = str((data or {}).get('id') or '')
    return value if _ID.match(value) else None


# ============================================================================
# HEADERS (this blueprint's responses only)
# ============================================================================

@dream_bp.after_request
def _dream_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    if request.path.startswith('/api/dream/'):
        response.headers['Cache-Control'] = 'no-store'
    return response


# ============================================================================
# PAGE AND HEALTH
# ============================================================================

@dream_bp.route('/dream', methods=['GET'])
def dream_page():
    """Sent as a plain file, not through render_template (the script is full of braces)."""
    response = send_from_directory(_TEMPLATES_DIR, 'dream.html', mimetype='text/html')
    response.headers['Cache-Control'] = 'no-cache'
    return response


@dream_bp.route('/api/dream/health', methods=['GET'])
def dream_health():
    """What the page needs to know before it starts. Never queues anything."""
    info = {'ok': True, 'passcode_set': bool(_expected_passcode()), 'passcode_ok': _passcode_ok(),
            'engine': 'missing', 'judge_ready': False, 'services': [], 'database': 'unknown',
            'helper': 'unknown'}
    try:
        eng = _engine()
    except ImportError as e:
        logger.error(f"Dream: engine import failed: {e}")
        info['ok'] = False
        return jsonify(info)
    info['engine'] = 'ok'
    info['judge_ready'] = eng.ai_ready()
    info['judge_model'] = eng.JUDGE_MODEL
    try:
        info['services'] = [{'name': s['name'], 'model': s['model']} for s in eng.services()]
    except Exception as e:
        logger.error(f"Dream: could not read the AI services: {e}")
    try:
        info['helper'] = 'running' if eng.runner_alive() else 'idle'
        info['database'] = 'ok'
    except Exception as e:
        logger.error(f"Dream: health database check failed: {e}")
        info['database'] = 'error'
        info['ok'] = False
    return jsonify(info)


# ============================================================================
# THE IDEA AND THE DREAMERS
# ============================================================================

def _setup_json(eng):
    brief, brief_original = eng.get_brief()
    roster, roster_original = eng.get_roster()
    cast = {d['name']: d for d in eng.cast_for(roster)}
    dreamers = []
    for d in roster:
        placed = cast.get(d['name'])
        dreamers.append({'name': d['name'], 'role': d.get('role', ''), 'view': d['view'],
                         'service': d.get('service', 'auto'),
                         'runs_on': placed['service_name'] if placed else '',
                         'model': placed['model'] if placed else ''})
    return {
        'brief': brief, 'brief_is_original': brief_original,
        'roster': dreamers, 'roster_is_original': roster_original,
        'services': [{'key': s['key'], 'name': s['name'], 'model': s['model']} for s in eng.services()],
        'suggestions': list(eng.SUGGESTED_QUESTIONS),
        'judge_model': eng.JUDGE_MODEL,
        'limits': {'question': eng.MAX_QUESTION, 'brief': eng.MAX_BRIEF, 'answer': eng.MAX_ANSWER,
                   'name': eng.MAX_NAME, 'role': eng.MAX_ROLE, 'view': eng.MAX_VIEW,
                   'min_dreamers': eng.MIN_DREAMERS, 'max_dreamers': eng.MAX_DREAMERS},
        'active': eng.active_session_id(),
    }


@dream_bp.route('/api/dream/setup', methods=['GET'])
@needs_passcode
def dream_setup():
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        return jsonify(_setup_json(eng))
    except Exception as e:
        return _db_error('reading the setup', e)


@dream_bp.route('/api/dream/brief', methods=['POST'])
@needs_passcode
def dream_brief():
    data = _body()
    if data is None:
        return _not_understood()
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        if data.get('reset') is True:
            eng.reset_brief()
        else:
            eng.save_brief(eng.clean_brief(data))
        return jsonify(_setup_json(eng))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return _db_error('saving the idea', e)


@dream_bp.route('/api/dream/roster', methods=['POST'])
@needs_passcode
def dream_roster():
    data = _body()
    if data is None:
        return _not_understood()
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        if data.get('reset') is True:
            eng.reset_roster()
        else:
            eng.save_roster(eng.clean_roster(data))
        return jsonify(_setup_json(eng))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return _db_error('saving the dreamers', e)


# ============================================================================
# DREAMING
# ============================================================================

@dream_bp.route('/api/dream/start', methods=['POST'])
@needs_passcode
def dream_start():
    data = _body()
    if data is None:
        return _not_understood()
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        question = eng.clean_question(data)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    try:
        session_id = eng.start_dream(question)
    except eng.NotReady as e:
        return jsonify({'error': str(e)}), 503
    except eng.Busy as e:
        return jsonify({'error': str(e)}), 409
    except Exception as e:
        return _db_error('starting a dream', e)
    return jsonify({'session_id': session_id, 'status': 'queued'}), 202


@dream_bp.route('/api/dream/retry', methods=['POST'])
@needs_passcode
def dream_retry():
    session_id = _id_from(_body())
    if not session_id:
        return _not_understood()
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        eng.retry_dream(session_id)
    except LookupError as e:
        return jsonify({'error': str(e)}), 404
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except eng.NotReady as e:
        return jsonify({'error': str(e)}), 503
    except eng.Busy as e:
        return jsonify({'error': str(e)}), 409
    except Exception as e:
        return _db_error('trying a dream again', e)
    return jsonify({'session_id': session_id, 'status': 'queued'}), 202


@dream_bp.route('/api/dream/session/<session_id>', methods=['GET'])
@needs_passcode
def dream_session(session_id):
    if not _ID.match(session_id):
        return _not_understood()
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        session = eng.session_get(session_id)
    except Exception as e:
        return _db_error('reading a dream', e)
    if session is None:
        return jsonify({'error': 'That dream is no longer in the journal.'}), 404
    return jsonify({'session': session})


# ============================================================================
# THE JOURNAL
# ============================================================================

@dream_bp.route('/api/dream/journal', methods=['GET'])
@needs_passcode
def dream_journal():
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        return jsonify({'journal': eng.journal_list()})
    except Exception as e:
        return _db_error('reading the journal', e)


@dream_bp.route('/api/dream/answer', methods=['POST'])
@needs_passcode
def dream_answer():
    data = _body()
    session_id = _id_from(data)
    if not session_id:
        return _not_understood()
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        answer = eng.clean_answer(data)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    try:
        if not eng.save_answer(session_id, answer):
            return jsonify({'error': 'That dream is not finished, or is no longer in the journal.'}), 404
        return jsonify({'session': eng.session_get(session_id)})
    except Exception as e:
        return _db_error('saving an answer', e)


@dream_bp.route('/api/dream/delete', methods=['POST'])
@needs_passcode
def dream_delete():
    session_id = _id_from(_body())
    if not session_id:
        return _not_understood()
    try:
        eng = _engine()
    except ImportError:
        return _not_ready()
    try:
        if not eng.session_delete(session_id):
            return jsonify({'error': 'That dream is no longer in the journal.'}), 404
        return jsonify({'deleted': session_id})
    except Exception as e:
        return _db_error('deleting a dream', e)


# I did no harm and this file is not truncated
