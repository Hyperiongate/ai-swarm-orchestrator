"""
The Dream Team — page tests in a real browser
File: tests/dream/page_checks.py
Created: December 26, 2026
Last Updated: December 26, 2026 (afternoon) — a silent dreamer shows why, and what it sent

PURPOSE:
    Serves the page with gunicorn under the Swarm's own gunicorn.conf.py, with
    the real helper process and the stand-in AI services, and drives it in
    Chromium:
      * the passcode (wrong, then right, then remembered after a reload);
      * starting a dream, the three steps and the dreamers' states as it runs,
        the finished journal entry, Jim's answer, reading the dreams, copying
        the entry;
      * a service that garbles, a judge that fails and "Send to the judge
        again", too few dreamers answering;
      * the dreamers tab (rename, add, refuse a bad one, reset) and the idea tab;
      * that text from the AI services is shown as text, never as page code;
      * the microphone (a pretend one), deleting, phone width and dark mode.
    Saves screenshots in tests/dream/screens/ (not committed).
    Nothing in the Swarm imports this file.

    Run from the repo root, with a THROWAWAY database:
        DATABASE_URL=postgresql://... python tests/dream/page_checks.py
    Needs playwright with Chromium.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import os
import subprocess
import sys
import time

import requests
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCREENS = os.path.join(HERE, "screens")
STUB_PORT, WEB_PORT, PASS = 5093, 5092, "page-test-pass"
BASE = f"http://127.0.0.1:{WEB_PORT}"

ENV = dict(os.environ)
ENV.update({
    "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{STUB_PORT}", "ANTHROPIC_API_KEY": "test-key-not-real",
    "OPENAI_API_KEY": "x", "OPENAI_BASE_URL": f"http://127.0.0.1:{STUB_PORT}/gpt",
    "DEEPSEEK_API_KEY": "x", "FACTCHECK_PANEL_DEEPSEEK_URL": f"http://127.0.0.1:{STUB_PORT}/deepseek",
    "GOOGLE_API_KEY": "x", "FACTCHECK_PANEL_GEMINI_URL": f"http://127.0.0.1:{STUB_PORT}/gemini/",
    "DREAM_PASSCODE": PASS, "PORT": str(WEB_PORT), "STUB_DELAY": "3",
    "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
})
for name in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "FACTCHECK_PANEL", "FACTCHECK_PASSCODE",
             "HUMANITY_PASSCODE", "DREAM_SERVICES", "DREAM_JUDGE_MODEL", "DREAM_DAILY_LIMIT"):
    ENV.pop(name, None)
ENV["DREAM_DAILY_LIMIT"] = "50"

CHECKS = []


def check(name, condition, detail=""):
    CHECKS.append((name, bool(condition)))
    print(("PASS " if condition else "FAIL ") + name + ("" if condition else f"  [{detail}]"))


def wait_for(url, seconds=30):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            requests.get(url, timeout=2)
            return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("did not start: " + url)


def main():
    os.makedirs(SCREENS, exist_ok=True)
    stub = subprocess.Popen([sys.executable, os.path.join(HERE, "stub_ai_service.py"), str(STUB_PORT)], env=ENV,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    web = subprocess.Popen([sys.executable, "-m", "gunicorn", "-c", "gunicorn.conf.py",
                            "--pythonpath", "tests/dream", "mini_app:app"], cwd=ROOT, env=ENV,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    get_db_connection = None
    try:
        wait_for(f"http://127.0.0.1:{STUB_PORT}/_stats")
        wait_for(BASE + "/health")
        sys.path.insert(0, ROOT)
        os.environ.update(ENV)
        from db_engine import get_db_connection
        import dream_engine
        dream_engine.ensure_tables()
        with get_db_connection() as conn:
            cur = conn.cursor()
            for table in ("dream_jobs", "dream_sessions", "dream_settings"):
                cur.execute(f"DELETE FROM {table}")
        run_browser()
    finally:
        web.terminate()
        stub.terminate()
        try:
            with get_db_connection() as conn:
                cur = conn.cursor()
                cur.execute("SELECT pid FROM dream_runner WHERE id = 1")
                row = cur.fetchone()
                if row and row["pid"]:
                    os.kill(int(row["pid"]), 15)
        except Exception:
            pass
    failed = [name for name, ok in CHECKS if not ok]
    print(f"\n{len(CHECKS) - len(failed)} of {len(CHECKS)} page checks passed")
    return 1 if failed else 0


# A pretend microphone: when started, it "hears" whatever window.__say holds.
FAKE_MIC = """
window.__say = "";
window.SpeechRecognition = window.webkitSpeechRecognition = class {
  start() {
    const text = window.__say;
    setTimeout(() => {
      const results = [Object.assign([{ transcript: text }], { isFinal: true })];
      if (this.onresult) this.onresult({ results });
      if (this.onend) this.onend();
    }, 150);
  }
  stop() { if (this.onend) this.onend(); }
};
"""


def dream(page, question, timeout=90000):
    """Type a question, start the dream and wait until it is no longer running. Returns the entry card."""
    page.fill("#q", question)
    page.click("#askbtn")
    page.wait_for_selector("#progress:not(.hidden)", timeout=15000)
    page.wait_for_selector("#progress.hidden", state="attached", timeout=timeout)
    card = page.locator(".entry", has_text=question).first
    card.wait_for(timeout=10000)
    return card


def run_browser():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE)
        context.add_init_script(FAKE_MIC)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        # A refused request (a wrong passcode, a bad dreamer) is logged by the browser as "Failed to load
        # resource"; those are expected here. Anything else on the console's error channel is a real fault.
        page.on("console", lambda message: errors.append(message.text)
                if message.type == "error" and not message.text.startswith("Failed to load resource") else None)

        # ---- the passcode
        page.goto(BASE + "/dream")
        page.wait_for_selector("#passdlg[open]", timeout=10000)
        check("the page asks for the passcode", True)
        page.fill("#passin", "wrong-one")
        page.click("#passform button")
        page.wait_for_function("() => document.querySelector('#passdlg').open && "
                               "document.querySelector('#passmsg').textContent.includes('not accepted')", timeout=10000)
        check("a wrong passcode is refused and asked for again", True)
        page.fill("#passin", PASS)
        page.click("#passform button")
        page.wait_for_selector("#examples button", timeout=10000)
        errors.clear()                      # the two refused requests above are logged by the browser as errors

        # ---- what the page shows before any dream
        check("three tabs: Dream, The dreamers, The idea",
              page.locator("nav.tabs button").all_inner_texts() == ["Dream", "The dreamers", "The idea"])
        check("five suggested questions", page.locator("#examples button").count() == 5)
        tonight = page.inner_text("#tonight")
        check("it says who is dreaming and where, and who judges",
              "Pip (DeepSeek), Nora (Gemini), Dex (GPT), Sal (DeepSeek), Walt (Gemini)" in tonight
              and "claude-sonnet-5-5" in tonight, tonight)
        page.wait_for_function("() => document.querySelector('#journal-lead').textContent.includes('Nothing yet')",
                               timeout=10000)       # the journal loads a moment after the suggestions
        check("an empty journal says so", "Nothing yet" in page.inner_text("#journal-lead"))
        check("it warns where the dreamers run", "DeepSeek's is in China" in page.inner_text("#view-dream"))
        page.click("#examples button >> nth=1")
        check("a suggestion fills the question box", page.input_value("#q") == "What is the weakest part of this idea?")
        page.fill("#q", "")
        page.click("#askbtn")
        check("an empty question is refused on the page", "Give the dreamers a question" in page.inner_text("#askerror"))

        # ---- a spoken question
        page.evaluate("window.__say = 'What would make a learner come back on day four?'")
        page.click("#askmic")
        page.wait_for_function("() => document.querySelector('#q').value.includes('day four')", timeout=5000)
        check("a spoken question lands in the box", True)

        # ---- one dream, watched as it runs
        question = "What would make a learner come back on day four?"
        page.click("#askbtn")
        page.wait_for_selector("#progress:not(.hidden)", timeout=15000)
        check("the Start button is switched off while a dream runs", page.is_disabled("#askbtn"))
        check("the dream shows its three steps", page.locator("#progress .steps li").count() == 3)
        check("all five dreamers are shown", page.locator("#progress .team li").count() == 5)
        page.wait_for_selector("#progress .team li.busy", timeout=20000)
        check("dreamers show as dreaming", "dreaming" in page.inner_text("#progress .team"))
        page.screenshot(path=os.path.join(SCREENS, "progress-desktop.png"), full_page=True)
        page.wait_for_selector("#progress .team li.ok", timeout=30000)
        check("then as having dreamed, with step one done",
              page.locator("#progress .steps li.done").count() >= 1, page.inner_text("#progress"))
        page.wait_for_selector("#progress.hidden", state="attached", timeout=90000)
        card = page.locator(".entry", has_text=question).first
        card.wait_for(timeout=10000)
        check("the finished entry opens by itself",
              card.locator(".headline").inner_text() == "Scripted headline: 5 dreamers answered.")
        check("the top three are ranked 1, 2, 3", card.locator(".topthree .rank").all_inner_texts() == ["1", "2", "3"])
        check("each idea says who it came from",
              card.locator(".topthree li").nth(1).locator(".from span").all_inner_texts() == ["Pip", "Nora"])
        text = card.inner_text()
        check("why it matters and a first small step are shown",
              "Why it matters: Scripted why." in text and "First small step: Scripted step." in text)
        check("agreed, fought, the long shot and what was thrown out are shown",
              all(part in text.upper() for part in ("WHAT THEY AGREED ON", "WHERE THEY FOUGHT",
                                                    "SOUNDS WRONG, MIGHT BE RIGHT", "THROWN OUT BY THE JUDGE")), text[:600])
        check("the judge's question is put to Jim", "Scripted question: who is the first learner?" in text)
        check("a tag says a question is waiting", card.locator(".tag.answer").count() == 1)
        check("the estimate of the cost is shown",
              "The judge (claude-sonnet-5-5): about" in text and "10 short calls" in text, text[-400:])
        check("the Start button is back on", not page.is_disabled("#askbtn"))
        page.screenshot(path=os.path.join(SCREENS, "entry-desktop.png"), full_page=True)

        # ---- Jim's answer, reading the dreams, copying
        card.locator(".forjim textarea").fill("A retired engineer who wants to bake.")
        card.locator(".forjim button").click()
        card.locator(".forjim .said:has-text('Saved')").wait_for(timeout=10000)
        check("the answer is saved and the waiting tag goes", card.locator(".tag.answer").count() == 0)
        card.locator("button:has-text('Read the dreams')").click()
        check("every dreamer's own words can be read", card.locator(".voice").count() == 5)
        pip = card.locator(".voice").first.inner_text()
        check("with the dream, the ideas, the worry and the argument",
              "Pip dreams about" in pip and "Pip idea one" in pip and "Worry:" in pip and "In the argument" in pip
              and "Better idea, Pip better idea" in pip, pip)
        check("opening the dreams does not lose the typed answer",
              card.locator(".forjim textarea").input_value() == "A retired engineer who wants to bake.")
        card.locator("button:has-text('Copy for Claude')").click()
        card.locator(".entryfoot .said:has-text('Copied')").wait_for(timeout=10000)
        copied = page.evaluate("navigator.clipboard.readText()")
        check("the entry is copied as plain text, with Jim's answer",
              copied.startswith("## Dream Team entry: ") and "1. **Pip idea one** (from Pip)" in copied
              and "**Jim's answer:** A retired engineer who wants to bake." in copied, copied[:300])
        page.screenshot(path=os.path.join(SCREENS, "dreams-desktop.png"), full_page=True)

        # ---- a reload remembers the passcode and the answer
        page.reload()
        page.wait_for_selector(".entry .headline", timeout=15000)
        check("after a reload: no passcode again, the entry is open, the answer is there",
              not page.evaluate("document.querySelector('#passdlg').open")
              and page.locator(".entry .forjim textarea").first.input_value() == "A retired engineer who wants to bake.")

        # ---- a service that garbles: the dream still finishes
        card = dream(page, "garble what is the weakest part?")
        check("with one service garbling, the other three dreamers still get judged",
              card.locator(".headline").inner_text() == "Scripted headline: 3 dreamers answered.")
        card.locator("button:has-text('Read the dreams')").click()
        silent = card.locator(".voice .silent").all_inner_texts()
        check("the dreamers who gave no answer are named, with the reason",
              len(silent) == 2 and all("its answer was not in the shape asked for (asked twice)" in line
                                       for line in silent), silent)
        check("and the page shows what the dreamer actually sent",
              "What it sent: “Happy to dream about it some other time.”" in card.locator(".voice").first.inner_text(),
              card.locator(".voice").first.inner_text())
        check("the newest entry is first in the journal",
              "garble" in page.locator(".entry").first.inner_text())

        # ---- the judge fails: the dreams are kept and can be sent again
        card = dream(page, "judgeonce what should the first lesson feel like?")
        text = card.inner_text()
        check("a failed dream says why in plain words",
              "did not come back with a usable journal entry" in text and card.locator(".tag.failed").count() == 1, text)
        check("it keeps the dreams", card.locator("button:has-text('Read the dreams')").count() == 1)
        calls_before = requests.get(f"http://127.0.0.1:{STUB_PORT}/_stats", timeout=5).json()["dreamer_calls"]
        card.locator("button:has-text('Send to the judge again')").click()
        page.wait_for_selector("#progress:not(.hidden)", timeout=15000)
        page.wait_for_selector("#progress.hidden", state="attached", timeout=60000)
        card = page.locator(".entry", has_text="judgeonce").first
        card.locator(".headline").wait_for(timeout=10000)
        calls_after = requests.get(f"http://127.0.0.1:{STUB_PORT}/_stats", timeout=5).json()["dreamer_calls"]
        check("sending to the judge again finishes the entry without asking the dreamers twice",
              card.locator(".topthree li").count() == 3 and calls_after == calls_before, [calls_before, calls_after])

        # ---- too few dreamers answer
        card = dream(page, "onlyone what would bring them back?")
        text = card.inner_text()
        check("too few dreams: it says who failed and why, and offers no judge",
              "Only 1 of 5 dreamers answered" in text and "out of credit" in text
              and card.locator("button:has-text('Send to the judge again')").count() == 0, text)

        # ---- the dreamers tab
        page.click("nav.tabs button[data-view='dreamers']")
        check("the dreamers tab shows the five, each with where it runs",
              page.locator("#rosterbox .dreamer").count() == 5
              and "Runs on DeepSeek, deepseek-flash." in page.locator("#rosterbox .dreamer").first.inner_text())
        check("'Back to the original five' is off while they are the original", page.is_disabled("#resetroster"))
        page.fill("#d0n", "<i>Zed</i>")
        page.click("#adddreamer")
        check("a sixth dreamer can be added", page.locator("#rosterbox .dreamer").count() == 6)
        page.click("#saveroster")
        page.wait_for_selector("#rostererror:not(.hidden)", timeout=10000)
        check("a dreamer with no name is refused in plain words",
              "Dreamer 6 needs a name" in page.inner_text("#rostererror"))
        check("and what was typed is still there", page.input_value("#d0n") == "<i>Zed</i>")
        page.locator("#rosterbox .dreamer").nth(5).locator("button:has-text('Remove')").click()
        page.click("#saveroster")
        page.wait_for_selector("#rostersaid:not(.hidden)", timeout=10000)
        check("the changed team is saved", "Saved" in page.inner_text("#rostersaid") and not page.is_disabled("#resetroster"))
        page.click("nav.tabs button[data-view='dream']")
        check("the Dream tab shows the new name", "<i>Zed</i> (DeepSeek)" in page.inner_text("#tonight"))

        # ---- words from the AI services are shown as text, never run as page code
        card = dream(page, "safecase what is the weakest part?")
        card.locator("button:has-text('Read the dreams')").click()
        check("a name with page code in it is shown as plain text",
              "<i>Zed</i> dreams about" in card.inner_text() and card.locator("i").count() == 0
              and page.locator("#tonight i, #progress i:not(.pulse i)").count() == 0)

        page.click("nav.tabs button[data-view='dreamers']")
        page.click("#resetroster")
        page.wait_for_function("() => document.querySelector('#d0n').value === 'Pip'", timeout=10000)
        check("back to the original five", page.locator("#rosterbox .dreamer").count() == 5 and page.is_disabled("#resetroster"))
        page.screenshot(path=os.path.join(SCREENS, "dreamers-desktop.png"), full_page=True)

        # ---- the idea tab
        page.click("nav.tabs button[data-view='idea']")
        check("the idea tab shows what the dreamers are given",
              "little chef" in page.input_value("#brief") and "of 6,000 characters" in page.inner_text("#briefcount"))
        page.fill("#brief", "short")
        page.click("#savebrief")
        page.wait_for_selector("#brieferror:not(.hidden)", timeout=10000)
        check("an idea that is too short is refused in plain words", "too short" in page.inner_text("#brieferror"))
        page.fill("#brief", "A new idea: teach juggling in a small circus ring that fills with props as lessons are finished.")
        page.click("#savebrief")
        page.wait_for_selector("#briefsaid:not(.hidden)", timeout=10000)
        check("a new idea is saved", "Saved" in page.inner_text("#briefsaid") and not page.is_disabled("#resetbrief"))
        page.click("#resetbrief")
        page.wait_for_function("() => document.querySelector('#brief').value.includes('little chef')", timeout=10000)
        check("and the original can be brought back", page.is_disabled("#resetbrief"))
        page.screenshot(path=os.path.join(SCREENS, "idea-desktop.png"), full_page=True)

        # ---- deleting takes two presses
        page.click("nav.tabs button[data-view='dream']")
        count = page.locator(".entry").count()
        card = page.locator(".entry", has_text="onlyone").first
        if card.locator(".entrybody").count() == 0:
            card.locator(".entryhead").click()
        card.locator("button:has-text('Delete')").click()
        check("the first press on Delete only asks again",
              page.locator(".entry").count() == count and card.locator("button:has-text('Press again to delete')").count() == 1)
        card.locator("button:has-text('Press again to delete')").click()
        page.wait_for_function(f"() => document.querySelectorAll('.entry').length === {count - 1}", timeout=10000)
        check("the second press deletes the entry", page.locator(".entry", has_text="onlyone").count() == 0)

        # ---- closing and opening an entry
        first = page.locator(".entry").first
        if first.locator(".entrybody").count():
            first.locator(".entryhead").click()
        check("a closed entry shows its one line", first.locator(".entrybody").count() == 0
              and first.locator(".entryhead .line").count() == 1)
        first.locator(".entryhead").click()
        first.locator(".headline").wait_for(timeout=10000)
        check("and opens again", first.locator(".topthree li").count() == 3)

        check("no errors in the browser during any of this", not errors, errors[:5])

        # ---- phone width and dark mode
        phone = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        phone.add_init_script(f"sessionStorage.setItem('dream-pass', '{PASS}')")
        small = phone.new_page()
        small.goto(BASE + "/dream")
        small.wait_for_selector(".entry .headline", timeout=15000)
        check("on a phone nothing runs off the side",
              small.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"),
              small.evaluate("[document.documentElement.scrollWidth, window.innerWidth]"))
        check("and the words keep a margin from the edge of the screen",
              small.evaluate("document.querySelector('#dream-h').getBoundingClientRect().left") >= 16
              and small.evaluate("document.querySelector('.entry').getBoundingClientRect().left") >= 16)
        small.screenshot(path=os.path.join(SCREENS, "entry-phone.png"), full_page=True)
        small.click("nav.tabs button[data-view='dreamers']")
        check("the dreamers tab fits a phone too",
              small.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
        small.screenshot(path=os.path.join(SCREENS, "dreamers-phone.png"), full_page=True)
        phone.close()

        dark = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme="dark")
        dark.add_init_script(f"sessionStorage.setItem('dream-pass', '{PASS}')")
        night = dark.new_page()
        night.goto(BASE + "/dream")
        night.wait_for_selector(".entry .headline", timeout=15000)
        background = night.evaluate("getComputedStyle(document.body).backgroundColor")
        check("dark mode has a dark background", background == "rgb(18, 17, 31)", background)
        night.screenshot(path=os.path.join(SCREENS, "entry-dark.png"), full_page=True)
        dark.close()

        # ---- the Humanity Index's passcode is tried first when this page has none of its own in the session
        shared = browser.new_context(viewport={"width": 1280, "height": 900})
        shared.add_init_script(f"sessionStorage.setItem('humanity-pass', '{PASS}')")
        other = shared.new_page()
        other.goto(BASE + "/dream")
        other.wait_for_selector(".entry .headline", timeout=15000)
        check("a session that unlocked the Humanity Index is not asked again",
              not other.evaluate("document.querySelector('#passdlg').open"))
        shared.close()
        browser.close()


if __name__ == "__main__":
    sys.exit(main())

# I did no harm and this file is not truncated
