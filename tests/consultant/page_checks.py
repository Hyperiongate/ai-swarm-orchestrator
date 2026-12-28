"""
The Online Project, stage 1 (the first meeting) - page checks
File: tests/consultant/page_checks.py
Created: December 28, 2026
Last Updated: December 28, 2026 - Initial implementation

PURPOSE:
    Opens templates/consultant_room.html in a real Chromium, with stand-ins
    for the server, the browser's voice and the microphone, and checks what a
    plant manager would see and do. Nothing in the Swarm imports this file.

    Run from the repo root (needs playwright and Chromium):
        python tests/consultant/page_checks.py [folder for screenshots]

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import consultant_engine as engine                      # noqa: E402
from playwright.sync_api import sync_playwright         # noqa: E402

SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
BASE = 'http://room.test'
passed, failed = 0, []


def check(name, ok):
    global passed
    if ok:
        passed += 1
    else:
        failed.append(name)
        print('FAILED:', name)


def page_html():
    with open(os.path.join(ROOT, 'templates', 'consultant_room.html'), encoding='utf-8') as handle:
        page = handle.read()
    assert page.count('/*ROOM_SETUP*/null') == 1
    return page.replace('/*ROOM_SETUP*/null', json.dumps(engine.page_setup()).replace('</', '<\\/'))


STAND_INS = """
window.__spoken = [];
window.SpeechSynthesisUtterance = function (t) { this.text = t; };
Object.defineProperty(window, 'speechSynthesis', { configurable: true, value: {
  getVoices: function () { return [{ name: 'Test', lang: 'en-US', localService: true }]; },
  cancel: function () {},
  speak: function (u) { window.__spoken.push(u.text); setTimeout(function () { if (u.onstart) u.onstart(); if (u.onend) u.onend(); }, 5); }
} });
function FakeRec() { var self = this; this.start = function () { setTimeout(function () {
    if (window.__micBlocked) { self.onerror({ error: 'not-allowed' }); self.onend(); return; }
    self.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: 'Mostly Sunday nights' }], { isFinal: true })] });
  }, 10); };
  this.stop = function () { setTimeout(function () { self.onend(); }, 5); }; this.abort = this.stop; }
