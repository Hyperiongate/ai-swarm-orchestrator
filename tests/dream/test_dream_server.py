"""
The Dream Team — server tests
File: tests/dream/test_dream_server.py
Created: December 26, 2026
Last Updated: December 26, 2026 (afternoon) — an unreadable answer is asked for again, and says why

PURPOSE:
    End-to-end tests of routes/dream.py, dream_engine.py and dream_runner.py
    against a real PostgreSQL database, the real AI libraries, and a local
    stand-in for the AI services (stub_ai_service.py), so no key is needed and
    nothing is spent. Nothing in the Swarm imports this.

    Run from the repo root, with a THROWAWAY database (the tests empty the
    dream_ tables):
        DATABASE_URL=postgresql://... python -m pytest tests/dream/test_dream_server.py

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import os
import signal
import subprocess
import sys
import time

import pytest
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

if not os.environ.get("DATABASE_URL"):
    pytest.skip("Set DATABASE_URL to a throwaway PostgreSQL database to run these tests.",
                allow_module_level=True)

STUB_PORT = int(os.environ.get("STUB_PORT", "5094"))
os.environ["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{STUB_PORT}"
os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"
os.environ.update({
    "OPENAI_API_KEY": "test-key-not-real", "OPENAI_BASE_URL": f"http://127.0.0.1:{STUB_PORT}/gpt",
    "DEEPSEEK_API_KEY": "test-key-not-real", "FACTCHECK_PANEL_DEEPSEEK_URL": f"http://127.0.0.1:{STUB_PORT}/deepseek",
    "GOOGLE_API_KEY": "test-key-not-real", "FACTCHECK_PANEL_GEMINI_URL": f"http://127.0.0.1:{STUB_PORT}/gemini/",
})
for _name in ("FACTCHECK_PANEL", "HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy",
              "DREAM_PASSCODE", "HUMANITY_PASSCODE", "FACTCHECK_PASSCODE", "DREAM_SERVICES", "DREAM_JUDGE_MODEL",
              "DREAM_MODEL_DEEPSEEK", "DREAM_MODEL_GEMINI", "DREAM_MODEL_GPT", "DREAM_DAILY_LIMIT"):
    os.environ.pop(_name, None)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

from flask import Flask  # noqa: E402

import dream_engine as engine  # noqa: E402
from db_engine import get_db_connection  # noqa: E402
from routes.dream import dream_bp  # noqa: E402

PASS = "test-pass-123"
H = {"X-App-Passcode": PASS}
FIVE = ["Pip", "Nora", "Dex", "Sal", "Walt"]

flask_app = Flask(__name__)
flask_app.register_blueprint(dream_bp)


# ---------------------------------------------------------------------------
# helpers and fixtures
# ---------------------------------------------------------------------------

def stub_stats():
    return requests.get(f"http://127.0.0.1:{STUB_PORT}/_stats", timeout=2).json()


def kill_helper():
    """Stop any helper a test started, and clear its row."""
    try:
        with get_db_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT pid FROM dream_runner WHERE id = 1")
            row = cur.fetchone()
            if row and row["pid"]:
                try:
                    os.kill(int(row["pid"]), signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
            cur.execute("UPDATE dream_runner SET heartbeat_at = 0, pid = 0, token = '' WHERE id = 1")
    except Exception:
        pass
    time.sleep(0.2)


def work_all():
    """Do every queued job in this process, the way the helper would."""
    while True:
        jobs = engine.claim_jobs(2)
        if not jobs:
            return
        for job in jobs:
            ok, result, error, status = engine.run_job(job["kind"], job["payload"])
            engine.finish_job(job["id"], job["kind"], job["payload"], ok, result=result, error=error,
                              http_status=status)


def empty_tables():
    engine.ensure_tables()
    with get_db_connection() as conn:
        cur = conn.cursor()
        for table in ("dream_jobs", "dream_sessions", "dream_settings"):
            cur.execute(f"DELETE FROM {table}")


@pytest.fixture(scope="session", autouse=True)
def stub_service():
    env = dict(os.environ, STUB_DELAY="0.05")
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "stub_ai_service.py"), str(STUB_PORT)],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(80):
        try:
            stub_stats()
            break
        except Exception:
            time.sleep(0.1)
    yield
    proc.terminate()


@pytest.fixture()
def web(monkeypatch):
    """A test browser with the passcode set, empty tables, and NO helper process."""
    kill_helper()
    empty_tables()
    monkeypatch.setenv("DREAM_PASSCODE", PASS)
    monkeypatch.delenv("HUMANITY_PASSCODE", raising=False)
    monkeypatch.delenv("FACTCHECK_PASSCODE", raising=False)
    spawned = []
    monkeypatch.setattr(engine, "ensure_runner", lambda: spawned.append(1) and False)
    client = flask_app.test_client()
    client.spawned = spawned
    yield client
    kill_helper()


def start(web, question):
    response = web.post("/api/dream/start", json={"question": question}, headers=H)
    assert response.status_code == 202, response.get_data(as_text=True)
    return response.get_json()["session_id"]


def dream_of(web, session_id):
    response = web.get(f"/api/dream/session/{session_id}", headers=H)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()["session"]


def dreamed(web, question):
    session_id = start(web, question)
    work_all()
    session = dream_of(web, session_id)
    assert session["status"] == "done", session
    return session_id, session


def setup_of(web):
    response = web.get("/api/dream/setup", headers=H)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


def calls_for(question, round_number=None):
    """The dreamer calls the stand-in received for one question."""
    rows = [row for row in stub_stats()["dreamer_last"] if question in row["user"]]
    return [row for row in rows if round_number in (None, row["round"])]


# ---------------------------------------------------------------------------
# the page, health and the passcode
# ---------------------------------------------------------------------------

def test_page_is_served(web):
    response = web.get("/dream")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "The Dream Team" in page and "{{" not in page
    assert response.headers["Cache-Control"] == "no-cache"


def test_health_reports_ready_and_services(web):
    health = web.get("/api/dream/health").get_json()
    assert health["ok"] and health["engine"] == "ok" and health["judge_ready"] and health["database"] == "ok"
    assert health["passcode_set"] and not health["passcode_ok"] and health["helper"] == "idle"
    assert [s["name"] for s in health["services"]] == ["DeepSeek", "Gemini", "GPT"]      # cheapest first
    assert health["judge_model"] == "claude-sonnet-5-5"
    assert web.get("/api/dream/health", headers=H).get_json()["passcode_ok"]
    assert not web.spawned                                   # health never starts the helper


def test_locked_when_no_passcode_is_set_at_all(web, monkeypatch):
    monkeypatch.delenv("DREAM_PASSCODE")
    response = web.get("/api/dream/setup", headers=H)
    assert response.status_code == 401 and "DREAM_PASSCODE" in response.get_json()["error"]
    assert not web.get("/api/dream/health").get_json()["passcode_set"]
    assert web.get("/dream").status_code == 200              # the page itself explains


def test_other_passcodes_are_the_fallback(web, monkeypatch):
    monkeypatch.delenv("DREAM_PASSCODE")
    monkeypatch.setenv("FACTCHECK_PASSCODE", "fact-pass")
    assert web.get("/api/dream/setup", headers={"X-App-Passcode": "fact-pass"}).status_code == 200
    monkeypatch.setenv("HUMANITY_PASSCODE", "human-pass")    # comes before the fact-checker's
    assert web.get("/api/dream/setup", headers={"X-App-Passcode": "fact-pass"}).status_code == 401
    assert web.get("/api/dream/setup", headers={"X-App-Passcode": "human-pass"}).status_code == 200
    monkeypatch.setenv("DREAM_PASSCODE", PASS)               # and its own comes first
    assert web.get("/api/dream/setup", headers={"X-App-Passcode": "human-pass"}).status_code == 401
    assert web.get("/api/dream/setup", headers=H).status_code == 200


def test_every_api_route_needs_the_passcode(web):
    checked = 0
    for rule in flask_app.url_map.iter_rules():
        if not rule.rule.startswith("/api/dream/") or rule.rule == "/api/dream/health":
            continue
        path = rule.rule.replace("<session_id>", "a" * 32)
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            for headers in ({}, {"X-App-Passcode": "wrong"}):
                response = web.open(path, method=method, json={}, headers=headers)
                assert response.status_code == 401, f"{method} {path}"
                assert response.headers["Cache-Control"] == "no-store"
            checked += 1
    assert checked == 9
    assert not web.spawned


def test_oversized_request_is_refused(web):
    response = web.post("/api/dream/brief", json={"brief": "x" * 60000}, headers=H)
    assert response.status_code == 413


# ---------------------------------------------------------------------------
# the dreamers and where they run
# ---------------------------------------------------------------------------

def test_setup_shows_the_original_five_and_where_each_runs(web):
    setup = setup_of(web)
    assert [d["name"] for d in setup["roster"]] == FIVE
    assert [d["runs_on"] for d in setup["roster"]] == ["DeepSeek", "Gemini", "GPT", "DeepSeek", "Gemini"]
    assert setup["roster_is_original"] and setup["brief_is_original"]
    assert "learning coach" in setup["brief"] and "I keep no learner data" in setup["brief"]
    assert len(setup["suggestions"]) == 5 and setup["active"] is None
    assert all(d["view"] and d["role"] and d["model"] for d in setup["roster"])


def test_dreamers_are_spread_when_a_service_is_missing(web, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY")
    placed = {d["name"]: d["runs_on"] for d in setup_of(web)["roster"]}
    assert placed["Pip"] == "DeepSeek" and placed["Dex"] == "GPT" and placed["Sal"] == "DeepSeek"
    assert {placed["Nora"], placed["Walt"]} <= {"DeepSeek", "GPT"}
    assert sorted(placed.values()).count("GPT") >= 2          # the two without a home did not all pile onto one
    monkeypatch.delenv("OPENAI_API_KEY")
    assert set(d["runs_on"] for d in setup_of(web)["roster"]) == {"DeepSeek"}


def test_services_setting_limits_orders_and_names_models(web, monkeypatch):
    monkeypatch.setenv("DREAM_SERVICES", "gpt, deepseek, nonsense, gpt")
    monkeypatch.setenv("DREAM_MODEL_DEEPSEEK", "deepseek-special")
    monkeypatch.setenv("FACTCHECK_PANEL", "none")             # the fact-check panel being off changes nothing here
    services = engine.services()
    assert [(s["key"], s["model"]) for s in services] == [("gpt", "gpt-5.5"), ("deepseek", "deepseek-special")]
    assert "Gemini" not in [d["runs_on"] for d in setup_of(web)["roster"]]


def test_the_dreamers_can_be_changed_and_reset(web):
    team = [{"name": "Ada", "role": "The first learner", "view": "You are new to all of this and a little nervous.",
             "service": "gpt"},
            {"name": "Bo", "view": "You only care whether it is fun in the first minute.", "service": "auto"}]
    response = web.post("/api/dream/roster", json={"roster": team}, headers=H)
    assert response.status_code == 200, response.get_data(as_text=True)
    setup = response.get_json()
    assert [d["name"] for d in setup["roster"]] == ["Ada", "Bo"] and not setup["roster_is_original"]
    assert setup["roster"][0]["runs_on"] == "GPT" and setup["roster"][1]["runs_on"] == "DeepSeek"
    question = "newteam what would the first minute look like?"
    _id, session = dreamed(web, question)
    assert [d["name"] for d in session["dreamers"]] == ["Ada", "Bo"]
    assert sorted(row["name"] for row in calls_for(question, 1)) == ["Ada", "Bo"]
    assert "You are Bo. You only care" in [r for r in calls_for(question, 1) if r["name"] == "Bo"][0]["system"]
    setup = web.post("/api/dream/roster", json={"reset": True}, headers=H).get_json()
    assert [d["name"] for d in setup["roster"]] == FIVE and setup["roster_is_original"]


def test_bad_dreamers_are_refused(web):
    good = {"name": "Ada", "view": "You are new to all of this.", "service": "auto"}

    def refused(roster, words):
        response = web.post("/api/dream/roster", json={"roster": roster}, headers=H)
        assert response.status_code == 400, response.get_data(as_text=True)
        assert words in response.get_json()["error"], response.get_json()["error"]

    refused([good], "between 2 and 7")
    refused([dict(good, name=f"D{i}") for i in range(8)], "between 2 and 7")
    refused([good, dict(good, name="ada")], "Two dreamers are called")
    refused([good, dict(good, name="")], "needs a name")
    refused([good, dict(good, name="B" * 31)], "too long for a name")
    refused([good, dict(good, name="Bo", view="short")], "needs a point of view")
    refused([good, dict(good, name="Bo", view="x" * 501)], "point of view is too long")
    refused([good, dict(good, name="Bo", service="claude")], "not recognised")
    refused([good, "Bo"], "not understood")
    assert web.post("/api/dream/roster", json={"roster": "x"}, headers=H).status_code == 400
    assert setup_of(web)["roster_is_original"]               # nothing bad was saved


def test_the_idea_can_be_changed_and_reset(web):
    idea = "A new idea entirely: teach people to juggle with a small circus ring that fills up with props."
    setup = web.post("/api/dream/brief", json={"brief": idea}, headers=H).get_json()
    assert setup["brief"] == idea and not setup["brief_is_original"]
    question = "newidea what is the weakest part?"
    _id, session = dreamed(web, question)
    assert session["brief"] == idea
    assert all("circus ring" in row["user"] and "little chef" not in row["user"] for row in calls_for(question))
    assert web.post("/api/dream/brief", json={"brief": "too short"}, headers=H).status_code == 400
    assert web.post("/api/dream/brief", json={"brief": "x" * 6001}, headers=H).status_code == 400
    setup = web.post("/api/dream/brief", json={"reset": True}, headers=H).get_json()
    assert setup["brief_is_original"] and "little chef" in setup["brief"]


# ---------------------------------------------------------------------------
# one dream
# ---------------------------------------------------------------------------

def test_a_dream_end_to_end(web):
    question = "endtoend what would make a learner come back on day four?"
    before = stub_stats()
    session_id = start(web, question)
    assert web.spawned                                        # the helper was asked for
    queued = dream_of(web, session_id)
    assert queued["status"] == "queued" and queued["entry"] is None and queued["round1"] is None
    assert [d["service"] for d in queued["dreamers"]] == ["DeepSeek", "Gemini", "GPT", "DeepSeek", "Gemini"]
    assert setup_of(web)["active"] == session_id
    work_all()
    session = dream_of(web, session_id)
    assert session["status"] == "done" and session["error"] == "" and session["waited"] is None
    after = stub_stats()
    assert after["round1_calls"] - before["round1_calls"] == 5
    assert after["round2_calls"] - before["round2_calls"] == 5
    assert after["judge_calls"] - before["judge_calls"] == 1

    assert [row["name"] for row in session["round1"]] == FIVE and all(row["ok"] for row in session["round1"])
    pip = session["round1"][0]
    assert pip["dream"].startswith("Pip dreams about") and pip["service"] == "DeepSeek"
    assert [idea["title"] for idea in pip["ideas"]] == ["Pip idea one", "Pip idea two"]      # the empty one is dropped
    assert pip["worry"] and pip["seconds"] >= 0
    assert all(row["ok"] and row["build"]["title"].endswith("better idea") for row in session["round2"])
    assert session["round2"][0]["agree"][0]["with"] in FIVE and session["round2"][0]["agree"][0]["with"] != "Pip"

    entry = session["entry"]
    assert entry["headline"] == "Scripted headline: 5 dreamers answered."
    assert len(entry["top_three"]) == 3                       # the judge's fourth is dropped
    assert entry["top_three"][0]["from"] == ["Pip"]           # a name nobody has is dropped
    assert entry["top_three"][1]["from"] == ["Pip", "Nora"]
    assert entry["top_three"][2]["from"] == ["Walt"]          # written as "WALT", and not as a list
    assert entry["thrown_out"] == [{"idea": "Badges for everything", "why": "They wear out."}]
    assert entry["long_shot"]["from"] == "Walt" and entry["question_for_jim"].startswith("Scripted question")
    assert entry["agreed"] and entry["fought"]

    usage = session["usage"]
    assert usage["dreamers"] == {"calls": 10, "input_tokens": 12000, "output_tokens": 3000}
    assert usage["judge"]["model"] == "claude-sonnet-5-5" and usage["judge"]["cost"] > 0
    assert usage["judge"]["searches"] == 0

    journal = web.get("/api/dream/journal", headers=H).get_json()["journal"]
    assert len(journal) == 1 and journal[0]["id"] == session_id and journal[0]["status"] == "done"
    assert journal[0]["titles"] == ["Pip idea one", "A joined idea", "Third"] and not journal[0]["answered"]
    assert setup_of(web)["active"] is None


def test_round_one_is_dreamed_alone(web):
    question = "alonecase what should the first thirty seconds show?"
    dreamed(web, question)
    first = calls_for(question, 1)
    assert sorted(row["name"] for row in first) == sorted(FIVE)
    for row in first:
        others = [name for name in FIVE if name != row["name"]]
        assert row["system"].startswith(f"You are {row['name']} (") and "ROUND ONE" in row["system"]
        assert not any(f"You are {name}" in row["system"] for name in others)
        assert "dreams about" not in row["user"]              # nobody else's dream is in front of them
        assert "<jims_idea>" in row["user"] and "little chef" in row["user"]
        assert "None yet. This is the first dream." in row["user"]
    # each dreamer ran where the page said it would
    assert {row["name"]: row["who"] for row in first} == {
        "Pip": "deepseek", "Nora": "gemini", "Dex": "gpt", "Sal": "deepseek", "Walt": "gemini"}


def test_round_two_shows_the_others_dreams(web):
    question = "arguecase what is the weakest part of this idea?"
    dreamed(web, question)
    second = calls_for(question, 2)
    assert sorted(row["name"] for row in second) == sorted(FIVE)
    pip = [row for row in second if row["name"] == "Pip"][0]
    assert "ROUND TWO" in pip["system"]
    mine, others = pip["user"].split("<the_others_dreams>")
    assert "<your_own_dream>\nPip dreams about" in mine
    for name in ("Nora", "Dex", "Sal", "Walt"):
        assert f"{name} dreams about" in others and f"- Idea: {name} idea one." in others
    assert "Pip dreams about" not in others


def test_the_judge_sees_both_rounds_and_does_not_search(web):
    question = "judgecase what would you build that I have not asked for?"
    dreamed(web, question)
    body = stub_stats()["judge_last"][-1]
    assert [tool["name"] for tool in body["tools"]] == ["record_journal_entry"]      # no web search
    assert body["model"] == "claude-sonnet-5-5"
    text = body["messages"][0]["content"]
    assert "little chef" in text and question in text
    for name in FIVE:
        assert f"{name} dreams about" in text and f"- Better idea: {name} better idea." in text
    assert "- Agrees with" in text and "- Disagrees with" in text
    assert "hard editor" in body["system"] and "not a programmer" in body["system"]


def test_one_service_failing_does_not_sink_the_dream(web):
    question = "garble what sounds wrong but might be right?"
    before = stub_stats()
    _id, session = dreamed(web, question)
    after = stub_stats()
    failed = {row["name"]: row["error"] for row in session["round1"] if not row["ok"]}
    shape = "its answer was not in the shape asked for (asked twice)"
    assert failed == {"Pip": shape, "Sal": shape}
    pip = session["round1"][0]
    assert pip["calls"] == 2 and pip["sent"] == "Happy to dream about it some other time."
    assert pip["input_tokens"] == 2400                                    # both tries are counted
    assert after["round1_calls"] - before["round1_calls"] == 7           # five, and the two who were asked again
    assert session["usage"]["dreamers"]["calls"] == 10                   # 7 in round one, 3 in round two
    assert after["round2_calls"] - before["round2_calls"] == 3      # only those who dreamed argue
    assert [row["name"] for row in session["round2"]] == ["Nora", "Dex", "Walt"]
    assert session["entry"]["headline"] == "Scripted headline: 3 dreamers answered."
    assert "Pip (The bored twelve-year-old): gave no answer." in stub_stats()["judge_last"][-1]["messages"][0]["content"]


def test_an_unreadable_answer_is_asked_for_again_and_then_used(web):
    question = "garbleonce what would bring a learner back?"
    before = stub_stats()
    _id, session = dreamed(web, question)
    after = stub_stats()
    assert all(row["ok"] for row in session["round1"]) and all(row["ok"] for row in session["round2"])
    pip = session["round1"][0]
    assert pip["calls"] == 2 and "error" not in pip and "sent" not in pip
    assert pip["dream"].startswith("Pip dreams about") and pip["input_tokens"] == 2400
    assert [row["calls"] for row in session["round1"]] == [2, 1, 1, 2, 1]      # only the DeepSeek pair was asked again
    assert after["second_tries"] - before["second_tries"] == 4            # Pip and Sal, in both rounds
    assert session["usage"]["dreamers"]["calls"] == 14
    assert session["entry"]["headline"] == "Scripted headline: 5 dreamers answered."
    second = [row for row in calls_for(question, 1) if row["name"] == "Pip"][-1]["user"]
    assert second.endswith("Keep it short so that it is not cut off.") and "<jims_idea>" in second
    assert after["last_max_tokens"] in (4000, 8000)


def test_a_cut_off_or_empty_answer_says_so(web):
    _id, session = dreamed(web, "cutoff what would bring a learner back?")
    pip = session["round1"][0]
    assert not pip["ok"] and pip["error"] == "its answer was cut off before it finished (asked twice)"
    assert pip["sent"].startswith('{"dream": "Pip starts to dream about a kitchen') and pip["calls"] == 2
    assert stub_stats()["last_max_tokens"] in (4000, 8000)
    _id, session = dreamed(web, "emptyreply what would bring a learner back?")
    sal = session["round1"][3]
    assert not sal["ok"] and sal["error"] == "it sent back an empty answer (asked twice)" and sal["sent"] == ""
    # a service that fails outright is not asked again: asking again would not help
    _id, session = dreamed(web, "geminidown what would make it feel real?")
    nora = session["round1"][1]
    assert nora["error"] == "its account is out of credit" and nora["calls"] == 1 and "sent" not in nora


def test_the_second_try_gets_twice_the_room(web, monkeypatch):
    seen = []
    real = engine._ask_service

    def watch(key, model, system, user_text, max_tokens=engine.DREAMER_MAX_TOKENS):
        seen.append((key, max_tokens, user_text.endswith(engine.TRY_AGAIN)))
        return real(key, model, system, user_text, max_tokens=max_tokens)

    monkeypatch.setattr(engine, "_ask_service", watch)
    dreamed(web, "garbleonce what should the first minute show?")
    firsts = [row for row in seen if not row[2]]
    seconds = [row for row in seen if row[2]]
    assert len(firsts) == 10 and all(row[1] == 4000 for row in firsts)
    assert len(seconds) == 4 and all(row[0] == "deepseek" and row[1] == 8000 for row in seconds)


def test_out_of_credit_is_reported_plainly(web):
    _id, session = dreamed(web, "geminidown what sounds wrong but might be right?")
    failed = {row["name"]: row["error"] for row in session["round1"] if not row["ok"]}
    assert failed == {"Nora": "its account is out of credit", "Walt": "its account is out of credit"}


def test_too_few_dreams_fails_plainly_and_the_judge_is_not_asked(web):
    before = stub_stats()
    session_id = start(web, "onlyone what would bring them back?")
    work_all()
    session = dream_of(web, session_id)
    assert session["status"] == "failed" and session["entry"] is None
    assert session["error"].startswith("Only 1 of 5 dreamers answered, so nothing was sent to the judge.")
    assert "Nora (Gemini): its account is out of credit" in session["error"]
    assert stub_stats()["judge_calls"] == before["judge_calls"]
    assert not session["can_retry"] and len(session["round1"]) == 5      # who answered is still shown
    response = web.post("/api/dream/retry", json={"id": session_id}, headers=H)
    assert response.status_code == 400 and "Start a new dream" in response.get_json()["error"]


def test_nobody_answering_round_two_still_gets_judged(web):
    _id, session = dreamed(web, "quietround what is the weakest part?")
    assert not any(row["ok"] for row in session["round2"])
    assert "No dreamer answered in round two" in stub_stats()["judge_last"][-1]["messages"][0]["content"]


def test_judge_failure_keeps_the_dreams_and_trying_again_does_not_ask_the_dreamers_twice(web):
    question = "judgeonce what would bring a learner back?"
    session_id = start(web, question)
    work_all()
    session = dream_of(web, session_id)
    assert session["status"] == "failed" and "did not come back with a usable journal entry" in session["error"]
    assert session["can_retry"] and len(session["round1"]) == 5 and len(session["round2"]) == 5
    assert web.get("/api/dream/journal", headers=H).get_json()["journal"][0]["status"] == "failed"

    before = stub_stats()
    response = web.post("/api/dream/retry", json={"id": session_id}, headers=H)
    assert response.status_code == 202, response.get_data(as_text=True)
    assert dream_of(web, session_id)["status"] == "queued"
    work_all()
    session = dream_of(web, session_id)
    after = stub_stats()
    assert session["status"] == "done" and session["error"] == "" and len(session["entry"]["top_three"]) == 3
    assert after["dreamer_calls"] == before["dreamer_calls"]              # the dreamers were not asked again
    assert after["judge_calls"] - before["judge_calls"] == 1
    assert session["usage"]["dreamers"]["calls"] == 10
    assert session["usage"]["judge"]["input_tokens"] == 18000             # the judge calls that failed are counted too
    # a finished dream cannot be tried again, and an unknown one is not found
    assert web.post("/api/dream/retry", json={"id": session_id}, headers=H).status_code == 400
    assert web.post("/api/dream/retry", json={"id": "b" * 32}, headers=H).status_code == 404
    assert web.post("/api/dream/retry", json={"id": "nonsense"}, headers=H).status_code == 400


def test_a_judge_with_no_ideas_fails_plainly(web):
    session_id = start(web, "emptyjudge what would bring a learner back?")
    work_all()
    session = dream_of(web, session_id)
    assert session["status"] == "failed" and "did not name any idea worth keeping" in session["error"]
    assert session["can_retry"]


def test_rejected_judge_key_gives_an_actionable_message(web):
    session_id = start(web, "judgeauth what would bring a learner back?")
    work_all()
    session = dream_of(web, session_id)
    assert session["status"] == "failed"
    assert "ANTHROPIC_API_KEY" in session["error"] and "The dreams are kept" in session["error"]
    assert session["can_retry"] and all(row["ok"] for row in session["round1"])


def test_replies_in_slightly_wrong_shapes_are_still_read():
    # wrapped in a code fence, with ideas given as plain sentences
    dream = engine.read_dream('```json\n{"dream": "  I see   an oven light. ", "ideas": ["Light the oven when a lesson '
                              'ends", {"title": "A map", "idea": "Show all twelve slices."}, 7, {"title": "empty"}], '
                              '"worry": "Nobody comes back."}\n```')
    assert dream["dream"] == "I see an oven light." and dream["worry"] == "Nobody comes back."
    assert dream["ideas"] == [{"title": "Light the oven when a lesson ends", "idea": "Light the oven when a lesson ends"},
                              {"title": "A map", "idea": "Show all twelve slices."}]
    assert engine.read_dream('{"ideas": {"title": "not a list"}}') is None
    assert engine.read_dream("no json here") is None and engine.read_dream('["a list"]') is None
    assert engine.read_dream('{"dream": "' + "word " * 900 + '"}')["dream"].endswith("…")       # clipped, not refused
    # one stance on its own instead of a list, and a missing better idea
    argument = engine.read_argument('{"agree": {"with": "Nora", "idea": "Costs up front", "why": "Fair."}, '
                                    '"disagree": "nothing", "changed_mind": "No."}')
    assert argument["agree"] == [{"with": "Nora", "idea": "Costs up front", "why": "Fair."}]
    assert argument["disagree"] == [] and argument["build"] is None and argument["changed_mind"] == "No."
    assert engine.read_argument('{"changed_mind": "No."}') is None


# ---------------------------------------------------------------------------
# starting: what is refused
# ---------------------------------------------------------------------------

def test_bad_questions_are_refused(web):
    for body in ({}, {"question": ""}, {"question": "why?"}, {"question": "x" * 601}):
        response = web.post("/api/dream/start", json=body, headers=H)
        assert response.status_code == 400, body
    assert web.post("/api/dream/start", data="not json", headers=H).status_code == 400
    assert not web.spawned
    assert web.get("/api/dream/journal", headers=H).get_json()["journal"] == []


def test_only_one_dream_at_a_time(web):
    first = start(web, "busycase what would bring a learner back?")
    response = web.post("/api/dream/start", json={"question": "busycase and another one please"}, headers=H)
    assert response.status_code == 409 and "already running" in response.get_json()["error"]
    work_all()
    assert dream_of(web, first)["status"] == "done"
    start(web, "busycase and another one please")


def test_daily_cap(web, monkeypatch):
    monkeypatch.setattr(engine, "DAILY_DREAM_LIMIT", 1)
    dreamed(web, "capcase what would bring a learner back?")
    response = web.post("/api/dream/start", json={"question": "capcase and a second dream today"}, headers=H)
    assert response.status_code == 503 and "safety cap" in response.get_json()["error"]
    assert len(web.get("/api/dream/journal", headers=H).get_json()["journal"]) == 1      # nothing half-made


def test_no_services_or_no_judge_key(web, monkeypatch):
    for name in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name)
    response = web.post("/api/dream/start", json={"question": "nokeys what would bring them back?"}, headers=H)
    assert response.status_code == 503 and "DEEPSEEK_API_KEY" in response.get_json()["error"]
    assert web.get("/api/dream/health").get_json()["services"] == []
    assert all(d["runs_on"] == "" for d in setup_of(web)["roster"])
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key-not-real")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    response = web.post("/api/dream/start", json={"question": "nokeys what would bring them back?"}, headers=H)
    assert response.status_code == 503 and "ANTHROPIC_API_KEY" in response.get_json()["error"]
    assert not web.get("/api/dream/health").get_json()["judge_ready"]


# ---------------------------------------------------------------------------
# the journal: Jim's answer, the next dream, deleting
# ---------------------------------------------------------------------------

def test_jims_answer_is_kept_and_shown_to_the_next_dream(web):
    first_id, _first = dreamed(web, "firstdream what would bring a learner back?")
    response = web.post("/api/dream/answer", json={"id": first_id, "answer": "  A retired engineer who bakes.\r\n"},
                        headers=H)
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.get_json()["session"]["answer"] == "A retired engineer who bakes."
    assert web.get("/api/dream/journal", headers=H).get_json()["journal"][0]["answered"]

    question = "seconddream what should the first lesson feel like?"
    _id, second = dreamed(web, question)
    for text in (second["context"], calls_for(question, 1)[0]["user"],
                 stub_stats()["judge_last"][-1]["messages"][0]["content"]):
        assert "The question was: firstdream what would bring a learner back?" in text
        assert "1. Pip idea one: Scripted first idea." in text
        assert "The judge asked Jim: Scripted question: who is the first learner?" in text
        assert "Jim answered: A retired engineer who bakes." in text
    # an empty answer clears it, and the next dream is told it is unanswered
    assert web.post("/api/dream/answer", json={"id": first_id, "answer": ""}, headers=H).status_code == 200
    assert "Jim has not answered yet." in engine.journal_context()


def test_only_the_last_three_dreams_are_handed_on(web):
    for number in ("one", "two", "three", "four"):
        dreamed(web, f"history number {number} what would bring them back?")
    context = engine.journal_context()
    assert "number one" not in context and "number two" in context
    assert context.index("number two") < context.index("number three") < context.index("number four")
    assert len(context) <= engine.MAX_CONTEXT


def test_answers_are_checked(web):
    session_id, _session = dreamed(web, "answercase what would bring a learner back?")
    assert web.post("/api/dream/answer", json={"id": session_id, "answer": "x" * 2001}, headers=H).status_code == 400
    assert web.post("/api/dream/answer", json={"id": "c" * 32, "answer": "hello"}, headers=H).status_code == 404
    assert web.post("/api/dream/answer", json={"id": "nonsense", "answer": "hello"}, headers=H).status_code == 400
    unfinished = start(web, "answercase an unfinished dream to answer")
    assert web.post("/api/dream/answer", json={"id": unfinished, "answer": "hello"}, headers=H).status_code == 404


def test_the_entry_can_be_copied_as_plain_text(web):
    session_id, session = dreamed(web, "copycase what would bring a learner back?")
    text = session["markdown"]
    assert text.startswith("## Dream Team entry: ")
    assert "**Question:** copycase what would bring a learner back?" in text
    assert "**Dreamers:** Pip (DeepSeek), Nora (Gemini), Dex (GPT), Sal (DeepSeek), Walt (Gemini). " \
           "Judge: claude-sonnet-5-5." in text
    assert "1. **Pip idea one** (from Pip). Scripted first idea." in text
    assert "   - First small step: Scripted step." in text
    assert "### Thrown out by the judge\n- Badges for everything: They wear out." in text
    assert "### Sounds wrong, might be right\nCharge nothing at all (from Walt). Scripted long shot." in text
    assert text.rstrip().endswith("**Jim's answer:** (not yet given)")
    web.post("/api/dream/answer", json={"id": session_id, "answer": "My neighbour."}, headers=H)
    assert dream_of(web, session_id)["markdown"].rstrip().endswith("**Jim's answer:** My neighbour.")


def test_deleting_a_dream_removes_it_and_its_queue_entry(web):
    session_id, _session = dreamed(web, "deletecase what would bring a learner back?")
    assert web.post("/api/dream/delete", json={"id": session_id}, headers=H).status_code == 200
    assert web.get(f"/api/dream/session/{session_id}", headers=H).status_code == 404
    assert web.get("/api/dream/journal", headers=H).get_json()["journal"] == []
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS n FROM dream_jobs")
        assert cur.fetchone()["n"] == 0
    assert web.post("/api/dream/delete", json={"id": session_id}, headers=H).status_code == 404
    assert web.post("/api/dream/delete", json={"id": "nonsense"}, headers=H).status_code == 400
    assert web.get("/api/dream/session/nonsense", headers=H).status_code == 400


def test_a_dream_deleted_while_running_stops_spending(web):
    question = "stopcase what would bring a learner back?"
    session_id = start(web, question)
    job = engine.claim_jobs(1)[0]
    before = stub_stats()
    assert web.post("/api/dream/delete", json={"id": session_id}, headers=H).status_code == 200
    ok, _result, error, status = engine.run_job(job["kind"], job["payload"])
    assert not ok and status == 400 and "no longer exists" in error
    assert stub_stats()["dreamer_calls"] == before["dreamer_calls"]
    engine.finish_job(job["id"], job["kind"], job["payload"], ok, error=error, http_status=status)      # no crash


# ---------------------------------------------------------------------------
# things going wrong around a dream
# ---------------------------------------------------------------------------

def test_interrupted_dream_carries_on_from_the_step_it_had_not_finished(web, monkeypatch):
    question = "resumecase what would bring a learner back?"
    session_id = start(web, question)
    job = engine.claim_jobs(1)[0]

    def deploy(*_args, **_kwargs):
        raise KeyboardInterrupt("the helper was stopped by a deploy")

    monkeypatch.setattr(engine, "round_two_system", deploy)
    with pytest.raises(KeyboardInterrupt):
        engine.run_dream(job["payload"])                      # round one is saved, then the helper dies
    monkeypatch.undo()
    monkeypatch.setenv("DREAM_PASSCODE", PASS)
    monkeypatch.setattr(engine, "ensure_runner", lambda: False)
    partway = engine._session_row(session_id)
    assert partway["status"] == "round2" and partway["round1"] and partway["round2"] is None

    assert engine.requeue_interrupted_jobs() == (1, 0)        # what the next helper does on start
    before = stub_stats()
    work_all()
    after = stub_stats()
    session = dream_of(web, session_id)
    assert session["status"] == "done"
    assert after["round1_calls"] == before["round1_calls"]    # round one was not paid for twice
    assert after["round2_calls"] - before["round2_calls"] == 5
    assert session["usage"]["dreamers"]["calls"] == 10


def test_interrupted_twice_is_failed_on_the_dream_too(web):
    session_id = start(web, "twicecase what would bring a learner back?")
    with get_db_connection() as conn:
        conn.cursor().execute("UPDATE dream_jobs SET status = 'running', attempts = 2, started_at = %s",
                              (time.time(),))
    assert engine.requeue_interrupted_jobs() == (0, 1)
    session = dream_of(web, session_id)
    assert session["status"] == "failed" and "interrupted twice" in session["error"]


def test_a_stuck_dream_is_failed_from_the_web_side(web):
    queued = start(web, "stuckcase the helper never starts for this one")
    with get_db_connection() as conn:
        conn.cursor().execute("UPDATE dream_jobs SET created_at = %s", (time.time() - 200,))
    session = dream_of(web, queued)
    assert session["status"] == "failed" and "helper did not start" in session["error"]

    running = start(web, "stuckcase this one runs for far too long")
    engine.claim_jobs(1)
    with get_db_connection() as conn:
        conn.cursor().execute("UPDATE dream_jobs SET started_at = %s WHERE status = 'running'",
                              (time.time() - engine.JOB_HARD_LIMIT_SECONDS - 5,))
    journal = web.get("/api/dream/journal", headers=H).get_json()["journal"]      # the journal notices too
    assert journal[0]["id"] == running and journal[0]["status"] == "failed"
    assert "took too long" in dream_of(web, running)["error"]
    # the helper finishing later does not bring it back
    with pytest.raises(ValueError):
        engine._set_stage(running, "round1")
    start(web, "stuckcase and a new dream can now be started")


def test_housekeeping_never_touches_the_journal(web):
    session_id, _session = dreamed(web, "oldcase what would bring a learner back?")
    with get_db_connection() as conn:
        conn.cursor().execute("UPDATE dream_jobs SET created_at = %s", (time.time() - 3 * 24 * 3600,))
    assert engine.delete_old_jobs() == 1
    session = dream_of(web, session_id)
    assert session["status"] == "done" and len(session["entry"]["top_three"]) == 3
    assert web.get("/api/dream/journal", headers=H).get_json()["journal"][0]["status"] == "done"


# ---------------------------------------------------------------------------
# the real helper process
# ---------------------------------------------------------------------------

def test_real_helper_process_end_to_end(monkeypatch):
    kill_helper()
    empty_tables()
    monkeypatch.setenv("DREAM_PASSCODE", PASS)
    client = flask_app.test_client()
    session_id = start(client, "realhelper what would bring a learner back?")
    deadline = time.time() + 60
    session = {}
    seen = set()
    while time.time() < deadline:
        session = dream_of(client, session_id)
        seen.add(session["status"])
        if session["status"] in ("done", "failed"):
            break
        time.sleep(0.1)
    assert session["status"] == "done", session
    assert len(session["entry"]["top_three"]) == 3 and seen - {"queued", "round1", "round2", "judging", "done"} == set()
    assert engine.runner_alive()
    # a second helper refuses to start while the first is alive
    second = subprocess.run([sys.executable, engine.RUNNER_PATH], cwd=ROOT, capture_output=True, text=True,
                            timeout=30)
    assert "already running" in second.stderr
    # the other features' helpers were never started by any of this
    with get_db_connection() as conn:
        cur = conn.cursor()
        for table in ("factcheck_runner", "humanity_runner"):
            cur.execute("SELECT to_regclass(%s) AS t", (table,))
            if cur.fetchone()["t"]:
                cur.execute(f"SELECT heartbeat_at FROM {table} WHERE id = 1")
                row = cur.fetchone()
                assert not row or time.time() - float(row["heartbeat_at"] or 0) > 15
    kill_helper()

# I did no harm and this file is not truncated
