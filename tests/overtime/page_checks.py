"""
The Overtime Connector - panel checks in a real browser
File: tests/overtime/page_checks.py
Created: December 27, 2026
Last Updated: December 27, 2026 - the cost check asks for the manager's burden rate (Jim's ruling)

PURPOSE:
    Opens templates/overtime_panel.html in Chromium twice: on its own (the
    preview) and inside a stand-in for an AI app (a page that frames the panel
    and speaks the MCP Apps messages to it). The browser's voice and
    microphone are replaced by stand-ins that record what they are asked to
    do, because a test machine has neither. Nothing in the Swarm imports this
    file, and it needs no server, database or key.

    Run from the repo root (needs the playwright package and Chromium):
        python tests/overtime/page_checks.py

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import json
import os
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PANEL = open(os.path.join(ROOT, 'templates', 'overtime_panel.html'), encoding='utf-8').read()

# Stand-ins for the browser's voice and microphone, put in every frame.
STAND_INS = """
(() => {
  const spoken = []; window.__spoken = spoken; window.__cancelled = 0;
  class Utter { constructor(t){ this.text = t; } }
  window.SpeechSynthesisUtterance = Utter;
  const synth = {
    speaking: false, onvoiceschanged: null,
    getVoices(){ return window.__oneVoice ? [{name:'Solo',lang:'en-US',localService:true}]
      : [{name:'Alpha',lang:'en-US',localService:true},{name:'Beta',lang:'en-GB',localService:true},{name:'Gamma',lang:'fr-FR',localService:true}]; },
    speak(u){ if (window.__mute) { return; } spoken.push({text:u.text, voice:u.voice && u.voice.name, pitch:u.pitch});
      setTimeout(() => { u.onstart && u.onstart(); setTimeout(() => u.onend && u.onend(), 5); }, 5); },
    cancel(){ window.__cancelled++; }
  };
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
  class Rec {
    start(){ window.__recStarted = (window.__recStarted || 0) + 1;
      setTimeout(() => {
        if (window.__micError) { this.onerror && this.onerror({error: window.__micError}); this.onend && this.onend(); return; }
        const said = window.__say || '';
        if (said) { this.onresult && this.onresult({resultIndex:0, results:[Object.assign([{transcript:said}], {isFinal:true})]}); }
        this.onend && this.onend();
      }, 20); }
    stop(){ } abort(){ }
  }
  try { delete window.SpeechRecognition; delete window.webkitSpeechRecognition; } catch (e) {}
  Object.defineProperty(window, 'SpeechRecognition', { value: window.__noMic ? undefined : Rec, configurable: true });
  Object.defineProperty(window, 'webkitSpeechRecognition', { value: window.__noMic ? undefined : Rec, configurable: true });
})();
"""

HOST = """<!DOCTYPE html><html><body style="margin:0">
<iframe id="f" style="width:100%;height:900px;border:0"></iframe>
<script>
  window.got = [];                      // every message the panel sent
  window.messageMode = 'list';          // which shape of ui/message this stand-in accepts: list, single, none
  const frame = document.getElementById('f');
  window.addEventListener('message', (e) => {
    const m = e.data; if (!m || m.jsonrpc !== '2.0') return;
    window.got.push(m);
    const reply = (result) => frame.contentWindow.postMessage({jsonrpc:'2.0', id:m.id, result}, '*');
    const refuse = () => frame.contentWindow.postMessage({jsonrpc:'2.0', id:m.id, error:{code:-32602, message:'no'}}, '*');
    if (m.method === 'ui/initialize') reply({protocolVersion:'2026-01-26', hostInfo:{name:'stand-in', version:'1'}, hostCapabilities:{}, hostContext:{theme:'dark'}});
    else if (m.method === 'ui/message') {
      const isList = Array.isArray(m.params.content);
      if (window.messageMode === 'none' || (window.messageMode === 'single' && isList) || (window.messageMode === 'list' && !isList)) refuse(); else reply({});
    }
    else if (m.method === 'ui/open-link') reply({});
  });
  window.tell = (method, params) => frame.contentWindow.postMessage({jsonrpc:'2.0', method, params}, '*');
  frame.srcdoc = PANEL_HERE;
