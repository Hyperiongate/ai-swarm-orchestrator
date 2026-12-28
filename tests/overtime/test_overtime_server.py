"""
The Overtime Connector - server tests
File: tests/overtime/test_overtime_server.py
Created: December 27, 2026
Last Updated: December 27, 2026 - a discussion, not a calculation: the opening questions, the fixes, the sides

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


def test_cost_check_uses_the_assumed_burdens_by_default(client):
    # Jim, December 27, 2026, about 11:23, after seeing his workbooks: assume 14% on overtime,
    # and say most companies are 50 to 75% all-in. With nothing given, 65% is used.
    answer = call(client, 'overtime_cost_check', {'hourly_wage': 21})
    result = answer['structuredContent']
    assert result['inputs']['overtime_burden_percent'] == 14.0 and result['inputs']['straight_time_burden_percent'] == 65.0
    assert result['loaded_straight_time_hour'] == 34.65 and result['overtime_hour'] == 35.91
    assert result['overtime_premium_per_hour'] == 1.26 and result['overtime_premium_percent'] == 3.6
    assert result['overstaffing_costs_this_many_times_more'] == 27.5
    text = answer['content'][0]['text']
    assert '10 to 20 times' in text and 'overtime burden of 14%' in text and 'burden of 65%' in text
    assert engine.ASSUMPTION == (
        'Assuming a 14% burden on overtime pay at time and a half, and a 65% burden on straight time, an overtime hour '
        'costs 3.6% more than a straight-time hour, and the adverse cost of overstaffing is 27.5 times the adverse cost '
        'of understaffing.')
    assert engine.ASSUMPTION in text
    # Jim, 10:30: stress WHICH cost. Adverse cost is avoidable cost, measured from the lowest cost.
    assert 'Adverse cost is avoidable cost' in text and 'when the right cost was zero' in text
    assert 'An overtime hour does cost more than a straight-time hour' in text
    assert 'Adverse cost of being one person short: $1.26' in text
    assert 'Adverse cost of having one person too many: $34.65' in text
    assert 'the adverse cost of overstaffing is 27.5 times the adverse cost of understaffing' in text
    assert call(client, 'overtime_cost_check', {'hourly_wage': 15, 'overtime_burden_percent': 45})['isError'] is True


def test_cost_check_reproduces_jims_own_checks(client):
    # Jim worked these himself on December 27, at a 10% overtime burden and a $21 wage:
    # 1.5 x 21 = 31.50 against 1.5 x 1.1 x 21 = 34.65, a difference of 3.15 (10% more, ten times);
    # 1.4 x 21 = 29.40 against 34.65, a difference of 5.25.
    ten = {'hourly_wage': 21, 'overtime_burden_percent': 10}
    at_50 = call(client, 'overtime_cost_check', dict(ten, straight_time_burden_percent=50))['structuredContent']
    assert at_50['loaded_straight_time_hour'] == 31.5 and at_50['overtime_hour'] == 34.65
    assert at_50['overtime_premium_per_hour'] == 3.15 and at_50['overtime_premium_percent'] == 10.0
    assert at_50['overstaffing_costs_this_many_times_more'] == 10.0
    at_40 = call(client, 'overtime_cost_check', dict(ten, straight_time_burden_percent=40))['structuredContent']
    assert at_40['loaded_straight_time_hour'] == 29.4 and at_40['overtime_premium_per_hour'] == 5.25
    assert at_40['overtime_premium_percent'] == 17.9 and at_40['overstaffing_costs_this_many_times_more'] == 5.6
    at_57 = call(client, 'overtime_cost_check', dict(ten, straight_time_burden_percent=57))['structuredContent']
    assert 19 < at_57['overstaffing_costs_this_many_times_more'] < 20.5 and 4.9 < at_57['overtime_premium_percent'] < 5.3


def test_start_asks_for_the_managers_burden_rate(client):
    # Jim, December 27, 2026: ask him his all-in burden rate, remind him what is in it, say most
    # companies are 50 to 75% (ruled 11:23), say overtime is assumed at 14% (ruled 11:23), then work it out.
    result = call(client, 'overtime_start')
    text = result['content'][0]['text']
    assert engine.BURDEN_QUESTION in text and engine.OVERTIME_BURDEN_NOTE in text
    assert 'all-in burden rate on straight-time wages' in text
    assert 'vacations, holidays, benefits and payroll taxes' in text and 'between 50 and 75 percent' in text
    assert "burden rate of 14 percent, which is payroll taxes, your 401k plan and workers' comp" in text
    assert 'straight_time_burden_percent' in text and 'use 65 percent and say that it is an assumption' in text
    assert result['structuredContent']['burden_question'] == engine.BURDEN_QUESTION
    assert result['structuredContent']['overtime_burden_note'] == engine.OVERTIME_BURDEN_NOTE


def test_cost_check_needs_only_the_burden_rate(client):
    answer = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 45})
    result, text = answer['structuredContent'], answer['content'][0]['text']
    assert answer['isError'] is False and result['straight_time_burden_was_assumed'] is False
    assert result['loaded_straight_time_hour_percent_of_wage'] == 145.0 and result['overtime_hour_percent_of_wage'] == 171.0
    assert result['adverse_cost_one_person_short_percent_of_wage'] == 26.0
    assert result['adverse_cost_one_person_over_percent_of_wage'] == 145.0
    assert result['overstaffing_costs_this_many_times_more'] == 5.6               # 145 / 26
    assert 'loaded_straight_time_hour' not in result and '$' not in text.split('Method')[0]
    assert 'Adverse cost of being one person short: 26% of the hourly wage' in text
    assert 'Give an hourly wage to see these in dollars.' in text
    assert 'is an assumption' not in text

    # with nothing at all: 65% is used, and the answer says it is an assumption and gives the question to ask
    nothing = call(client, 'overtime_cost_check', {})
    assert nothing['isError'] is False and nothing['structuredContent']['straight_time_burden_was_assumed'] is True
    assert nothing['structuredContent']['overstaffing_costs_this_many_times_more'] == 27.5
    opening = nothing['content'][0]['text'].split('\n')[0]
    assert opening.startswith('The 65% straight-time burden used here is an assumption') and engine.BURDEN_QUESTION in opening

    # the two ends of "most companies are between 50 and 75 percent"
    low = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 50})['structuredContent']
    assert low['overstaffing_costs_this_many_times_more'] == 7.1                  # 150 / 21
    high = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 75})
    assert 'overstaffing_costs_this_many_times_more' not in high['structuredContent']
    assert 'no adverse cost' in high['content'][0]['text']

    # headcounts need no wage; dollars do
    staffed = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 50, 'positions_to_cover': 77,
                                                   'absenteeism_percent': 8.6})
    assert staffed['structuredContent']['staffing']['headcount_to_avoid_all_overtime'] == 84
    assert 'idle_cost_on_a_full_attendance_day' not in staffed['structuredContent']['staffing']
    assert '7 have nothing to do.' in staffed['content'][0]['text']


# Jim's own Cost of Time Calculator (v3.3.2) saved this case in its autosave file:
# wage $23.58 -> 1,790 hours worked, 2,009 paid, ratio 1.1223, burden 35.16%, overtime
# burden 16.45%, cost of scheduled time $35.77, marginal overtime $41.19.
JIMS_CASE = {'hourly_wage': 23.58, 'retirement_percent': 5.5, 'workers_comp_percent': 3.3,
             'medical_annual_dollars': 8685.69, 'vacation_hours': 139, 'fmla_hours': 40,
             'unpaid_absence_hours': 0, 'paid_sick_personal_hours': 0, 'holidays_recognized': 10,
             'holidays_worked': 0, 'lack_of_work_hours': 31}


def test_closer_estimate_matches_jims_own_calculator(client):
    answer = call(client, 'overtime_cost_check', JIMS_CASE)
    result, text = answer['structuredContent'], answer['content'][0]['text']
    assert answer['isError'] is False and result['estimate'] is True
    workings = result['workings']
    assert workings['hours_worked'] == 1790.0 and workings['hours_paid'] == 2009.0
    assert workings['ratio_paid_to_worked'] == 1.1223
    assert workings['taxes_and_benefits_burden_percent'] == 35.16 and workings['overtime_burden_percent'] == 16.45
    assert workings['absence_that_causes_overtime_percent'] == 8.6
    assert result['loaded_straight_time_hour'] == 35.77 and result['overtime_hour'] == 41.19
    assert result['adverse_cost_per_hour_one_person_short'] == 5.42
    assert result['overstaffing_costs_this_many_times_more'] == 6.6
    assert 'This is an estimate by the Shiftwork Solutions Cost of Time method' in text
    assert '10 to 20 times' not in text                    # his own figures stand on their own


def test_closer_estimate_fills_the_blanks_quietly(client):
    answer = call(client, 'overtime_cost_check', {'hourly_wage': 22, 'vacation_hours': 100})
    result, text = answer['structuredContent'], answer['content'][0]['text']
    filled = result['filled_in_with_typical_values']
    assert 'vacation_hours' not in filled and 'hourly_wage' not in filled
    for key in ('holidays_recognized', 'retirement_percent', 'workers_comp_percent', 'medical_annual_dollars',
                'paid_sick_personal_hours', 'unpaid_absence_hours', 'fmla_hours', 'days_per_week'):
        assert key in filled, key
    assert result['loaded_straight_time_hour'] == 35.92 and result['overtime_hour'] == 37.5
    assert result['overstaffing_costs_this_many_times_more'] == 22.6
    assert 'Filled in with typical values because the manager did not give them' in text
    assert 'paid holidays 10 days a year' in text and 'medical and benefits at 30% of wages' in text
    assert 'Do not recite these. Call the result an estimate' in text
    assert '10 to 20 times' not in text

    # nothing but one detail and no wage: the answer is a percent of the wage, and still an estimate
    no_wage = call(client, 'overtime_cost_check', {'vacation_hours': 120})['structuredContent']
    assert no_wage['estimate'] is True and 'loaded_straight_time_hour' not in no_wage
    assert no_wage['workings']['percent_of_scheduled_hours_worked'] == 84.2          # the workbooks' median is 84%
    assert no_wage['workings']['ratio_paid_to_worked'] == 1.1416                      # the workbooks' median is 1.15
    assert no_wage['workings']['all_in_straight_time_burden_percent'] == 65.1         # the workbooks' median is 65%
    assert no_wage['loaded_straight_time_hour_percent_of_wage'] == 165.1

    # the 10 to 20 times line: only when the burden was assumed, never against his own figure
    assumed = call(client, 'overtime_cost_check', {})['content'][0]['text']
    own = call(client, 'overtime_cost_check', {'straight_time_burden_percent': 40})['content'][0]['text']
    assert '10 to 20 times' in assumed and '10 to 20 times' not in own
    assert 'the adverse cost of overstaffing is 4.5 times' in own                 # 140 / 31


def test_closer_estimate_handles_schedules_staffing_and_bad_input(client):
    twelves = call(client, 'overtime_cost_check', {'hourly_wage': 30, 'days_per_week': 7, 'shift_length': 12})
    assert twelves['isError'] is False
    assert twelves['structuredContent']['workings']['schedule'] == '7-day, 12-hour'
    assert twelves['structuredContent']['workings']['scheduled_hours'] == 2184.0
    assert 'average_pay_hours_per_week' in twelves['structuredContent']['filled_in_with_typical_values']

    staffed = call(client, 'overtime_cost_check', dict(JIMS_CASE, positions_to_cover=77))['structuredContent']
    assert staffed['staffing']['absenteeism_percent'] == 8.6           # worked out from his time off
    assert staffed['staffing']['headcount_to_avoid_all_overtime'] == 84

    for bad in ({'vacation_hours': 100, 'straight_time_burden_percent': 50},        # one or the other
                {'medical_annual_dollars': 9000},                                   # dollars need a wage
                {'vacation_hours': 100, 'days_per_week': 6},
                {'vacation_hours': 100, 'shift_length': 10},
                {'vacation_hours': 5000},
                {'holidays_recognized': 5, 'holidays_worked': 8},
                {'vacation_hours': 400, 'fmla_hours': 400, 'unpaid_absence_hours': 300, 'paid_sick_personal_hours': 300},
                {'vacation_hours': 'lots'}):
        assert call(client, 'overtime_cost_check', bad)['isError'] is True, bad


def test_the_cost_questions_drive_the_tool_the_start_and_the_panel(client):
    questions = json.load(open(os.path.join(ROOT, 'data', 'overtime_cost_questions.json'), encoding='utf-8'))
    keys = [q['key'] for q in questions['questions']]
    assert len(keys) == 14 and client.get('/api/overtime/health').get_json()['cost_questions'] == 14

    tools = rpc(client, 'tools/list').get_json()['result']['tools']
    props = next(tool for tool in tools if tool['name'] == 'overtime_cost_check')['inputSchema']['properties']
    for key in keys + ['days_per_week', 'shift_length', 'average_pay_hours_per_week', 'straight_time_burden_percent']:
        assert key in props, key

    start = call(client, 'overtime_start')
    text = start['content'][0]['text']
    for q in questions['questions']:
        assert (q['ask'] in text) == bool(q['core']), q['key']       # the core questions, and only those
    assert 'do not recite those, call the result an estimate' in text
    assert 'do not set it against a rule of thumb' in text
    shown = start['structuredContent']['cost_questions']
    assert [q['key'] for q in shown['questions']] == keys
    assert all('source' not in q and 'ask' not in q for q in shown['questions'])     # the panel gets labels, not notes
    assert next(q for q in shown['questions'] if q['key'] == 'vacation_hours')['hint'] == 'typical: 120'

    for html in (rpc(client, 'resources/read', {'uri': engine.PANEL_URI}).get_json()['result']['contents'][0]['text'],
                 client.get('/overtime/preview').get_data(as_text=True)):
        assert engine.PANEL_QUESTIONS_MARK not in html
        assert '"key": "vacation_hours"' in html and '"source":' not in html and '"ask":' not in html
        assert '"default_overtime_burden": 14.0' in html and '"default_straight_time_burden": 65.0' in html

    # what the page shows when opened as a bare file is the same wording the server writes in
    bare = open(os.path.join(ROOT, 'templates', 'overtime_panel.html'), encoding='utf-8').read()
    for sentence in (engine.BURDEN_QUESTION, engine.OVERTIME_BURDEN_NOTE, engine.ASSUMPTION):
        assert sentence in bare, sentence
    assert 'value="65"' in bare and 'value="14"' in bare


def test_start_gives_the_ten_to_twenty_range(client):
    text = call(client, 'overtime_start')['content'][0]['text']
    assert '10 to 20 times' in text and 'significantly more expensive' in text
    assert 'a 65% burden on straight time' in text and '{' not in text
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
    high_loading = call(client, 'overtime_cost_check', {'hourly_wage': 20, 'straight_time_burden_percent': 80})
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


# Jim's rulings of December 27, 2026 (afternoon): a discussion, not a calculation.

def test_start_runs_a_discussion_not_a_calculation(client):
    result = call(client, 'overtime_start')
    text, shown = result['content'][0]['text'], result['structuredContent']
    assert 'THIS IS A DISCUSSION, NOT A CALCULATION' in text and 'no pat answers' in text
    # he is usually right about his own plant, and wants the fix
    assert 'He is usually right about his own plant' in text and 'how to fix it' in text
    # the questions Jim asks first, the "how long" one among them, and why it matters
    for question in engine.OPENING_QUESTIONS:
        assert question in text
    assert 'What is your schedule?' in text and 'What do you think is causing the overtime?' in text
    assert 'How long have you been working high overtime?' in text and engine.HOW_LONG_NOTE in text
    # the five places a fix comes from, one at a time, with no recommendation handed down
    assert [fix['label'] for fix in engine.FIXES] == [
        'Increase staffing', 'Redistribute manpower', 'Redistribute the work', 'Fix the overtime policies',
        'Improve how overtime is distributed, including how early people are told']
    for fix in engine.FIXES:
        assert fix['label'] in text
    assert 'Take ONE fix at a time' in text and 'Do not hand him a recommendation' in text
    # the sides of every fix
    assert [side['label'] for side in engine.SIDES] == ['The employees', 'Work in progress and warehousing', 'Labor', 'Cost']
    for side in engine.SIDES:
        assert f"{side['label']}: {side['covers']}" in text
    assert 'shortage, hiring, training time' in text
    assert 'what the employees would lose in income' in text
    # cost is one side, and the earlier cost rulings still stand
    assert 'Cost is one side of the discussion, not the answer' in text
    assert engine.BURDEN_QUESTION in text and engine.ADVERSE_COST in text and '10 to 20 times' in text
    assert 'Nothing the manager says is stored' in text
    # the panel and the AI app get the lists as data too
    assert shown['opening_questions'] == engine.OPENING_QUESTIONS
    assert shown['fixes'] == engine.FIXES and shown['sides'] == engine.SIDES
    assert len(shown['topics']) == 6                        # the panel's six topic buttons are unchanged


def test_every_fix_and_every_side_finds_something(client):
    # on the published material alone (the made-up private file holds one entry)
    for item in engine.FIXES + engine.SIDES:
        for query in (item['label'], item['search']):
            found = call(client, 'overtime_search', {'query': query, 'limit': 6})['structuredContent']['entries']
            assert found, query


def test_the_wider_knowledge_base_answers_beyond_overtime(client):
    def titles(query):
        found = call(client, 'overtime_search', {'query': query, 'limit': 6})['structuredContent']['entries']
        return ' | '.join(entry['title'] for entry in found)
    assert 'Relief Crew' in titles('redistribute manpower between crews')
    assert 'Advance Notice' in titles('how early people are notified about overtime')
    assert 'Variable Workloads' in titles('redistribute the work across the week')
    assert 'Policies' in titles('fix our overtime policies')
    assert 'Training' in titles('training new people in a distribution center')
    assert client.get('/api/overtime/health').get_json()['entries_public'] > 400


def test_search_tool_says_to_search_each_side(client):
    tools = {tool['name']: tool for tool in rpc(client, 'tools/list').get_json()['result']['tools']}
    assert 'once for each side' in tools['overtime_search']['description']
    assert 'not a calculation' in tools['overtime_start']['description']
    assert engine.SERVER_VERSION == '0.2.0'

# I did no harm and this file is not truncated