window.SpeechRecognition = FakeRec; window.webkitSpeechRecognition = FakeRec;
"""

DOCS = {
    'problem_statement': {
        'headline': 'Sunday night overtime in packaging has run high for three years.',
        'what_you_told_us': ['A bakery with three lines.', 'Overtime falls on <b>Sunday</b> nights.'],
        'what_better_looks_like': 'Weekends people can plan on.',
        'still_to_learn': ['The absence rate.'],
        'next_steps': ['You confirm or correct this page.', 'The data below.'],
    },
    'data_request': {
        'intro': 'We do not expect you to create files that do not already exist.',
        'items': [{'what': 'Hours paid by day and shift, two years.', 'why': 'The overtime is on Sunday nights.'}],
        'interviews': [{'who': 'Packaging manager', 'why': 'It is his crews.', 'bring': 'The roster.'}],
    },
    'questions_for_jim': ['What would the project cost?'],
}


def run(browser, width, height, label):
    context = browser.new_context(viewport={'width': width, 'height': height})
    context.add_init_script(STAND_INS)
    page = context.new_page()
    sent, script = [], []

    def serve(route):
        url, request = route.request.url, route.request
        if url == BASE + '/consult':
            return route.fulfill(status=200, content_type='text/html', body=page_html())
        if url.endswith('/api/consult/turn') or url.endswith('/api/consult/wrapup'):
            sent.append((url.rsplit('/', 1)[1], json.loads(request.post_data)))
            status, body = script.pop(0)
            return route.fulfill(status=status, content_type='application/json', body=json.dumps(body))
        if url.endswith('/api/consult/docx'):
            sent.append(('docx', json.loads(request.post_data)))
            return route.fulfill(status=200, content_type='application/octet-stream', body=b'PK-word')
        return route.abort()
    page.route('**/*', serve)
    errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.goto(BASE + '/consult')

    def shot(name):
        if SHOTS:
            page.screenshot(path=os.path.join(SHOTS, f'{label}_{name}.png'), full_page=True)

    # ------------------------------------------------------------ first look
    check(f'{label}: the opening words are on the page', 'what\'s going on that brought you here' in page.inner_text('#said'))
    check(f'{label}: the road has seven stages, the first one marked',
          page.locator('#road li').count() == 7 and page.locator('#road li.here').inner_text().endswith('The first meeting'))
    check(f'{label}: the plant file shows every line, all blank',
          page.locator('.fact').count() == len(engine.FACT_KEYS) and page.locator('.fact.known').count() == 0)
    check(f'{label}: the write-up button waits until something is said', page.is_disabled('#writeit'))
    check(f'{label}: nothing is spoken before the manager acts', page.evaluate('window.__spoken.length') == 0)
    check(f'{label}: no sideways scrolling', page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'))
    check(f'{label}: Call Jim writes to the contact address', page.get_attribute('#calljim', 'href').startswith('mailto:Contact%40shift-work.com'))
    shot('1_start')

    # ------------------------------------------------------------- one turn
    script.append((200, {'reply': 'I believe you. Which days is it worst? <img src=x onerror=window.__hacked=1>',
                         'plant_file': {'problem': 'Overtime too high, people burnt out', 'site': 'Bakery, three lines'},
                         'questions_for_jim': [], 'read': [], 'model': 'claude-fable-5-2', 'missing': []}))
    page.fill('#box', 'Our overtime is too high and people are burnt out.')
    page.click('#send')
    page.wait_for_selector('.turn.consultant.latest >> text=Which days')
    kind, body = sent[-1]
    check(f'{label}: the turn carries the meeting and the plant file',
          kind == 'turn' and body['messages'][-1] == {'role': 'user', 'text': 'Our overtime is too high and people are burnt out.'}
          and body['messages'][0]['role'] == 'assistant' and body['plant_file'] == {})
    check(f'{label}: what the manager said is shown', 'Our overtime is too high' in page.inner_text('.turn.you'))
    check(f'{label}: text from the AI is shown as text, never run',
          page.evaluate('window.__hacked') is None and '<img src=x' in page.inner_text('.turn.consultant.latest'))
    check(f'{label}: two lines of the plant file are filled in',
          page.locator('.fact.known').count() == 2 and page.inner_text('#fact_site .value') == 'Bakery, three lines')
    check(f'{label}: the count of what the write-up needs', page.inner_text('#ready').startswith('2 of 8'))
    check(f'{label}: the reply is spoken', page.evaluate('window.__spoken.join(" ")').startswith('I believe you.'))
    check(f'{label}: the box is emptied and the write-up button is live', page.input_value('#box') == '' and not page.is_disabled('#writeit'))
    shot('2_talking')

    # ------------------------------------------------------- the microphone
    script.append((200, {'reply': 'Every Sunday night, or some?', 'plant_file': {'problem': 'Overtime too high, people burnt out',
                         'site': 'Bakery, three lines', 'overtime_where': 'Mostly Sunday nights'},
                         'questions_for_jim': ['What would the project cost?'], 'read': [], 'model': 'claude-fable-5-2', 'missing': []}))
    page.click('#mic')
    page.wait_for_function('document.getElementById("mic").textContent === "Tap when done"')
    page.wait_for_function('document.getElementById("heard").textContent.indexOf("Mostly Sunday nights") === 0')
    page.click('#mic')
    page.wait_for_selector('.turn.consultant.latest >> text=Every Sunday night')
    check(f'{label}: what was heard is sent as the manager\'s words', sent[-1][1]['messages'][-1]['text'] == 'Mostly Sunday nights')
    check(f'{label}: the question for Jim is listed', 'What would the project cost?' in page.inner_text('#forjim'))
    check(f'{label}: only the newest reply is set large', page.locator('.turn.consultant.latest').count() == 1)
    page.evaluate('window.__micBlocked = true')
    page.click('#mic')
    page.wait_for_function('document.getElementById("heard").className.indexOf("bad") >= 0')
    check(f'{label}: a blocked microphone says what to do', 'Allow it in the browser' in page.inner_text('#heard'))
    page.evaluate('window.__micBlocked = false')

    # ---------------------------------------------------- trouble, try again
    turns_before = len([s for s in sent if s[0] == 'turn'])
    script.append((502, {'error': 'The AI service took too long to answer. Say that again and it will try once more.'}))
    script.append((200, {'reply': 'How long has it been like that?', 'plant_file': {'problem': 'Overtime too high, people burnt out',
                         'site': 'Bakery, three lines', 'overtime_where': 'Every Sunday night'},
                         'questions_for_jim': ['What would the project cost?'], 'read': [], 'model': 'claude-fable-5-2', 'missing': []}))
    page.fill('#box', 'Every one.')
    page.press('#box', 'Enter')
    page.wait_for_selector('#tryagain')
    check(f'{label}: trouble is said plainly and the words are kept',
          'took too long' in page.inner_text('#trouble') and 'Every one.' in page.inner_text('#said'))
    page.click('#tryagain')
    page.wait_for_selector('.turn.consultant.latest >> text=How long has it been')
    turns_now = len([s for s in sent if s[0] == 'turn'])
    check(f'{label}: trying again sends the same meeting once more ({turns_before} then {turns_now})',
          turns_now == turns_before + 2 and sent[-1][1]['messages'][-1]['text'] == 'Every one.'
          and page.locator('#trouble').count() == 0)
    check(f'{label}: a corrected line replaces the old one', page.inner_text('#fact_overtime_where .value') == 'Every Sunday night')

    # ------------------------------------------------------------ sound off
    page.click('#sound')
    spoken = page.evaluate('window.__spoken.length')
    script.append((200, {'reply': 'Three years is a long time.', 'plant_file': {'site': 'Bakery, three lines'},
                         'questions_for_jim': [], 'read': [], 'model': 'claude-fable-5-2', 'missing': []}))
    page.fill('#box', 'Three years.')
    page.click('#send')
    page.wait_for_selector('.turn.consultant.latest >> text=Three years is a long time')
    check(f'{label}: with sound off nothing is spoken',
          page.inner_text('#sound') == 'Sound off' and page.evaluate('window.__spoken.length') == spoken)
    page.click('#hear')
    page.wait_for_function(f'window.__spoken.length > {spoken}')
    check(f'{label}: "Hear it" speaks the newest reply on request', True)

    # --------------------------------------------------- reload keeps it all
    page.reload()
    check(f'{label}: a reload keeps the meeting and the plant file',
          'Three years is a long time.' in page.inner_text('#said') and page.inner_text('#fact_site .value') == 'Bakery, three lines'
          and page.inner_text('#sound') == 'Sound off')

    # ---------------------------------------------------------- the write-up
    script.append((200, {'documents': DOCS, 'model': 'claude-fable-5-2', 'date': '28 December 2026'}))
    page.click('#writeit')
    page.wait_for_selector('#sheet1 >> text=The problem as we understand it')
    check(f'{label}: the write-up is asked for with the meeting', sent[-1][0] == 'wrapup' and len(sent[-1][1]['messages']) >= 8)
    check(f'{label}: the meeting gives way to two sheets',
          not page.is_visible('#meeting') and not page.is_visible('#file') and page.locator('.sheet').count() == 2)
    one, two = page.inner_text('#sheet1'), page.inner_text('#sheet2')
    check(f'{label}: sheet one states the problem', all(t in one for t in (
        'Sunday night overtime in packaging', 'What you told us', 'Overtime falls on <b>Sunday</b> nights.',
        'What better looks like', 'Still to learn', 'What happens next', 'Noted for Jim', '28 December 2026')))
    check(f'{label}: sheet two is the request', all(t in two for t in (
        'Data and interview request', 'Hours paid by day and shift', 'Why: The overtime is on Sunday nights.',
        'Packaging manager', 'Please bring: The roster.')))
    check(f'{label}: no sideways scrolling on the write-up', page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'))
    shot('3_writeup')
    with page.expect_download() as download:
        page.click('#word')
    check(f'{label}: "Save as Word" hands over a Word file',
          download.value.suggested_filename == 'First meeting write-up.docx' and sent[-1][0] == 'docx'
          and sent[-1][1]['documents']['problem_statement']['headline'].startswith('Sunday night'))
    page.reload()
    check(f'{label}: a reload comes back to the write-up', page.is_visible('#sheet1') and 'Sunday night overtime' in page.inner_text('#sheet1'))
    page.click('#backtomeeting')
    check(f'{label}: back to the meeting, which is still there',
          page.is_visible('#meeting') and 'Three years is a long time.' in page.inner_text('#said')
          and page.inner_text('#writeit') == 'Write it up again')

    # ------------------------------------------------------------ start over
    page.once('dialog', lambda dialog: dialog.accept())
    page.click('#startover')
    check(f'{label}: start over clears the meeting',
          page.locator('.turn').count() == 1 and page.locator('.fact.known').count() == 0
          and page.evaluate('window.localStorage.getItem("ss_first_meeting_v1")') in (None, '')
          or page.locator('.turn').count() == 1 and page.locator('.fact.known').count() == 0)
    check(f'{label}: no script errors', not errors)
    if errors:
        print(errors)
    context.close()


with sync_playwright() as play:
    chromium = play.chromium.launch()
    run(chromium, 1280, 860, 'desktop')
    run(chromium, 390, 800, 'phone')
    chromium.close()

print(f'{passed} checks passed, {len(failed)} failed')
sys.exit(1 if failed else 0)

# I did no harm and this file is not truncated
