"""
The Overtime Connector - Flask routes
File: routes/overtime.py
Created: December 27, 2026
Last Updated: December 27, 2026 - the preview is served with the cost questions written in

PURPOSE:
    The web side of the Overtime Connector: the one address a plant manager's
    AI app talks to, a health check, and a preview of the panel for Jim. Every
    route answers in milliseconds and calls no AI model. See
    overtime_connector.py for what the connector does.

    The engine is imported lazily inside handlers (the Swarm's pattern), so a
    missing module degrades to a clean 503, not a failed start.

ENDPOINTS:
    POST  /mcp/overtime            the connector (MCP, JSON-RPC). The key is sent
                                   as "Authorization: Bearer <key>" or "X-Overtime-Key".
    POST  /mcp/overtime/<key>      the same, with the key in the address, for AI
                                   apps that cannot send a header. The key then
                                   shows in Render's request log; prefer the header.
    GET   /mcp/overtime[/<key>]    405: this connector does not stream.
    GET   /api/overtime/health     is it ready? Counts only; no content, no key.
    GET   /overtime/preview        the panel on sample answers, for Jim to try the
                                   look, the voice and the microphone in a browser.

THE KEY:
    OVERTIME_CONNECTOR_KEY in Render > Environment, 16 characters or more. If it
    is not set (or is too short) the connector is locked for everyone, on
    purpose: Jim's unpublished notes are behind it. The Admin Gate
    (swarm_security.py) lists this blueprint as having its own login.

WHAT IS KEPT:
    Nothing. No table, no file. The log line for a call names the method and
    the tool, never what was said. Wrong keys are counted in memory per
    address for ten minutes to slow down guessing, and forgotten on restart.

CHANGELOG:
- December 27, 2026 (later the same day): /overtime/preview now serves the
  panel through overtime_connector.panel_html(), which writes the cost
  questions (data/overtime_cost_questions.json) into the page, the same way
  the connector serves it to an AI app. Nothing else changed.
- December 27, 2026: INITIAL IMPLEMENTATION
  * New blueprint overtime_bp. Registered in app.py (see app.py changelog).
    No existing route touched. Rule 1 (do no harm) preserved.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import hmac
import json
import logging
import threading
import time

from flask import Blueprint, Response, jsonify, request

logger = logging.getLogger(__name__)

overtime_bp = Blueprint('overtime', __name__)

_MAX_BODY_BYTES = 64 * 1024

# Wrong keys, per caller address, kept in this worker's memory only.
_GUESS_WINDOW_SECONDS = 600
_GUESS_LIMIT = 20
_guesses = {}
_guess_lock = threading.Lock()


def _engine():
    import overtime_connector
    return overtime_connector


def _caller():
    forwarded = request.headers.get('X-Forwarded-For', '')
    return (forwarded.split(',')[0].strip() or request.remote_addr or 'unknown')[:64]


def _too_many_guesses(caller, add=False):
    now = time.time()
    with _guess_lock:
        if len(_guesses) > 5000:
            _guesses.clear()
        recent = [stamp for stamp in _guesses.get(caller, []) if now - stamp < _GUESS_WINDOW_SECONDS]
        if add:
            recent.append(now)
        if recent:
            _guesses[caller] = recent
        else:
            _guesses.pop(caller, None)
        return len(recent) >= _GUESS_LIMIT


def _rpc_error(code, text, status):
    response = jsonify({'jsonrpc': '2.0', 'id': None, 'error': {'code': code, 'message': text}})
    response.status_code = status
    return response


def _sent_key(path_key):
    header = request.headers.get('Authorization', '')
    if header[:7].lower() == 'bearer ':
        return header[7:].strip()
    return (request.headers.get('X-Overtime-Key') or path_key or '').strip()


@overtime_bp.route('/mcp/overtime', methods=['POST'])
@overtime_bp.route('/mcp/overtime/<path_key>', methods=['POST'])
def connector(path_key=None):
    """The connector. One JSON-RPC message (or a batch) in, one answer out."""
    try:
        engine = _engine()
    except Exception as exc:                                    # a missing or broken module
        logger.error('[Overtime] engine could not be loaded: %s', type(exc).__name__)
        return _rpc_error(-32603, 'The overtime connector is not available right now.', 503)

    expected = engine.connector_key()
    if not expected:
        return _rpc_error(-32001, 'This connector is locked: no key has been set on the server.', 503)
    caller = _caller()
    if _too_many_guesses(caller):
        return _rpc_error(-32001, 'Too many wrong keys from this address. Try again in ten minutes.', 429)
    sent = _sent_key(path_key)
    if not sent or not hmac.compare_digest(sent.encode('utf-8'), expected.encode('utf-8')):
        _too_many_guesses(caller, add=True)
        response = _rpc_error(-32001, 'The key is missing or wrong.', 401)
        response.headers['WWW-Authenticate'] = 'Bearer'
        return response

    if request.content_length is not None and request.content_length > _MAX_BODY_BYTES:
        return _rpc_error(-32600, 'The request is too large.', 413)
    raw = request.get_data(cache=False)
    if len(raw) > _MAX_BODY_BYTES:
        return _rpc_error(-32600, 'The request is too large.', 413)
    try:
        body = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return _rpc_error(-32700, 'The request is not valid JSON.', 400)

    try:
        payload, status = engine.handle_body(body)
    except Exception as exc:                                    # never show a manager a stack trace
        logger.error('[Overtime] a request failed: %s', type(exc).__name__)
        return _rpc_error(-32603, 'Something went wrong on the server.', 500)
    if payload is None:
        return Response(status=202)
    response = jsonify(payload)
    response.status_code = status
    response.headers['Cache-Control'] = 'no-store'
    return response


@overtime_bp.route('/mcp/overtime', methods=['GET', 'DELETE'])
@overtime_bp.route('/mcp/overtime/<path_key>', methods=['GET', 'DELETE'])
def connector_not_streaming(path_key=None):
    """This connector answers each request on its own; it has no stream to open or close."""
    response = Response(status=405)
    response.headers['Allow'] = 'POST'
    return response


@overtime_bp.route('/api/overtime/health', methods=['GET'])
def overtime_health():
    try:
        return jsonify(_engine().health())
    except Exception as exc:
        logger.error('[Overtime] health check failed: %s', type(exc).__name__)
        return jsonify({'ready': False, 'error': 'engine_unavailable'}), 503


@overtime_bp.route('/overtime/preview', methods=['GET'])
def overtime_preview():
    """The panel on its built-in sample answers. Holds nothing from the knowledge base."""
    try:
        page = _engine().panel_html()
    except Exception as exc:
        logger.error('[Overtime] the preview could not be built: %s', type(exc).__name__)
        return Response('The preview is not available right now.', status=503, mimetype='text/plain')
    response = Response(page, mimetype='text/html')
    response.headers['Cache-Control'] = 'no-store'
    return response

# I did no harm and this file is not truncated
