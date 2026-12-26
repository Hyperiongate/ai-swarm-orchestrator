# The Dream Team (inside the AI Swarm Orchestrator)

Added 26 December 2026, from Jim's voice design that morning: a few named AI
dreamers, each with its own point of view, running on the cheap AI services the
Swarm already has keys for, with a better model as the judge.

Open **/dream** on the Swarm.

## What it does

You type or say one question about your idea, press **Start the dream**, and get
one journal entry back a few minutes later. Nothing is built. In between:

1. **Round one: dream alone.** Every dreamer is given the same idea and the same
   question, and answers in character. No dreamer sees another's answer.
2. **Round two: argue.** Every dreamer is shown the others' dreams and says who
   they agree with, who they disagree with, and one better idea.
3. **The judge.** Claude reads both rounds, throws out the weak ideas, and writes
   the journal entry.

A journal entry has:

- one line: the most useful thing the dreams turned up;
- **the top three ideas, ranked**, each with who it came from, why it matters,
  and a first small step you could take this week without building anything;
- what the dreamers agreed on, and where they fought;
- one idea that **sounds wrong but might be right**;
- what the judge threw out, and why;
- **one question for you.** Type your answer under it and save. The next dream's
  dreamers are shown the last three entries, including your answers, so each
  dream builds on the last.

**Copy for Claude** puts the whole entry on the clipboard as plain text, to paste
into a chat (for example the My Tutor project, where the long-running dream
journal lives). **Read the dreams** shows what every dreamer actually said in
both rounds.

## The dreamers

The team starts as five:

| Name | Who they are | Runs on |
| --- | --- | --- |
| Pip | The bored twelve-year-old | DeepSeek |
| Nora | The skeptical parent | Gemini |
| Dex | The game designer | GPT |
| Sal | The marketer | DeepSeek |
| Walt | The teacher who has seen every gimmick fail | Gemini |

On **The dreamers** tab you can rename them, rewrite their points of view, choose
where each one runs, add or remove dreamers (two to seven), or go back to the
original five. The name and the point of view are what make them think
differently. Mixing the services matters too: five dreamers on one service tend
to give the same ideas five times.

If a service has no key on the server, its dreamers are moved to the services
that do, spread evenly. One service is enough to dream; three is better.

## The idea

**The idea** tab holds the text every dreamer is given before the question. It
starts as Jim's learning coach (the learner's own AI teaches; the layer on top
adds a character, a place, the whole plan up front, and rewards; no learner data
is kept). Change it as the thinking changes, or use the page for a different
idea altogether. Rules written there are respected by the dreamers and enforced
by the judge.

## What leaves the Swarm

The idea, the question, a short summary of the last three journal entries (with
your answers) and the dreams themselves are sent to the other companies' AI
services. **DeepSeek's service runs in China.** Put nothing in the idea or the
question about real learners, clients or children. The page says this next to
the question box. `DREAM_SERVICES` can leave a service out altogether.

## When something goes wrong

- **A dreamer's answer cannot be read** (added the afternoon of 26 December,
  after DeepSeek did this in two of the first four real dreams): the dreamer
  is asked once more, with twice the room and a request to keep it short. If
  it still fails, "Read the dreams" says which of three things went wrong (the
  answer was cut off, it was empty, or it was not in the shape asked for) and
  shows the first part of what it sent. The same goes to the Render log.
- **A dreamer gives no answer at all** (its service is down or out of credit):
  it is not asked again. The others carry on, and the entry names who was
  silent and why. Only dreamers who dreamed take part in the argument.
- **Fewer than two dreamers answer:** nothing is sent to the judge, and the entry
  says who failed and why.
- **The judge fails:** the dreams are kept. **Send to the judge again** finishes
  the entry without asking, or paying, the dreamers twice.
- **A deploy interrupts a dream:** the next helper carries on from the step that
  was not finished. Interrupted twice, the dream is marked as failed.
- **Only one dream runs at a time**, and there is a daily cap (10), so a
  double-click or a stuck page cannot run up a bill.

## Cost

A dream is 10 short calls to the cheap services (five dreamers, two rounds) and
one call to Claude as the judge. Each finished entry shows an estimate for the
judge, and the number of dreamer calls and tokens. The dreamers are billed on
their own accounts (DeepSeek, Google, OpenAI); the judge is billed on the Swarm's
Anthropic API key, which is separate from a Claude subscription. Expect cents per
dream. The estimate uses the same price table as the fact-checker; the AI
companies' invoices are the real figures.

## To deploy

1. Review the changes (`git diff`), commit and push to GitHub; Render deploys as usual.
2. The page uses the first passcode it finds: `DREAM_PASSCODE`, then
   `HUMANITY_PASSCODE`, then `FACTCHECK_PASSCODE`. If the Humanity Index or the
   fact-checker already has one, **nothing needs to be set**: that passcode
   opens this page too. If none is set, the page stays locked.
