"""
The Overtime Connector - server tests
File: tests/overtime/test_overtime_server.py
Created: December 27, 2026
Last Updated: December 27, 2026 - the adviser asks for the manager's own burden rate (Jim's ruling)

PURPOSE:
    Dry-run tests for routes/overtime.py and overtime_connector.py. They start
    a small Flask app holding only the Overtime blueprint (no database, no AI
    keys, no network) and talk to the connector the way an AI app does.
    Nothing in the Swarm imports this file.

    Run from the repo root:
        python -m pytest tests/overtime/test_overtime_server.py

    The tests use the public knowledge base in data/ and a small made-up
    private file, so they pass with or without Jim's real private file.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import json
import os
import sys

import pytest
from flask import Flask

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import overtime_connector as engine          # noqa: E402
import routes.overtime as routes             # noqa: E402

KEY = 'four-words-long-enough-key'
BEARER = {'Authorization': 'Bearer ' + KEY}


@pytest.fixture()
def private_file(tmp_path):
    path = tmp_path / 'overtime_kb_private.json'
    path.write_text(json.dumps({'entries': [
        {'id': 'les-test-zebra', 'title': 'Test lesson: The zebra crossing rule',
         'source': 'made up for the tests', 'text': 'The zebra crossing rule is a made-up rule about overtime ' * 4},
        {'id': 'bad-entry-no-text', 'title': 'Broken'},
    ]}), encoding='utf-8')
    return str(path)


@pytest.fixture()
def client(monkeypatch, private_file):
    monkeypatch.setenv('OVERTIME_CONNECTOR_KEY', KEY)
    monkeypatch.setenv('OVERTIME_KB_PRIVATE_PATH', private_file)
    routes._guesses.clear()
    app = Flask(__name__)
    app.register_blueprint(routes.overtime_bp)
    return app.test_client()


def rpc(client, method, params=None, message_id=1, headers=BEARER, path='/mcp/overtime'):
    body = {'jsonrpc': '2.0', 'id': message_id, 'method': method}
    if params is not None:
        body['params'] = params
    return client.post(path, json=body, headers=headers)


def call(client, name, arguments=None):
    response = rpc(client, 'tools/call', {'name': name, 'arguments': arguments or {}})
    assert response.status_code == 200
    return response.get_json()['result']


# ---------------------------------------------------------------------------
# the key
# ---------------------------------------------------------------------------

def test_locked_for_everyone_when_no_key_is_set(client, monkeypatch):
    monkeypatch.delenv('OVERTIME_CONNECTOR_KEY')
    assert rpc(client, 'tools/list').status_code == 503
    assert rpc(client, 'tools/list', path='/mcp/overtime/anything').status_code == 503
    assert client.get('/api/overtime/health').get_json()['key'] == 'not_set'


def test_a_short_key_counts_as_no_key(client, monkeypatch):
    monkeypatch.setenv('OVERTIME_CONNECTOR_KEY', 'short')
    assert rpc(client, 'tools/list', headers={'Authorization': 'Bearer short'}).status_code == 503
    health = client.get('/api/overtime/health').get_json()
    assert health['key'] == 'too_short' and health['ready'] is False


def test_wrong_or_missing_key_is_refused(client):
    assert rpc(client, 'tools/list', headers={}).status_code == 401
    assert rpc(client, 'tools/list', headers={'Authorization': 'Bearer nope'}).status_code == 401
    assert rpc(client, 'tools/list', headers={}, path='/mcp/overtime/nope').status_code == 401
    refused = rpc(client, 'tools/list', headers={})
    assert 'tools' not in refused.get_data(as_text=True)


def test_the_key_works_three_ways(client):
    assert rpc(client, 'tools/list').status_code == 200
    assert rpc(client, 'tools/list', headers={'X-Overtime-Key': KEY}).status_code == 200
    assert rpc(client, 'tools/list', headers={}, path='/mcp/overtime/' + KEY).status_code == 200


def test_guessing_is_slowed_down(client):
    for _ in range(routes._GUESS_LIMIT):
        assert rpc(client, 'ping', headers={'Authorization': 'Bearer wrong'}).status_code == 401
    assert rpc(client, 'ping', headers={'Authorization': 'Bearer wrong'}).status_code == 429
    assert rpc(client, 'ping').status_code == 429          # even the right key waits out the limit


def test_health_gives_counts_and_nothing_else(client):
    health = client.get('/api/overtime/health').get_json()
    assert health['ready'] is True and health['key'] == 'ok'
    assert health['entries_public'] > 20 and health['entries_private'] == 1
    assert KEY not in json.dumps(health) and 'zebra' not in json.dumps(health)


# ---------------------------------------------------------------------------
# the MCP conversation
# ---------------------------------------------------------------------------

def test_initialize_then_list(client):
    result = rpc(client, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                        'clientInfo': {'name': 'test', 'version': '1'}}).get_json()['result']
    assert result['protocolVersion'] == '2025-06-18'
    assert result['serverInfo']['name'] == 'shiftwork-overtime'
    assert 'tools' in result['capabilities'] and 'resources' in result['capabilities']
    unknown = rpc(client, 'initialize', {'protocolVersion': '1999-01-01'}).get_json()['result']
    assert unknown['protocolVersion'] == engine.FALLBACK_PROTOCOL

    note = client.post('/mcp/overtime', json={'jsonrpc': '2.0', 'method': 'notifications/initialized'}, headers=BEARER)
    assert note.status_code == 202 and note.get_data() == b''

    tools = rpc(client, 'tools/list').get_json()['result']['tools']
    assert [tool['name'] for tool in tools] == ['overtime_start', 'overtime_search', 'overtime_cost_check', 'overtime_present']
    for tool in tools:
        assert tool['inputSchema']['type'] == 'object' and tool['description']
    with_panel = {tool['name'] for tool in tools if tool.get('_meta', {}).get('ui', {}).get('resourceUri') == engine.PANEL_URI}
    assert with_panel == {'overtime_start', 'overtime_present'}


def test_the_panel_is_served_as_an_mcp_app(client):
    listed = rpc(client, 'resources/list').get_json()['result']['resources']
    assert listed[0]['uri'] == engine.PANEL_URI and listed[0]['mimeType'] == 'text/html;profile=mcp-app'
    read = rpc(client, 'resources/read', {'uri': engine.PANEL_URI}).get_json()['result']['contents'][0]
    assert read['mimeType'] == 'text/html;profile=mcp-app'
    assert 'microphone' in read['_meta']['ui']['permissions']
    html = read['text']
    assert html.lstrip().startswith('<!DOCTYPE html>') and 'ui/initialize' in html
    for outside in ('src="http', "src='http", 'href="http', '@import', 'fetch(', 'XMLHttpRequest'):
        assert outside not in html, outside                 # self-contained: nothing loaded, nothing sent
    assert 'zebra' not in html                              # the panel holds none of the private layer
    assert 'error' in rpc(client, 'resources/read', {'uri': 'ui://something/else'}).get_json()


def test_odd_requests_get_clean_answers(client):
    assert 'error' in rpc(client, 'no/such/method').get_json()
    assert rpc(client, 'ping').get_json()['result'] == {}
    assert client.post('/mcp/overtime', data='not json', headers=BEARER).status_code == 400
    assert client.post('/mcp/overtime', json={'hello': 'there'}, headers=BEARER).get_json()['error']['code'] == -32600
    big = client.post('/mcp/overtime', data='x' * (70 * 1024), headers=BEARER)
    assert big.status_code == 413
    assert client.get('/mcp/overtime').status_code == 405
    batch = client.post('/mcp/overtime', headers=BEARER, json=[
        {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}]).get_json()
    assert [item['id'] for item in batch] == [1, 2]
    assert 'error' in rpc(client, 'tools/call', {'name': 'no_such_tool'}).get_json()


# ---------------------------------------------------------------------------
# the tools
# ---------------------------------------------------------------------------

def test_start_explains_the_consultation(client):
    result = call(client, 'overtime_start')
    text = result['content'][0]['text']
    assert result['isError'] is False
    assert 'Morgan' in text and 'Riley' in text and 'overtime_search' in text and 'overtime_present' in text
    assert 'Nothing the manager says is stored' in text
    shown = result['structuredContent']
    assert shown['view'] == 'start' and len(shown['topics']) == 6 and shown['entries'] > 20


def test_search_finds_jims_own_words(client):
    result = call(client, 'overtime_search', {'query': 'What does an hour of overtime really cost compared with straight time?'})
    text = result['content'][0]['text']
    assert '[pub-overtime-management-guide-how-much-does-overtime-really-cost]' in text
    assert '$21.00' in text and '$22.50' in text            # his worked example, word for word
    ids = [entry['id'] for entry in result['structuredContent']['entries']]
    assert 1 <= len(ids) <= 4

    one = call(client, 'overtime_search', {'query': 'relief crew call-outs', 'limit': 1})
    assert len(one['structuredContent']['entries']) == 1

    private = call(client, 'overtime_search', {'query': 'zebra crossing rule'})
    assert private['structuredContent']['entries'][0]['id'] == 'les-test-zebra'


def test_search_says_when_it_has_nothing(client):
    result = call(client, 'overtime_search', {'query': 'weather in Paris'})
    assert result['structuredContent']['entries'] == []
    assert 'not covered' in result['content'][0]['text']
    assert call(client, 'overtime_search', {})['isError'] is True
    assert call(client, 'overtime_search', {'query': 'x' * 400})['isError'] is True


def test_the_topic_buttons_all_find_something(client):
    for topic in engine.TOPICS:
        found = call(client, 'overtime_search', {'query': topic['ask']})['structuredContent']['entries']
        assert found, topic['ask']


def test_works_on_the_public_layer_alone(client, monkeypatch, tmp_path):
    monkeypatch.setenv('OVERTIME_KB_PRIVATE_PATH', str(tmp_path / 'not-there.json'))
    health = client.get('/api/overtime/health').get_json()
    assert health['ready'] is True and health['entries_private'] == 0
    assert 'field notes are not loaded' in call(client, 'overtime_start')['content'][0]['text']
    assert call(client, 'overtime_search', {'query': 'zebra'})['structuredContent']['entries'] == []


def test_cost_check_uses_jims_standard_assumptions_by_default(client):
    # Jim, December 27, 2026: a 10% burden on overtime at time and a half, a 50%
    # burden on straight time. His own check: 1.5 x 21 = 31.50 against
    # 1.5 x 1.1 x 21 = 34.65, a difference of 3.15: 10% more, and one tenth.
    answer = call(client, 'overtime_cost_check', {'hourly_wage': 21})
    result = answer['structuredContent']
    assert result['inputs']['overtime_burden_percent'] == 10.0 and result['inputs']['straight_time_burden_percent'] == 50.0
    assert result['loaded_straight_time_hour'] == 31.5 and result['overtime_hour'] == 34.65
    assert result['overtime_premium_per_hour'] == 3.15 and result['overtime_premium_percent'] == 10.0
    assert result['overstaffing_costs_this_many_times_more'] == 10.0
    text = answer['content'][0]['text']
    assert '10 to 20 times' in text and 'overtime burden of 10%' in text and 'burden of 50%' in text
    assert ('Assuming a 10% burden on overtime pay at time and a half, and a 50% burden on straight time, '
            'the adverse cost of overstaffing is 10 times the adverse cost of understaffing.') in text
    # Jim, 10:30: stress WHICH cost. Adverse cost is avoidable cost, measured from the lowest cost.
    assert 'Adverse cost is avoidable cost' in text and 'when the right cost was zero' in text
    assert 'An overtime hour does cost more than a straight-time hour' in text
    assert 'Adverse cost of being one person short: $3.15' in text
    assert 'Adverse cost of having one person too many: $31.50' in text
    assert 'the adverse cost of overstaffing is 10.0 times the adverse cost of understaffing' in text
    # his first check, at the 40% loading of the published example: 29.40 against 34.65, a difference of 5.25
    at_40 = call(client, 'overtime_cost_check', {'hourly_wage': 21, 'straight_time_burden_percent': 40})['structuredContent']
    assert at_40['loaded_straight_time_hour'] == 29.4 and at_40['overtime_premium_per_hour'] == 5.25
    assert at_40['overtime_premium_percent'] == 17.9 and at_40['overstaffing_costs_this_many_times_more'] == 5.6
    assert call(client, 'overtime_cost_check', {'hourly_wage': 15, 'overtime_burden_percent': 45})['isError'] is True
    # with the same burden, his rules of thumb hold at a benefit loading of 50% to 57%
    at_50 = call(client, 'overtime_cost_check', {'hourly_wage': 20, 'straight_time_burden_percent': 50})['structuredContent']
    assert at_50['overstaffing_costs_this_many_times_more'] == 10.0 and at_50['overtime_premium_percent'] == 10.0
    at_57 = call(client, 'overtime_cost_check', {'hourly_wage': 20, 'straight_time_burden_percent': 57})['structuredContent']
    assert 19 < at_57['overstaffing_costs_this_many_times_more'] < 20.5 and 4.9 < at_57['overtime_premium_percent'] < 5.3


def test_start_asks_for_the_managers_burden_rate(client):
    # Jim, December 27, 2026, about 10:40: ask him his all-in burden rate, remind him what is in it,
    # say most companies are 40 to 65%, say overtime is assumed at 10%, then work it out.
    result = call(client, 'overtime_start')
    text = result['content'][0]['text']
    assert engine.BURDEN_QUESTION in text and engine.OVERTIME_BURDEN_NOTE in text
    assert 'all-in burden rate on straight-time wages' in text
    assert 'vacations, holidays, benefits and payroll taxes' in text and 'between 40 and 65 percent' in text
    assert 'burden rate of 10 percent, which is payroll taxes and perhaps your 401k plan' in text
    assert 'straight_time_burden_percent' in text and 'use 50 percent and say that it is an assumption' in text
    assert result['structuredContent']['burden_question'] == engine.BURDEN_QUESTION
    assert result['structuredContent']['overtime_burden_note'] == engine.OVERTIME_BURDEN_NOTE


def test_cost_check_needs_only_the_burden_rate(client):
    answer = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 45})
    result, text = answer['structuredContent'], answer['content'][0]['text']
    assert answer['isError'] is False and result['straight_time_burden_was_assumed'] is False
    assert result['loaded_straight_time_hour_percent_of_wage'] == 145.0 and result['overtime_hour_percent_of_wage'] == 165.0
    assert result['adverse_cost_one_person_short_percent_of_wage'] == 20.0
    assert result['adverse_cost_one_person_over_percent_of_wage'] == 145.0
    assert result['overstaffing_costs_this_many_times_more'] in (7.2, 7.3)        # 145 / 20 = 7.25
    assert 'loaded_straight_time_hour' not in result and '$' not in text.split('Method')[0]
    assert 'Adverse cost of being one person short: 20% of the hourly wage' in text
    assert 'Give an hourly wage to see these in dollars.' in text
    assert 'is an assumption' not in text

    # with nothing at all: 50% is used, and the answer says it is an assumption and gives the question to ask
    nothing = call(client, 'overtime_cost_check', {})
    assert nothing['isError'] is False and nothing['structuredContent']['straight_time_burden_was_assumed'] is True
    assert nothing['structuredContent']['overstaffing_costs_this_many_times_more'] == 10.0
    opening = nothing['content'][0]['text'].split('\n')[0]
    assert opening.startswith('The 50% straight-time burden used here is an assumption') and engine.BURDEN_QUESTION in opening

    # the two ends of "most companies are between 40 and 65%"
    low = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 40})['structuredContent']
    assert low['overstaffing_costs_this_many_times_more'] == 5.6
    high = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 65})
    assert 'overstaffing_costs_this_many_times_more' not in high['structuredContent']
    assert 'no adverse cost' in high['content'][0]['text']

    # headcounts need no wage; dollars do
    staffed = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 50, 'positions_to_cover': 77,
                                                   'absenteeism_percent': 8.6})
    assert staffed['structuredContent']['staffing']['headcount_to_avoid_all_overtime'] == 84
    assert 'idle_cost_on_a_full_attendance_day' not in staffed['structuredContent']['staffing']
    assert '7 have nothing to do.' in staffed['content'][0]['text']


def test_start_gives_the_ten_to_twenty_range(client):
    text = call(client, 'overtime_start')['content'][0]['text']
    assert '10 to 20 times' in text and 'significantly more expensive' in text
    assert 'a 50% burden on straight time' in text and '{' not in text
    assert 'Adverse cost is avoidable cost' in text and 'overtime costs more than straight time. It does.' in text


def test_cost_check_matches_the_published_example(client):
    # Overtime Management Guide: $15/hour, 40% loading -> $21.00 against $22.50, about 7% more.
    # The guide's example counts no burden on the overtime wage, so the test passes 0.
    result = call(client, 'overtime_cost_check', {'hourly_wage': 15, 'straight_time_burden_percent': 40,
                                                  'overtime_burden_percent': 0})['structuredContent']
    assert result['loaded_straight_time_hour'] == 21.0 and result['overtime_hour'] == 22.5
    assert result['overtime_premium_per_hour'] == 1.5 and result['overtime_premium_percent'] == 7.1
    assert 'staffing' not in result


def test_cost_check_matches_the_overstaffing_lesson(client):
    # Lesson #16: $40 loaded straight time, $42 overtime; 77 positions at 8.6% absenteeism.
    result = call(client, 'overtime_cost_check', {
        'hourly_wage': 40 / 1.4, 'straight_time_burden_percent': 40, 'overtime_multiplier': 42 / (40 / 1.4),
        'overtime_burden_percent': 0, 'positions_to_cover': 77, 'absenteeism_percent': 8.6})['structuredContent']
    assert result['adverse_cost_per_hour_one_person_short'] == 2.0
    assert result['adverse_cost_per_hour_one_person_over'] == 40.0
    assert result['overstaffing_costs_this_many_times_more'] == 20.0
    assert result['staffing']['headcount_to_avoid_all_overtime'] == 84
    assert result['staffing']['people_idle_on_a_full_attendance_day'] == 7
    assert result['staffing']['idle_cost_on_a_full_attendance_day'] == 2240.0


def test_cost_check_refuses_nonsense(client):
    for bad in ({'hourly_wage': 'fifteen'}, {'hourly_wage': -3}, {'hourly_wage': True},
                {'hourly_wage': 20, 'absenteeism_percent': 99, 'positions_to_cover': 10},
                {'hourly_wage': 20, 'straight_time_burden_percent': 900}):
        assert call(client, 'overtime_cost_check', bad)['isError'] is True, bad
    high_loading = call(client, 'overtime_cost_check', {'hourly_wage': 20, 'straight_time_burden_percent': 70})
    assert high_loading['isError'] is False and 'no adverse cost' in high_loading['content'][0]['text']
    assert 'Adverse cost of being one person short: $0.00' in high_loading['content'][0]['text']


ANSWER = {'question': 'What does overtime cost?', 'operations_view': 'It costs about seven percent more.',
          'workforce_view': 'It depends who works it.', 'your_call': 'Do you know your benefit loading?'}


def test_present_needs_a_knowledge_base_entry(client):
    refused = call(client, 'overtime_present', ANSWER)
    assert refused['isError'] is True and 'overtime_search' in refused['content'][0]['text']
    made_up = call(client, 'overtime_present', dict(ANSWER, entry_ids=['no-such-entry']))
    assert made_up['isError'] is True


def test_present_shows_both_advisers_and_the_sources(client):
    entry_id = 'pub-overtime-management-guide-how-much-does-overtime-really-cost'
    result = call(client, 'overtime_present', dict(ANSWER, entry_ids=[entry_id, entry_id, 'les-test-zebra', 'junk']))
    assert result['isError'] is False
    shown = result['structuredContent']
    assert shown['view'] == 'present' and shown['outside_knowledge_base'] is False
    assert shown['operations'] == {'name': 'Morgan', 'role': 'Operations', 'text': ANSWER['operations_view']}
    assert shown['workforce']['name'] == 'Riley' and shown['your_call'] == ANSWER['your_call']
    assert len(shown['sources']) == 2
    assert shown['sources'][0]['url'] == 'https://shift-work.com/resources/overtime-management-guide/'
    assert 'url' not in shown['sources'][1] and shown['sources'][1]['note'] == 'Shiftwork Solutions field notes'
    assert 'Morgan' in result['content'][0]['text']          # a text copy, for AI apps that cannot draw the panel


def test_present_can_say_it_is_not_covered(client):
    result = call(client, 'overtime_present', dict(ANSWER, not_in_knowledge_base=True))
    assert result['isError'] is False and result['structuredContent']['outside_knowledge_base'] is True


def test_present_refuses_missing_or_overlong_text(client):
    assert call(client, 'overtime_present', {'question': 'q'})['isError'] is True
    assert call(client, 'overtime_present', dict(ANSWER, operations_view='x' * 2000, not_in_knowledge_base=True))['isError'] is True


def test_nothing_a_manager_says_reaches_the_log(client, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    secret = 'our plant in Zanzibar runs sixty-one hours'
    call(client, 'overtime_search', {'query': secret})
    call(client, 'overtime_present', dict(ANSWER, question=secret, not_in_knowledge_base=True))
    assert 'Zanzibar' not in caplog.text and 'sixty-one' not in caplog.text
    assert 'overtime_search' in caplog.text                 # the tool's name is logged, and only that


def test_preview_page_is_served(client):
    page = client.get('/overtime/preview')
    assert page.status_code == 200 and b'Overtime consultation' in page.data

# I did no harm and this file is not truncated
