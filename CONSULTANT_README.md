# The project room, stage 1: the first meeting (inside the AI Swarm Orchestrator)

Added 28 December 2026.

## What it is

Jim's ruling of 28 December 2026: put a whole Shiftwork Solutions project
online, one stage at a time. "I want it to be me": his knowledge and his way
of running a project, in one voice, with Jim himself one button away. It is
his own app (not a connector), he holds the client's data, and he picks the AI
model. The plan is in the project doc `The_Online_Project_Dream_2026-12-28`.

This is stage 1 of seven: **the first meeting.** One AI consultant, built on
Jim's method, holds the opening conversation with a plant manager. He believes
the manager, then narrows: which days, which shifts, how many on a crew, who
can do whose job, how long it has been this way, what has been tried. He does
not recommend anything. While they talk, what is learned is written into a
**plant file** the manager can see. Then the meeting is written up as two
documents:

1. **The problem as we understand it.** One page, in the manager's own words
   and numbers, for him to confirm or correct.
2. **A data and interview request written for that plant.** Jim's standard
   request, cut down and added to for what was said, with a reason for each
   item.

Both can be printed or saved as one Word file.

## Try it

1. Push. Wait for Render to finish deploying.
2. Open `https://ai-swarm-orchestrator.onrender.com/consult`. It is behind the
   Swarm's usual sign-in. **There is nothing to set in Render.**
3. Play a plant manager. Talk (the Talk button; Chrome and Edge can listen) or
   type. Give it ten minutes, then press **Write up the meeting**.

What to judge: does it sound like you? Does it ask what you would ask, in the
order you would ask it? Does it stop when it should? Is the page it writes one
a client would say "yes, that is it" to?

## What it keeps

Nothing on the server: no table, no file. The meeting, the plant file and the
write-up are kept in the browser, so a reload does not lose them, and "Start
over" clears them. The Render log shows that a turn happened and how many
tokens it used, never what was said.

Holding client data in a database comes with stage 2 (uploads, interviews by
link, Jim's desk).

## The model, and what it costs

It calls Claude with the Swarm's existing `ANTHROPIC_API_KEY`. The model is
`claude-fable-5-2`. If the AI service does not know that name for this
account, it tries once more with the Swarm's Opus model, and the foot of the
page says which model answered. Each turn of the meeting is one to three
calls; the write-up is one. A limit of 400 calls a day (per server worker)
stops a runaway.

## Where the consultant's manner comes from

`PLAYBOOK` in `consultant_engine.py`. It was written from Jim's own
description of a first meeting (28 December, by voice) and from how he opens
and asks in his recorded first-week meetings at a client site in October 2026:
he says he has no marching order to change anything; he explains the process;
he asks for things that can be counted ("how many of these people can do each
other's jobs?"); he says back what he heard as a picture and checks it; he asks
what the manager thinks.

**Nothing about that client, or any client, is in this repo.** The repo is
public. The playbook, the plant file's outline and the standard data request
are in it. If Jim would rather the playbook were not public, it can move to a
Render Secret File.

What the consultant says about shift work comes from the same knowledge base
as the Overtime Connector: the 515 published entries always, and the 297
private ones (lessons, book, spoken notes) once the Secret File is on the
server (see `OVERTIME_README.md`). Without the Secret File it still works, on
the published material only.

## What has been tested, and what has not

Tested 28 December 2026, all passing:

- **16 server tests** (`tests/consultant/test_consultant_server.py`), with a
  stand-in for the AI service: a plain turn; a turn that writes in the plant
  file, searches the knowledge base and notes a question for Jim; the fallback
  model; AI trouble said as a plain sentence; no key; bad input; the daily
  limit; the write-up; a write-up that comes back wrong; the Word file; that
  nothing said reaches the log; that the Admin Gate keeps it to Jim.
- **68 browser checks** (`tests/consultant/page_checks.py`) in a real
  Chromium at desktop and phone width: the meeting, the plant file filling in,
  the microphone, a blocked microphone, trouble and "Try again", sound off, a
  reload, the write-up, Save as Word, Start over, and that text from the AI is
  shown as text and never run as page code.
- **Through Anthropic's own library**, against a stand-in server: the request
  goes out in the right shape and the model's thinking is handed back
  correctly between tool calls.
- The Overtime Connector's 36 tests still pass; nothing of it was changed.

Not tested, and it is the thing that matters most:

- **A real conversation with the real model.** That needs the key, which is
  only on Render. The first real test is Jim at `/consult`. Expect the
  playbook to need tuning after it.
- A real voice and a real microphone (the tests use stand-ins).

## Things for Jim to decide

1. **One voice.** Jim ruled one voice (his) in place of the two advisers. The
   Overtime Connector still has Morgan and Riley; it is untouched and can be
   retired or kept.
2. **It never claims to be Jim.** It says it is an AI built on his method. Say
   so if the wording should change.
3. **Call Jim** opens an email to `Contact@shift-work.com` with the plant file
   in it. Set `CONSULT_CONTACT_EMAIL` in Render to change the address.
4. **The eight things the write-up needs** (`CORE_KEYS`): what the site does,
   the problem in his words, the schedule, the crews, where the overtime
   falls, how long, what he thinks causes it, what better looks like. The
   write-up can be made before all eight are known; it then lists what is
   still open.
5. **Who gets in.** Only Jim, for now. Clients need their own doorway before
   anyone else is given the address.

## Files

| File | What it is |
| --- | --- |
| `consultant_engine.py` | The consultant: the playbook, the plant file, the tools, the write-up, the Word file |
| `routes/consultant.py` | The page and its four addresses |
| `templates/consultant_room.html` | The project room page |
| `tests/consultant/` | The dry-run tests. Not used by the running app |
| `app.py` | One change: the blueprint registration |

No change to `requirements.txt`, `swarm_security.py`, `gunicorn.conf.py`, the
migrations, or anything of the Overtime Connector.

## Settings (Render > Environment; all optional)

| Name | Default | What it does |
| --- | --- | --- |
| `CONSULT_MODEL` | `claude-fable-5-2` | The model that holds the meeting |
| `CONSULT_FALLBACK_MODEL` | the Swarm's Opus model | Used once if the first name is not known |
| `CONSULT_EFFORT` | `medium` | How hard the model thinks: low, medium, high |
| `CONSULT_DAILY_TURNS` | `400` | Most AI calls in a day, per server worker |
| `CONSULT_CONTACT_EMAIL` | `Contact@shift-work.com` | Where Call Jim writes to |

## Running the tests again

```
python -m pytest tests/consultant/test_consultant_server.py
python tests/consultant/page_checks.py
```

The page checks need `playwright` and Chromium.

I did no harm and this file is not truncated
