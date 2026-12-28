"""
The Online Project - Stage 1, "The First Meeting" - Flask routes
File: routes/consultant.py
Created: December 28, 2026
Last Updated: December 28, 2026 - Initial implementation

PURPOSE:
    The web side of the first meeting: the page, one address for each turn of
    the conversation, one for the write-up, one for the Word file, and a
    health check. See consultant_engine.py for what the consultant does and
    for Jim's rulings behind it.

    The engine is imported lazily inside handlers (the Swarm's pattern), so a
    missing module degrades to a clean 503, not a failed start.

ENDPOINTS:
    GET   /consult                 the page (the project room, stage 1)
    POST  /api/consult/turn        one reply from the consultant.
                                   Send {messages, plant_file, questions_for_jim}.
    POST  /api/consult/wrapup      the two documents. Same body.
    POST  /api/consult/docx        the two documents as a Word file.
                                   Send {documents, plant_file, date}.
    GET   /api/consult/health      is it ready? Settings and counts only.

WHO CAN OPEN IT:
    Only Jim, for now. This blueprint is NOT listed in swarm_security.py, so
    the Admin Gate treats every route here as admin-only: the same sign-in as
    the rest of the Swarm, and no new setting in Render. When clients are let
    in (a later stage), they will need their own doorway, and this note and
    swarm_security.py change together.

WHAT IS KEPT:
    Nothing. No table, no file. The conversation and the plant file live in
    the browser and come with each request. The log shows that a call was
    made, never what was said.

CHANGELOG:
- December 28, 2026: INITIAL IMPLEMENTATION
  * New blueprint consultant_bp. Registered in app.py (see app.py changelog).
    No existing route touched. Rule 1 (do no harm) preserved.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import json
import logging
import os

from flask import Blueprint, Response, jsonify, request

logger = logging.getLogger(__name__)

consultant_bp = Blueprint('consultant', __name__)

_TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         'templates', 'consultant_room.html')
SETUP_MARK = '/*ROOM_SETUP*/null'
MAX_BODY = 400 * 1024


def _engine():
    import consultant_engine
    return consultant_engine


def _body():
    """The JSON a page sent, or (None, error response)."""
    if request.content_length is not None and request.content_length > MAX_BODY:
        return None, (jsonify({'error': 'That is too much to send at once.'}), 413)
    if not (request.mimetype or '').startswith('application/json'):
        return None, (jsonify({'error': 'Send JSON.'}), 415)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({'error': 'The page sent something this server cannot read.'}), 400)
    return data, None


def _answer(work):
    """Run one piece of engine work and turn it, or its failure, into a response."""
    try:
        engine = _engine()
    except Exception as exc:  # noqa: BLE001 - a missing module is a clean 503
        logger.error('[Consultant] the engine could not be loaded: %s', type(exc).__name__)
        return jsonify({'error': 'The consultant is not available right now.'}), 503
    try:
        return work(engine)
    except engine.ConsultError as exc:
        return jsonify({'error': str(exc)}), exc.status
    except Exception as exc:  # noqa: BLE001 - never show a stack trace to the page
        logger.error('[Consultant] a request failed: %s', type(exc).__name__)
        return jsonify({'error': 'Something went wrong on the server. Try again.'}), 500


@consultant_bp.route('/consult', methods=['GET'])
def room():
    """The page, with the plant file's outline and the opening words written in."""
    try:
        engine = _engine()
        with open(_TEMPLATE, encoding='utf-8') as handle:
            page = handle.read()
        if page.count(SETUP_MARK) != 1:
            raise ValueError('the page has lost its setup mark')
        setup = json.dumps(engine.page_setup(), ensure_ascii=False).replace('</', '<\\/')
        page = page.replace(SETUP_MARK, setup)
    except Exception as exc:  # noqa: BLE001
        logger.error('[Consultant] the page could not be served: %s', type(exc).__name__)
        return Response('The project room is not available right now.', status=503, mimetype='text/plain')
    response = Response(page, mimetype='text/html')
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@consultant_bp.route('/api/consult/turn', methods=['POST'])
def turn():
    data, problem = _body()
    if problem:
        return problem
    logger.info('[Consultant] turn')
    return _answer(lambda engine: jsonify(engine.take_turn(
        data.get('messages'), data.get('plant_file'), data.get('questions_for_jim'))))


@consultant_bp.route('/api/consult/wrapup', methods=['POST'])
def wrapup():
    data, problem = _body()
    if problem:
        return problem
    logger.info('[Consultant] write-up')
    return _answer(lambda engine: jsonify(engine.wrap_up(
        data.get('messages'), data.get('plant_file'), data.get('questions_for_jim'))))


@consultant_bp.route('/api/consult/docx', methods=['POST'])
def docx():
    data, problem = _body()
    if problem:
        return problem
    logger.info('[Consultant] word file')

    def work(engine):
        content = engine.documents_docx(data.get('documents'), data.get('plant_file'), data.get('date') or '')
        response = Response(
            content, mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        response.headers['Content-Disposition'] = 'attachment; filename="First meeting write-up.docx"'
        response.headers['Cache-Control'] = 'no-store'
        return response
    return _answer(work)


@consultant_bp.route('/api/consult/health', methods=['GET'])
def health():
    return _answer(lambda engine: jsonify(engine.health()))

# I did no harm and this file is not truncated
