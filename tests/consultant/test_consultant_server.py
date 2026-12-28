"""
The Online Project, stage 1 (the first meeting) - server tests
File: tests/consultant/test_consultant_server.py
Created: December 28, 2026
Last Updated: December 28, 2026 - Initial implementation

PURPOSE:
    Dry-run tests for routes/consultant.py and consultant_engine.py. They
    start a small Flask app holding only the consultant blueprint and put a
    stand-in where the AI service goes, so they need no key, no network and
    no database. Nothing in the Swarm imports this file.

    Run from the repo root:
        python -m pytest tests/consultant/test_consultant_server.py

    What these tests cannot show is how well the real model holds the
    meeting. That takes the key, and Jim playing a plant manager at /consult.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import io
import json
import os
import sys
import zipfile

import pytest
from flask import Flask

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import consultant_engine as engine           # noqa: E402
import routes.consultant as routes           # noqa: E402


class UnknownModel(Exception):
    status_code = 404


class RateLimitError(Exception):
    status_code = 429


def text(words):
    return {'type': 'text', 'text': words}


def tool(name, given, call_id='call_1'):
    return {'type': 'tool_use', 'id': call_id, 'name': name, 'input': given}


def reply(*blocks, stop='end_turn'):
    return {'content': list(blocks), 'stop_reason': stop, 'usage': {'input_tokens': 10, 'output_tokens': 5}}


class StandIn:
    """Stands where the AI service goes. Answers from a script and remembers what it was sent."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(json.loads(json.dumps(kwargs, default=str)))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test-key-not-real')
    for name in ('CONSULT_MODEL', 'CONSULT_FALLBACK_MODEL', 'CONSULT_EFFORT', 'CONSULT_DAILY_TURNS'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('OVERTIME_KB_PRIVATE_PATH', os.path.join(ROOT, 'no-such-private-file.json'))
    engine._counts.clear()
    app = Flask(__name__)
    app.register_blueprint(routes.consultant_bp)
    return app.test_client()


def use(monkeypatch, *script):
    stand_in = StandIn(script)
    monkeypatch.setattr(engine, 'get_client', lambda: stand_in)
    return stand_in


MEETING = [{'role': 'assistant', 'text': engine.OPENING},
           {'role': 'user', 'text': 'Our overtime is too high and people are burnt out.'}]


def post(client, path, body):
    return client.post(path, json=body)


def test_page_is_served_with_its_setup(client):
    page = client.get('/consult')
    body = page.get_data(as_text=True)
    assert page.status_code == 200 and routes.SETUP_MARK not in body
    assert 'one button away' in body and 'What the site makes or does' in body
    assert page.headers['Cache-Control'] == 'no-store'
    assert body.rstrip().endswith('<!-- I did no harm and this file is not truncated -->')


def test_page_setup_lists_the_plant_file_and_the_seven_stages(client):
    setup = engine.page_setup()
    assert setup['stages'][0] == 'The first meeting' and len(setup['stages']) == 7
    keys = [row['key'] for section in setup['plant_file'] for row in section['rows']]
    assert keys == engine.FACT_KEYS and set(setup['core']) <= set(keys)
    assert 'overtime_how_long' in setup['core']          # Jim's "how long have you been working high overtime"


def test_a_plain_turn(client, monkeypatch):
    stand_in = use(monkeypatch, reply(text('Which days is it worst?')))
    answer = post(client, '/api/consult/turn', {'messages': MEETING}).get_json()
    assert answer['reply'] == 'Which days is it worst?' and answer['plant_file'] == {}
    assert answer['model'] == 'claude-fable-5-2' and 'The problem, in your words' in answer['missing']
    sent = stand_in.calls[0]
    assert sent['model'] == 'claude-fable-5-2'
    assert sent['system'][0]['text'] == engine.PLAYBOOK and sent['system'][0]['cache_control'] == {'type': 'ephemeral'}
    assert '(not known yet)' in sent['system'][1]['text']
    # the meeting starts with the manager, as the AI service requires
    assert [m['role'] for m in sent['messages']] == ['user', 'assistant', 'user']
    assert [t['name'] for t in sent['tools']] == ['search_knowledge', 'record_facts', 'question_for_jim']


def test_a_turn_that_writes_in_the_plant_file_searches_and_notes_a_question(client, monkeypatch):
    stand_in = use(
        monkeypatch,
        reply(tool('record_facts', {'facts': [{'key': 'problem', 'value': 'Overtime too high, people burnt out'},
                                              {'key': 'not_a_key', 'value': 'ignored'}]}, 'a'),
              tool('search_knowledge', {'query': 'employees view overtime income'}, 'b'),
              tool('question_for_jim', {'question': 'What would this project cost?'}, 'c')),
        reply(text('How long has it been this high?')),
    )
    answer = post(client, '/api/consult/turn', {'messages': MEETING, 'plant_file': {'site': 'Paper mill'}}).get_json()
    assert answer['reply'] == 'How long has it been this high?'
    assert answer['plant_file'] == {'site': 'Paper mill', 'problem': 'Overtime too high, people burnt out'}
    assert answer['questions_for_jim'] == ['What would this project cost?']
    assert answer['read'] and all(isinstance(title, str) and title for title in answer['read'])
    second = stand_in.calls[1]['messages']
    results = second[-1]['content']
    assert second[-2]['role'] == 'assistant' and [r['tool_use_id'] for r in results] == ['a', 'b', 'c']
    assert results[0]['content'].startswith('Noted 1.') and 'ENTRY:' in results[1]['content']
    assert results[2]['content'] == 'Noted for Jim.'
    assert '[site]: Paper mill' in stand_in.calls[0]['system'][1]['text']


def test_the_playbook_is_jims_method_and_names_no_client(client):
    book = engine.PLAYBOOK
    for needed in ('He believes the client', 'one plain question at a time', 'How long has it been like this',
                   'How many of them can do each other', 'Do not recommend a fix', 'Never claim to be Jim',
                   'Call Jim', 'One question at a time', 'search_knowledge', 'question_for_jim'):
        assert needed in book, needed
    whole = open(os.path.join(ROOT, 'consultant_engine.py'), encoding='utf-8').read().lower()
    for name in ('hemlock', 'hsc ', 'polysilicon', 'semiconductor'):
        assert name not in whole, name


def test_an_unknown_model_name_falls_back_once(client, monkeypatch):
    stand_in = use(monkeypatch, UnknownModel('no such model'), reply(text('Go on.')))
    answer = post(client, '/api/consult/turn', {'messages': MEETING}).get_json()
    assert answer['reply'] == 'Go on.' and answer['model'] == engine._fallback_model() != 'claude-fable-5-2'
    assert [call['model'] for call in stand_in.calls] == ['claude-fable-5-2', engine._fallback_model()]


def test_ai_trouble_is_a_plain_sentence(client, monkeypatch):
    use(monkeypatch, RateLimitError('slow down'))
    response = post(client, '/api/consult/turn', {'messages': MEETING})
    assert response.status_code == 502 and 'too many requests' in response.get_json()['error']
    use(monkeypatch, reply(stop='refusal'))
    response = post(client, '/api/consult/turn', {'messages': MEETING})
    assert response.status_code == 502 and 'declined' in response.get_json()['error']


def test_no_key_is_a_clean_503(client, monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY')
    monkeypatch.setattr(engine, '_client', None)
    response = post(client, '/api/consult/turn', {'messages': MEETING})
    assert response.status_code == 503 and 'ANTHROPIC_API_KEY' in response.get_json()['error']
    assert client.get('/api/consult/health').get_json()['ready'] is False


def test_bad_input_is_refused(client, monkeypatch):
    use(monkeypatch)
    assert post(client, '/api/consult/turn', {}).status_code == 400
    assert post(client, '/api/consult/turn', {'messages': [{'role': 'assistant', 'text': 'hi'}]}).status_code == 400
    assert post(client, '/api/consult/turn', {'messages': [{'role': 'system', 'text': 'x'}]}).status_code == 400
    long_meeting = [{'role': 'user', 'text': 'x'}] * (engine.MAX_MESSAGES + 1)
    assert 'run long' in post(client, '/api/consult/turn', {'messages': long_meeting}).get_json()['error']
    assert client.post('/api/consult/turn', data='messages=x').status_code == 415
    assert client.post('/api/consult/turn', data='[1]', content_type='application/json').status_code == 400
    big = json.dumps({'messages': MEETING, 'pad': 'x' * (routes.MAX_BODY + 10)})
    assert client.post('/api/consult/turn', data=big, content_type='application/json').status_code == 413


def test_the_daily_limit(client, monkeypatch):
    monkeypatch.setenv('CONSULT_DAILY_TURNS', '2')
    use(monkeypatch, reply(text('one')), reply(text('two')), reply(text('three')))
    assert post(client, '/api/consult/turn', {'messages': MEETING}).status_code == 200
    assert post(client, '/api/consult/turn', {'messages': MEETING}).status_code == 200
    third = post(client, '/api/consult/turn', {'messages': MEETING})
    assert third.status_code == 429 and 'limit' in third.get_json()['error']


DOCUMENTS = {
    'problem_statement': {
        'headline': 'Sunday night overtime in packaging has been high for three years.',
        'what_you_told_us': ['A paper mill running four crews on twelves.', 'Overtime falls on Sunday nights.'],
        'what_better_looks_like': 'Weekends people can plan on.',
        'still_to_learn': ['The absence rate.'],
        'next_steps': ['You confirm or correct this page.', 'The data below.'],
    },
    'data_request': {
        'intro': 'We do not expect you to create files that do not already exist.',
        'items': [{'what': 'Hours paid by day and shift for packaging, two years.', 'why': 'The overtime is on Sunday nights.'}],
        'interviews': [{'who': 'Packaging manager', 'why': 'It is his crews.', 'bring': 'The roster.'}],
    },
    'questions_for_jim': ['Price?'],
}


def test_the_write_up(client, monkeypatch):
    stand_in = use(monkeypatch, reply(text('Here it is.')), reply(tool('write_documents', DOCUMENTS)))
    answer = post(client, '/api/consult/wrapup', {'messages': MEETING, 'plant_file': {'site': 'Paper mill'},
                                                  'questions_for_jim': ['Can Jim visit?']}).get_json()
    docs = answer['documents']
    assert docs['problem_statement']['headline'].startswith('Sunday night overtime')
    assert docs['data_request']['items'][0]['why'] == 'The overtime is on Sunday nights.'
    assert docs['questions_for_jim'] == ['Can Jim visit?', 'Price?'] and answer['date']
    first = stand_in.calls[0]
    assert first['system'][0]['text'] == engine.WRITER and first['tools'][0]['name'] == 'write_documents'
    said = first['messages'][0]['content']
    assert 'MANAGER: Our overtime is too high' in said and "JIM'S STANDARD DATA AND INTERVIEW REQUEST" in said
    assert '- What the site makes or does: Paper mill' in said
    # it did not use the tool the first time, so it was asked once more
    assert stand_in.calls[1]['messages'][-1]['content'].startswith('Finish now')


def test_a_write_up_that_comes_back_wrong_is_refused(client, monkeypatch):
    use(monkeypatch, reply(text('no tool')), reply(text('still no tool')))
    assert post(client, '/api/consult/wrapup', {'messages': MEETING}).status_code == 502
    broken = dict(DOCUMENTS, data_request={'intro': '', 'items': [], 'interviews': []})
    use(monkeypatch, reply(tool('write_documents', broken)))
    assert 'incomplete' in post(client, '/api/consult/wrapup', {'messages': MEETING}).get_json()['error']
    use(monkeypatch)
    assert post(client, '/api/consult/wrapup', {'messages': MEETING[:1]}).status_code == 400


def test_the_word_file(client):
    response = post(client, '/api/consult/docx', {'documents': DOCUMENTS, 'plant_file': {'site': 'Paper mill'},
                                                  'date': '28 December 2026'})
    assert response.status_code == 200 and 'wordprocessingml' in response.mimetype
    assert 'First meeting write-up.docx' in response.headers['Content-Disposition']
    xml = zipfile.ZipFile(io.BytesIO(response.get_data())).read('word/document.xml').decode('utf-8')
    for needed in ('The problem as we understand it', 'Sunday night overtime in packaging', 'Data and interview request',
                   'Packaging manager', 'The plant file from the first meeting', 'Paper mill', 'Questions for Jim',
                   '28 December 2026', 'I did no harm and this file is not truncated'):
        assert needed in xml, needed
    assert post(client, '/api/consult/docx', {'documents': None}).status_code == 400


def test_nothing_that_is_said_reaches_the_log(client, monkeypatch, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    use(monkeypatch, reply(tool('record_facts', {'facts': [{'key': 'site', 'value': 'Zanzibar bottling'}]}, 'a')),
        reply(text('Tell me about Zanzibar.')))
    secret = [{'role': 'user', 'text': 'Our plant in Zanzibar runs sixty-one hours'}]
    assert post(client, '/api/consult/turn', {'messages': secret}).status_code == 200
    assert 'Zanzibar' not in caplog.text and 'sixty-one' not in caplog.text
    assert '[Consultant] turn' in caplog.text


def test_the_admin_gate_keeps_it_to_jim(client):
    import swarm_security
    for endpoint in ('consultant.room', 'consultant.turn', 'consultant.wrapup', 'consultant.docx', 'consultant.health'):
        assert swarm_security.classify(endpoint, '/consult') == 'admin', endpoint
    assert 'consultant' not in swarm_security.OWN_LOGIN_BLUEPRINTS


def test_health(client):
    health = client.get('/api/consult/health').get_json()
    assert health['ready'] is True and health['model'] == 'claude-fable-5-2' and health['keeps'] == 'nothing'
    assert health['knowledge_public'] > 400 and health['knowledge_private'] == 0

# I did no harm and this file is not truncated