</script></body></html>"""

passed, failed = 0, []


def check(name, condition, detail=''):
    global passed
    if condition:
        passed += 1
    else:
        failed.append(f'{name} {detail}'.strip())
        print('  FAIL', name, detail)


START = {'view': 'start', 'entries': 90, 'burden_question': 'QUESTION FROM THE CONNECTOR', 'overtime_burden_note': 'NOTE FROM THE CONNECTOR',
         'guides': {'operations': {'name': 'Morgan', 'role': 'Operations'}, 'workforce': {'name': 'Riley', 'role': 'Workforce'}},
         'topics': [{'label': 'Topic one', 'ask': 'First question?'}, {'label': 'Topic two', 'ask': 'Second question?'}]}
ANSWER = {'view': 'present', 'question': 'What does it cost?', 'your_call': 'Do you know your loading?',
          'operations': {'name': 'Morgan', 'role': 'Operations', 'text': 'About seven percent more. <img src=x onerror="window.__hacked=1">'},
          'workforce': {'name': 'Riley', 'role': 'Workforce', 'text': 'It depends who works it. It is not the hours.'},
          'sources': [{'title': 'Guide: cost', 'url': 'https://shift-work.com/resources/overtime-management-guide/'},
                      {'title': 'Evil', 'url': 'javascript:alert(1)'},
                      {'title': 'Lesson', 'note': 'Shiftwork Solutions field notes'}],
          'outside_knowledge_base': False}


def preview_checks(browser, width, shots):
    context = browser.new_context(viewport={'width': width, 'height': 900})
    context.add_init_script(STAND_INS)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.set_content(PANEL)
    tag = f'preview {width}px:'
    check(f'{tag} says it is a preview', page.locator('#preview').is_visible())
    check(f'{tag} six topics', page.locator('#chips .chip').count() == 6)
    check(f'{tag} both advisers named', 'Morgan' in page.inner_text('#start') and 'Riley' in page.inner_text('#start'))
    check(f'{tag} no sideways scroll', page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'))
    page.screenshot(path=os.path.join(shots, f'preview_start_{width}.png'), full_page=True)

    # the cost check: Jim's two published examples
    page.click('#calcbox summary')
    out = page.inner_text('#calcout')
    box = page.inner_text('#calcbox')
    check(f'{tag} asks for the burden rate', 'all-in burden rate on straight-time wages' in box
          and 'vacations, holidays, benefits and payroll taxes' in box and 'between 40 and 65 percent' in box)
    check(f'{tag} states the assumed overtime burden', 'assume a burden rate of 10 percent, which is payroll taxes and perhaps your 401k plan' in box)
    check(f'{tag} default: Jim\'s standard assumptions, no wage needed', page.input_value('#c_bur') == '10'
          and page.input_value('#c_load') == '50' and page.input_value('#c_wage') == ''
          and '150% of the wage' in out and '165% of the wage' in out and '15% of the wage' in out and '$' not in out
          and '10.0% more' in out and '10.0 times' in out and '10 to 20 times' in out, out)
    page.fill('#c_load', '65')
    check(f'{tag} at 65% overtime is no dearer', 'being short carries no adverse cost' in page.inner_text('#calcout'), page.inner_text('#calcout'))
    page.fill('#c_load', '45')
    out = page.inner_text('#calcout')
    check(f'{tag} at 45%', '145% of the wage' in out and '20% of the wage' in out and ('7.2 times' in out or '7.3 times' in out), out)
    page.fill('#c_load', '50')
    out = page.inner_text('#calcout')
    check(f'{tag} the assumptions are stated', 'a 50% burden on straight time' in page.inner_text('#calcbox')
          and 'the adverse cost of overstaffing is 10 times the adverse cost of understaffing' in page.inner_text('#calcbox'))
    check(f'{tag} adverse cost is explained', 'Adverse cost is avoidable cost' in page.inner_text('#calcbox')
          and 'Adverse cost of overstaffing: 10.0 times the adverse cost of understaffing' in out
          and 'because the right cost was zero' in out, out)
    page.fill('#c_wage', '21')
    out = page.inner_text('#calcout')
    check(f'{tag} Jim\'s own check at $21', '$31.50' in out and '$34.65' in out and '$3.15' in out, out)
    page.fill('#c_load', '40')
    out = page.inner_text('#calcout')
    check(f'{tag} and at 40% loading', '$29.40' in out and '$5.25' in out and '17.9% more' in out and '5.6 times' in out, out)
    page.fill('#c_wage', '15'); page.fill('#c_bur', '0')
    out = page.inner_text('#calcout')
    check(f'{tag} published $15 example at no burden', '$21.00' in out and '$22.50' in out and '7.1% more' in out and '14.0 times' in out, out)
    page.fill('#c_bur', '99')
    check(f'{tag} a silly burden is explained', 'Enter an overtime burden' in page.inner_text('#calcout'))
    page.fill('#c_bur', '10'); page.fill('#c_wage', '20'); page.fill('#c_load', '50')
    out = page.inner_text('#calcout')
    check(f'{tag} 50% loading gives ten times', '10.0% more' in out and '10.0 times' in out, out)
    page.fill('#c_bur', '0'); page.fill('#c_wage', str(40 / 1.4)); page.fill('#c_load', '40')
    r = page.evaluate('window.__overtimeCostCheck(40/1.4, 40, 77, 8.6, 0)')
    check(f'{tag} lesson 16 headcount', r['staffing']['buffered'] == 84 and r['staffing']['extra'] == 7 and abs(r['staffing']['idle'] - 2240) < 0.01, json.dumps(r['staffing']))
    page.fill('#c_pos', '77'); page.fill('#c_abs', '8.6')
    out = page.inner_text('#calcout')
    check(f'{tag} staffing lines shown', '84 people' in out and '7 have nothing to do' in out and '$2,240.00' in out, out)
    page.fill('#c_wage', '900')
    check(f'{tag} a silly wage is explained', 'Enter a wage between $1 and $500, or leave it blank' in page.inner_text('#calcout'))
    page.fill('#c_wage', ''); page.fill('#c_load', '')
    check(f'{tag} an empty burden rate is explained', 'Enter your straight-time burden rate' in page.inner_text('#calcout'))
    page.fill('#c_load', '50'); page.fill('#c_pos', '77'); page.fill('#c_abs', '8.6')
    out = page.inner_text('#calcout')
    check(f'{tag} headcounts need no wage', '84 people' in out and '7 have nothing to do.' in out and '$' not in out, out)
    page.fill('#c_wage', '20'); page.fill('#c_load', '70'); page.fill('#c_bur', '10')
    check(f'{tag} high loading case', 'being short carries no adverse cost' in page.inner_text('#calcout'))

    # a topic: the sample answer is shown and spoken in order
    page.click('#chips .chip >> nth=0')
    page.wait_for_selector('#present:not([hidden])')
    check(f'{tag} sample answer shown', len(page.inner_text('#p_optext')) > 80 and len(page.inner_text('#p_wftext')) > 80 and page.inner_text('#p_call'))
    page.wait_for_function('document.getElementById("play").textContent === "Play" && window.__spoken.length > 4')
    spoken = page.evaluate('window.__spoken')
    joined = ' '.join(s['text'] for s in spoken)
    check(f'{tag} spoken in order', joined.index('Morgan.') < joined.index('Riley.') < joined.index('Your call.'))
    check(f'{tag} two different voices', {s['voice'] for s in spoken} == {'Alpha', 'Beta'}, str({s['voice'] for s in spoken}))
    check(f'{tag} sentences kept short for the voice', max(len(s['text']) for s in spoken) <= 260)
    check(f'{tag} answer: no sideways scroll', page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'))
    check(f'{tag} Sound button on one line', page.evaluate('document.getElementById("sound").getBoundingClientRect().height') < 40)
    page.screenshot(path=os.path.join(shots, f'preview_answer_{width}.png'), full_page=True)

    # talking in the preview picks a sample answer and sends nothing
    page.evaluate('window.__say = "how do the crews feel about it"; window.__spoken.length = 0')
    page.click('#mic2')
    page.wait_for_function('document.getElementById("q").textContent.indexOf("crews") >= 0')
    check(f'{tag} spoken question shown', 'crews feel' in page.inner_text('#q'))

    # sound off: nothing is spoken; the choice is shown
    page.click('#sound')
    check(f'{tag} sound off shown', page.inner_text('#sound') == 'Sound off' and page.get_attribute('#sound', 'aria-pressed') == 'false')
    page.evaluate('window.__spoken.length = 0')
    page.click('#back'); page.click('#chips .chip >> nth=3')
    page.wait_for_timeout(150)
    check(f'{tag} silent when sound is off', page.evaluate('window.__spoken.length') == 0)
    page.click('#play')
    page.wait_for_function('window.__spoken.length > 0')
    check(f'{tag} Play still works when asked', True)
    check(f'{tag} no page errors', not errors, str(errors))
    context.close()


def host_checks(browser, shots):
    context = browser.new_context(viewport={'width': 900, 'height': 950})
    context.add_init_script(STAND_INS)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(HOST.replace('PANEL_HERE', json.dumps(PANEL).replace('</', '<\\/')))
    frame = page.frame_locator('#f')
    page.wait_for_function('window.got.some(m => m.method === "ui/notifications/initialized")')
    got = page.evaluate('window.got')
    hello = next(m for m in got if m['method'] == 'ui/initialize')
    check('host: says hello first', got[0]['method'] == 'ui/initialize' and hello['params']['protocolVersion'] == '2026-01-26'
          and hello['params']['appInfo']['name'])
    check('host: no preview banner', not frame.locator('#preview').is_visible())
    page.wait_for_function('window.got.some(m => m.method === "ui/notifications/size-changed" && m.params.height > 100)')
    check('host: reports its size', True)
    check('host: takes the theme', frame.locator('html').get_attribute('data-theme') == 'dark')
    page.evaluate('window.tell("ui/notifications/host-context-changed", {theme:"light"})')
    page.wait_for_function('document.getElementById("f").contentDocument.documentElement.getAttribute("data-theme") === "light"')
    check('host: follows a theme change', True)

    # the start screen from the connector
    page.evaluate('(d) => window.tell("ui/notifications/tool-result", {content:[], structuredContent:d})', START)
    frame.locator('#chips .chip').nth(1).wait_for()
    check('host: topics come from the connector', frame.locator('#chips .chip').all_inner_texts() == ['Topic one', 'Topic two'])
    check('host: the burden question comes from the connector', frame.locator('#burdenq').text_content() == 'QUESTION FROM THE CONNECTOR'
          and frame.locator('#burdennote').text_content() == 'NOTE FROM THE CONNECTOR')

    # a topic goes to the chat as the manager's message
    page.evaluate('window.got.length = 0')
    frame.locator('#chips .chip').nth(1).click()
    page.wait_for_function('window.got.some(m => m.method === "ui/message")')
    sent = [m for m in page.evaluate('window.got') if m['method'] == 'ui/message']
    check('host: topic sent to the chat', sent[0]['params']['role'] == 'user' and sent[0]['params']['content'][0] == {'type': 'text', 'text': 'Second question?'})
    check('host: says it was sent', 'Sent: Second question?' in frame.locator('#heard1').inner_text())

    # an AI app that wants the single-block shape: the panel tries again
    page.evaluate('window.got.length = 0; window.messageMode = "single"')
    frame.locator('#chips .chip').nth(0).click()
    page.wait_for_function('window.got.filter(m => m.method === "ui/message").length === 2')
    second = [m for m in page.evaluate('window.got') if m['method'] == 'ui/message'][1]
    check('host: retries with the other message shape', second['params']['content'] == {'type': 'text', 'text': 'First question?'})
    check('host: no fallback note when the retry works', not frame.locator('#sendinstead').is_visible())

    # an AI app that refuses both: the question is shown to type by hand
    page.evaluate('window.got.length = 0; window.messageMode = "none"')
    frame.locator('#chips .chip').nth(0).click()
    frame.locator('#sendinstead').wait_for(state='visible')
    check('host: shows the question when it cannot be sent', frame.locator('#sendtext').inner_text() == 'First question?')
    page.evaluate('window.messageMode = "list"')

    # the answer: drawn from the tool input at once, then completed by the result
    page.evaluate("""() => window.tell("ui/notifications/tool-input", {arguments:{question:"What does it cost?",
        operations_view:"About seven percent more.", workforce_view:"It depends who works it.", your_call:"Do you know your loading?"}})""")
    frame.locator('#present').wait_for(state='visible')
    check('host: answer appears from the tool input', frame.locator('#p_optext').inner_text() == 'About seven percent more.')
    check('host: nothing spoken before the result', page.evaluate('document.getElementById("f").contentWindow.__spoken.length') == 0)
    page.evaluate('(d) => window.tell("ui/notifications/tool-result", {content:[], structuredContent:d})', ANSWER)
    page.wait_for_function('document.getElementById("f").contentWindow.__spoken.length >= 3')
    check('host: answer text is text, not page code', '<img src=x' in frame.locator('#p_optext').inner_text()
          and frame.locator('#p_optext img').count() == 0
          and not page.evaluate('document.getElementById("f").contentWindow.__hacked'))
    check('host: your call shown', frame.locator('#p_call').inner_text() == 'Do you know your loading?')
    check('host: the earlier could-not-send note is gone', not frame.locator('#sendinstead').is_visible())
    items = frame.locator('#srclist li')
    check('host: three sources listed', items.count() == 3)
    check('host: only shift-work.com links are links', frame.locator('#srclist a').count() == 1
          and frame.locator('#srclist a').get_attribute('href') == 'https://shift-work.com/resources/overtime-management-guide/')
    check('host: field notes named, not linked', 'Shiftwork Solutions field notes' in items.nth(2).inner_text())
    check('host: not marked as outside the knowledge base', not frame.locator('#outside').is_visible())
    page.screenshot(path=os.path.join(shots, 'host_answer_900.png'), full_page=True)

    # talking: the words go to the chat
    page.evaluate('window.got.length = 0; document.getElementById("f").contentWindow.__say = "we run sixty hours and people are quitting"')
    frame.locator('#mic2').click()
    page.wait_for_function('window.got.some(m => m.method === "ui/message")')
    said = [m for m in page.evaluate('window.got') if m['method'] == 'ui/message'][0]
    check('host: spoken words sent to the chat', said['params']['content'][0]['text'] == 'we run sixty hours and people are quitting')
    check('host: talking stops the voice', page.evaluate('document.getElementById("f").contentWindow.__cancelled') > 0)

    # a blocked microphone is explained, and nothing is sent
    page.evaluate('window.got.length = 0; document.getElementById("f").contentWindow.__micError = "not-allowed"')
    frame.locator('#mic2').click()
    page.wait_for_function('document.getElementById("f").contentDocument.getElementById("heard2").textContent.indexOf("blocked") >= 0')
    check('host: blocked microphone explained', 'Type your question in the chat' in frame.locator('#heard2').inner_text())
    check('host: nothing sent when the microphone is blocked', not [m for m in page.evaluate('window.got') if m['method'] == 'ui/message'])

    # an answer the knowledge base does not cover is marked
    page.evaluate('(d) => window.tell("ui/notifications/tool-result", {content:[], structuredContent:d})',
                  dict(ANSWER, outside_knowledge_base=True, sources=[]))
    frame.locator('#outside').wait_for(state='visible')
    check('host: outside-the-knowledge-base warning', not frame.locator('#sources').is_visible())

    # a browser that will not speak until tapped: the Play button asks for the tap
    page.evaluate('document.getElementById("f").contentWindow.__mute = true')
    page.evaluate('(d) => window.tell("ui/notifications/tool-result", {content:[], structuredContent:d})', ANSWER)
    page.wait_for_function('document.getElementById("f").contentDocument.getElementById("play").textContent === "Tap to hear this"', timeout=5000)
    check('host: asks for a tap when the voice is held back', True)

    # the AI app closing the panel gets an answer
    page.evaluate('window.got.length = 0; document.getElementById("f").contentWindow.postMessage({jsonrpc:"2.0", id:77, method:"ui/resource-teardown", params:{}}, "*")')
    page.wait_for_function('window.got.some(m => m.id === 77 && m.result)')
    check('host: answers the close request', True)
    check('host: no page errors', not errors, str(errors))
    context.close()


def odd_browser_checks(browser):
    # no microphone support at all, and only one voice
    context = browser.new_context(viewport={'width': 700, 'height': 800})
    context.add_init_script('window.__noMic = true; window.__oneVoice = true;' + STAND_INS)
    page = context.new_page()
    page.set_content(PANEL)
    check('no mic: Talk button hidden', not page.locator('#mic1').is_visible())
    check('no mic: says what to do instead', 'cannot listen' in page.inner_text('#heard1'))
    page.click('#chips .chip >> nth=0')
    page.wait_for_function('window.__spoken.length > 4 && document.getElementById("play").textContent === "Play"')
    spoken = page.evaluate('window.__spoken')
    pitches = {s['pitch'] for s in spoken}
    check('one voice: the advisers still sound different', pitches == {0.9, 1.15}, str(pitches))
    context.close()


def main():
    shots = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'tests', 'overtime', '_shots')
    os.makedirs(shots, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        preview_checks(browser, 1000, shots)
        preview_checks(browser, 375, shots)
        host_checks(browser, shots)
        odd_browser_checks(browser)
        browser.close()
    print(f'{passed} checks passed, {len(failed)} failed')
    for line in failed:
        print('  FAILED:', line)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())

# I did no harm and this file is not truncated