3. Open `https://<the Swarm address>/dream`. Start with one question and look
   for `[Dream] Dream helper started` in the Render log.

It uses the Swarm's existing keys (`ANTHROPIC_API_KEY` for the judge;
`DEEPSEEK_API_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY` for the dreamers). Its
four database tables (`dream_jobs`, `dream_runner`, `dream_sessions`,
`dream_settings`) create themselves on first use. No change to
`requirements.txt`, `gunicorn.conf.py` or the migrations.

## Files

| File | What it is |
| --- | --- |
| `templates/dream.html` | The page. |
| `routes/dream.py` | The page route, the passcode, and the small API. |
| `dream_engine.py` | The dreamers, the idea, the instructions for both rounds and the judge, the queue, the journal. |
| `dream_runner.py` | The separate helper process that does the AI work. |
| `tests/dream/` | The dry-run tests. Not used by the running app. |
| `app.py` | One change: the blueprint registration. |
| `swarm_security.py` | One change: the Admin Gate knows this page has its own passcode. |
| `tests/security/test_admin_gate.py` | Its list of own-login pages now includes this one. |

It borrows the fact-checker's tested Claude call and its connections to GPT,
DeepSeek and Gemini by importing them, the same way the Humanity Index does.
Nothing in the fact-checker's or the Humanity Index's files changed. If
`factcheck_engine.py` or `factcheck_panel.py` is edited later, run the Dream
Team tests too.

Unlike the fact-checker's panel, the dreamers are not limited by
`FACTCHECK_PANEL`. Switching the fact-check panel off does not switch dreaming off.

## Optional settings (Render > Environment)

| Name | Default | What it does |
| --- | --- | --- |
| `DREAM_PASSCODE` | none (falls back to `HUMANITY_PASSCODE`, then `FACTCHECK_PASSCODE`) | The page's passcode |
| `DREAM_JUDGE_MODEL` | `claude-sonnet-5-5` | The judge |
| `DREAM_SERVICES` | every service with a key, cheapest first | Which services dream, in order, e.g. `deepseek,gemini` |
| `DREAM_MODEL_DEEPSEEK` | the fact-check panel's DeepSeek model | The DeepSeek model the dreamers use |
| `DREAM_MODEL_GEMINI` | the fact-check panel's Gemini model | The Gemini model the dreamers use |
| `DREAM_MODEL_GPT` | the fact-check panel's GPT model | The GPT model the dreamers use |
| `DREAM_DAILY_LIMIT` | `10` | Safety cap on dreams started per day |

## What has and has not been tested

Tested 26 December 2026, all passing:

- 42 server tests against PostgreSQL 16 with this repo's libraries and the real
  AI libraries pointed at a stand-in service: the passcode on every route and
  its two fallbacks; where each dreamer runs, including when a service is
  missing; a whole dream; that round one is dreamed alone (no dreamer is sent
  another's dream); that round two shows the others; that the judge sees both
  rounds and is not given web search; a garbling service; an unreadable answer being
  asked for again (and used, or reported as cut off, empty or the wrong shape);
  a service out of credit; too few dreams; a silent second round; a judge that fails and "try
  again" (the dreamers are not asked twice, and failed judge calls are still
  counted in the cost); a rejected key; bad questions, dreamers and ideas; one
  dream at a time; the daily cap; no keys; Jim's answer reaching the next dream;
  only the last three entries being handed on; the plain-text copy; deleting,
  including while a dream runs (it stops spending); an interrupted dream
  carrying on from the unfinished step; a stuck dream being failed; housekeeping
  never touching the journal; replies in slightly wrong shapes still being
  read; and the real helper process end to end.
- 61 page checks in a real Chromium browser, served by gunicorn with this repo's
  `gunicorn.conf.py` and the real helper process: the passcode, a dream watched
  step by step, the entry, the answer, reading the dreams, copying, a reload,
  the failure cases and "Send to the judge again", the dreamers and idea tabs,
  text from the AI services shown as text and never run as page code, a pretend
  microphone, deleting, phone width and dark mode.
- The Swarm's own tests (Admin Gate, fact-checker, Humanity Index) all still
  pass, and the whole `app.py` starts with the same routes as before plus the 11
  new ones.

**Not yet tested:** real dreams from the real AI models (their quality, speed
and cost, and whether each service's model answers in the asked-for shape), and
a real microphone, because the test environment has neither. The first dream on
Render is the first real test. If a service's dreamers come back as "its answer
could not be read", that service's model is the thing to look at.

## Running the tests again

From the repo root, with a throwaway database:

```
DATABASE_URL=postgresql://... python -m pytest tests/dream/test_dream_server.py
DATABASE_URL=postgresql://... python tests/dream/page_checks.py
```

Run each feature's test folder on its own; each points the AI libraries at its
own stand-in service. The page checks also need `playwright` and Chromium.

## Not built yet

- A dream on a schedule (for example one every week). Today a dream starts when
  the button is pressed.
- Sending the entry into a Claude project automatically. Today it is copied and
  pasted.
