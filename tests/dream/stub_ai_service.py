"""
The Dream Team — stand-in for the AI services (TESTS ONLY)
File: tests/dream/stub_ai_service.py
Created: December 26, 2026
Last Updated: December 26, 2026 (afternoon) — second tries: garbleonce, cutoff, emptyreply

PURPOSE:
    A tiny local web service that answers like the Anthropic Messages API (the
    judge) and like the three services the dreamers run on (GPT, DeepSeek,
    Gemini), so the Dream Team can be tested end to end (real engine, real
    helper process, real AI libraries) without keys and without spending
    money. Nothing in the Swarm imports this file. What it says means nothing.

    Each dreamer's reply names the dreamer, so the tests can tell who said
    what: "<Name> dreams about ..." and ideas titled "<Name> idea one".

    Keywords in the question steer it:
      Dreamers
        garble       DeepSeek answers with text that is not the asked-for JSON
                     (every time, so the second try fails too)
        garbleonce   DeepSeek garbles its first answer and answers properly
                     when asked again
        cutoff       DeepSeek's answer stops half-way and the service says it
                     ran out of room (finish_reason "length"), every time
        emptyreply   DeepSeek answers with nothing at all, every time
        geminidown   Gemini answers 402 (out of credit)
        onlyone      both of the above, so only GPT's dreamer answers
        quietround   every dreamer answers round one, nobody answers round two
      The judge
        judgeauth    the judge's service rejects the key (401)
        neverjudge   the judge never records an entry
        emptyjudge   the judge records an entry with no ideas in it
        judgeonce    the judge fails the first time a dream with this question
                     reaches it (its first two calls: the engine asks once more
                     before giving up), and answers after that (for "try again")

    Usage:  python tests/dream/stub_ai_service.py [port]
    GET /_stats returns the call counts and the last request bodies.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import json
import os
import re
import sys
import time

from flask import Flask, jsonify, request

app = Flask(__name__)
STATS = {"judge_calls": 0, "dreamer_calls": 0, "round1_calls": 0, "round2_calls": 0,
         "judge_last": [], "dreamer_last": []}
SEEN_BY_JUDGE = {}
DELAY = float(os.environ.get("STUB_DELAY", "0.1"))


def _section(text, tag):
    match = re.search(rf"<{tag}>\n?(.*?)\n?</{tag}>", text, re.S)
    return match.group(1).strip() if match else ""


def _name(system):
    match = re.match(r"You are ([^(.\n]+?)(?: \(|\.)", system)
    return match.group(1).strip() if match else "Someone"


def _others(text):
    """The names heading each dream in <the_others_dreams>."""
    return re.findall(r"^([A-Z][^:\n(]{0,40}?)(?: \([^)\n]*\))?:$", _section(text, "the_others_dreams"), re.M)


@app.get("/_stats")
def stats():
    return jsonify(STATS)


# ---------------------------------------------------------------------------
# the judge (Anthropic Messages API)
# ---------------------------------------------------------------------------

def _message(content, stop_reason, model="stub"):
    return jsonify({
        "id": "msg_stub", "type": "message", "role": "assistant", "model": model,
        "content": content, "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 6000, "output_tokens": 1500},
    })


@app.post("/v1/messages")
def messages():
    body = request.get_json()
    STATS["judge_calls"] += 1
    STATS["judge_last"] = (STATS["judge_last"] + [body])[-4:]
    time.sleep(DELAY)
    first = body["messages"][0]["content"]
    text = first if isinstance(first, str) else " ".join(p.get("text", "") for p in first if isinstance(p, dict))
    question = _section(text, "tonights_question")
    model = body.get("model", "stub")
    SEEN_BY_JUDGE[question] = SEEN_BY_JUDGE.get(question, 0) + 1
    if "judgeauth" in question:
        return jsonify({"type": "error", "error": {"type": "authentication_error",
                                                   "message": "invalid x-api-key"}}), 401
    if "neverjudge" in question or ("judgeonce" in question and SEEN_BY_JUDGE[question] <= 2):
        return _message([{"type": "text", "text": "I read the dreams."}], "end_turn", model)
    names = re.findall(r"^([A-Z][^:\n(]{0,40}?)(?: \([^)\n]*\))?:$", _section(text, "round_one_dreams"), re.M)
    entry = {
        "headline": f"Scripted headline: {len(names)} dreamers answered.",
        "top_three": [] if "emptyjudge" in question else [
            {"title": f"{names[0]} idea one", "idea": "Scripted first idea.", "from": [names[0], "Nobody Real"],
             "why": "Scripted why.", "first_step": "Scripted step."},
            {"title": "A joined idea", "idea": "Scripted second idea.", "from": names[:2],
             "why": "Scripted why.", "first_step": "Scripted step."},
            {"title": "Third", "idea": "Scripted third idea.", "from": names[-1].upper(),
             "why": "Scripted why.", "first_step": "Scripted step."},
            {"title": "A fourth that must be dropped", "idea": "Too many.", "from": [],
             "why": "x", "first_step": "x"},
        ],
        "agreed": [f"{names[0]} and {names[1]} both want it short."] if len(names) > 1 else [],
        "fought": ["Scripted fight."],
        "thrown_out": [{"idea": "Badges for everything", "why": "They wear out."}, {"idea": "", "why": "no idea"}],
        "long_shot": {"idea": "Charge nothing at all", "from": names[-1], "why": "Scripted long shot."},
        "question_for_jim": "Scripted question: who is the first learner?",
    }
    return _message([{"type": "tool_use", "id": "toolu_stub", "name": "record_journal_entry", "input": entry}],
                    "tool_use", model)


# ---------------------------------------------------------------------------
# the dreamers (GPT, DeepSeek, Gemini)
# ---------------------------------------------------------------------------

def _dreamer_reply(who, system, user_text):
    """Returns (http_status, text_or_error_json)."""
    name = _name(system)
    question = _section(user_text, "tonights_question")
    second = "ROUND TWO" in system
    STATS["dreamer_calls"] += 1
    STATS["round2_calls" if second else "round1_calls"] += 1
    STATS["dreamer_last"] = (STATS["dreamer_last"] + [
        {"who": who, "name": name, "round": 2 if second else 1, "system": system, "user": user_text}])[-24:]
    time.sleep(DELAY)
    down = "onlyone" in question
    if who == "gemini" and (down or "geminidown" in question):
        return 402, {"error": {"code": 402, "message": "Your prepayment credits are depleted.",
                               "status": "RESOURCE_EXHAUSTED"}}
    again = "Your last answer could not be read" in user_text
    STATS["second_tries"] = STATS.get("second_tries", 0) + (1 if again else 0)
    if who == "deepseek" and "cutoff" in question:
        return 200, ('{"dream": "' + name + ' starts to dream about a kitchen and then', "length")
    if who == "deepseek" and "emptyreply" in question:
        return 200, ""
    if who == "deepseek" and "garbleonce" in question and not again:
        return 200, "Happy to dream about it some other time."
    if who == "deepseek" and "garbleonce" not in question and (down or "garble" in question):
        return 200, "Happy to dream about it some other time."
    if second:
        if "quietround" in question:
            return 200, "I have nothing to add."
        others = _others(user_text) or ["Someone"]
        return 200, json.dumps({
            "agree": [{"with": others[0], "idea": f"{others[0]} idea one", "why": f"{name} agrees."}],
            "disagree": [{"with": others[-1], "idea": f"{others[-1]} idea two", "why": f"{name} disagrees."}],
            "build": {"title": f"{name} better idea", "idea": f"{name} joins two ideas."},
            "changed_mind": f"{name} changed nothing.",
        })
    return 200, json.dumps({
        "dream": f"{name} dreams about: {question[:60]}",
        "ideas": [{"title": f"{name} idea one", "idea": f"The first idea from {name}."},
                  {"title": f"{name} idea two", "idea": f"The second idea from {name}."},
                  {"title": "", "idea": ""}],
        "worry": f"{name} worries nobody comes back.",
    })


@app.post("/<who>/chat/completions")
def chat_completions(who):
    body = request.get_json()
    system = body["messages"][0]["content"]
    status, reply = _dreamer_reply(who, system, body["messages"][-1]["content"])
    if status != 200:
        return jsonify(reply), status
    finish = "stop"
    if isinstance(reply, tuple):
        reply, finish = reply
    STATS["last_max_tokens"] = body.get("max_tokens") or body.get("max_completion_tokens")
    return jsonify({"id": "c1", "object": "chat.completion", "created": 1, "model": body.get("model"),
                    "choices": [{"index": 0, "finish_reason": finish,
                                 "message": {"role": "assistant", "content": reply}}],
                    "usage": {"prompt_tokens": 1200, "completion_tokens": 300, "total_tokens": 1500}})


@app.post("/gemini/<version>/models/<path:model_and_action>")
def gemini(version, model_and_action):
    body = request.get_json()
    instruction = body.get("systemInstruction") or body.get("system_instruction") or {}
    system = " ".join(part.get("text", "") for part in instruction.get("parts", []))
    user_text = body["contents"][0]["parts"][0]["text"]
    status, reply = _dreamer_reply("gemini", system, user_text)
    if status != 200:
        return jsonify(reply), status
    return jsonify({"candidates": [{"content": {"role": "model", "parts": [{"text": reply}]},
                                    "finishReason": "STOP", "index": 0}],
                    "usageMetadata": {"promptTokenCount": 1200, "candidatesTokenCount": 300,
                                      "totalTokenCount": 1500}})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5094
    app.run(host="127.0.0.1", port=port, threaded=True, debug=False)

# I did no harm and this file is not truncated
