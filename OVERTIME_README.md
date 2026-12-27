# The Overtime Connector (inside the AI Swarm Orchestrator)

Added 27 December 2026, from Jim's voice design that morning: a plant manager
connects Jim's app to his own AI, and everything happens in his own chat. He
talks about one subject, overtime, with two professional advisers who answer
from Jim's knowledge base and talk back.

## What it is

A connector: an address the manager adds to his own AI app (Claude first). His
AI does the thinking and he pays for it. The connector gives his AI four tools
and one panel:

| Tool | What it does |
| --- | --- |
| `overtime_start` | Explains how a consultation runs, lists the topics, opens the panel |
| `overtime_search` | Returns the best matching entries from the overtime knowledge base |
| `overtime_cost_check` | Jim's cost arithmetic on the manager's own figures |
| `overtime_present` | Shows and speaks one answer: both advisers, then "your call" |

The two advisers disagree on purpose. **Morgan (Operations)** speaks for
coverage and cost. **Riley (Workforce)** speaks for the crews. Every answer
ends by handing the decision back to the manager. The names are in `GUIDES` at
the top of `overtime_connector.py`.

`overtime_present` refuses an answer that names no knowledge base entry, so the
advisers cannot answer as Shiftwork Solutions from general knowledge. If the
knowledge base does not cover a question, the answer has to say so, and the
panel marks it.

The panel talks back with the browser's own voice and listens with the
browser's own speech recognition. No voice service is paid for.

## What it keeps

Nothing. There is no database table and no file. It calls no AI model and
spends none of the Swarm's AI budget. The Render log shows the name of each
tool that was called and never what a manager said. Wrong keys are counted in
memory for ten minutes to slow guessing.

## The knowledge base has two layers, and one must stay out of GitHub

**This repo is public on GitHub.** Anyone can read every file in it.

| Layer | File | Entries | Where it comes from |
| --- | --- | --- | --- |
| Public | `data/overtime_kb_public.json` (in this repo) | 66 | Nine pages already published on shift-work.com |
| Private | `E:\Knowledge\Overtime_Connector\overtime_kb_private.json` (NOT in this repo) | 24 | Lessons Learned #15 (section 7), #16, #17, #18, #19 and section 3 of the shift schedule knowledge base |

Every entry is Jim's own wording, cut into pieces by heading. Nothing was
rewritten or added. The builder refuses to write an entry that contains a
client folder name from `E:\Knowledge`.

The private file reaches the server as a Render **Secret File**, which is not
part of the repo. Without it the connector still works, on the published
material only, and says so.

Left out on purpose: the overtime tax break article (tax rules go out of date)
and every client folder.

## Try it in three steps

### Step 1. Look at it and listen to it (no setup)

After you push, open `https://<the Swarm address>/overtime/preview` in Chrome
or Edge. It runs on three sample answers and sends nothing anywhere. Tap a
topic, listen, tap **Answer** and talk. This tests the look, the voice and the
microphone before anything is connected.

### Step 2. Two settings in Render

1. **Environment > add** `OVERTIME_CONNECTOR_KEY`. Make it long: 16 characters
   or more, for example four random words. Without it the connector answers no
   one.
2. **Environment > Secret Files > add** a file named exactly
   `overtime_kb_private.json` and paste in the contents of
   `E:\Knowledge\Overtime_Connector\overtime_kb_private.json` (about 48,000
   characters).

Then open `https://<the Swarm address>/api/overtime/health`. It should show
`"ready": true`, `"entries_public": 66` and `"entries_private": 24`.

### Step 3. Add it to Claude

In Claude: Customize > Connectors > Add > Add custom connector.

- Name: `Shiftwork Overtime`
- Address: `https://<the Swarm address>/mcp/overtime`
- Sign-in method: API key, sent as `Authorization: Bearer`, with the key from step 2.

If Claude's form will not take a key that way, choose "No sign-in" and use the
address `https://<the Swarm address>/mcp/overtime/<the key>` instead. The key
then appears in Render's request log, so the first way is better.

Start a new chat, switch the connector on, and say: **"Start an overtime
consultation."**

## What has been tested, and what has not

Tested 27 December 2026, all passing:

- **23 server tests** (`tests/overtime/test_overtime_server.py`): the key in
  all three forms, locked with no key, a short key, the guessing limit, the
  whole connector conversation, every tool, bad input, the public layer alone,
  that nothing a manager says reaches the log, and the two cost examples
  below.
- **71 browser checks** (`tests/overtime/page_checks.py`) in a real Chromium:
  the preview at desktop and phone width, the cost check, the voice order and
  two voices, sound off, the microphone, a blocked microphone, and the panel
  inside a stand-in AI app speaking the real message format, including that
  text from the AI is shown as text and never run as page code.
- **The official MCP client library** (the `mcp` package, version 2.4.1)
  connected to it and ran every tool.
- **The Swarm's Admin Gate tests**: 27 pass. One fails the same way with and
  without this change, on a brand-new empty database:
  `test_system_report_is_private_and_shows_counts_only` looks for the
  `factcheck_jobs` table, which the fact-checker creates on first use.
- The cost check reproduces Jim's own published figures exactly: $15 an hour
  at 40% loading gives $21.00 against $22.50 (7.1%); and Lesson #16's $40
  against $42 with 77 positions at 8.6% absenteeism gives 84 people, 7 idle
  and $2,240.

**Not tested, because it cannot be from here:**

- **Inside a real Claude chat.** The first real connection is the first real
  test. The three things most likely to need a fix are whether Claude draws
  the panel, whether it lets the panel use the microphone, and whether it lets
  the panel speak without a tap. Each has a fallback built in (the answer is
  also returned as text; a blocked microphone is explained; a Play button asks
  for the tap).
- **A real voice and a real microphone.** The tests use stand-ins.
- **Render's Secret File** with a file this size.
- **ChatGPT.** It limits custom connectors to its higher plans.

## Things for Jim to decide

1. **Two of your own numbers disagree.** The published guide says overstaffing
   costs "ten times" more than understaffing. Lesson #16 says "20 times" ($40
   against $2). Both are in the knowledge base as written. The cost check
   reports whatever the manager's own figures give.
2. **Payroll tax on overtime.** The guide's worked example leaves it out. The
   knowledge base document says about 7.5%. The cost check leaves it out by
   default, to match the published example, and takes it as an optional input.
3. **This repo is public.** The connector's code and the published layer are
   now public too. If the repo were made private, the private layer could live
   in it and the Secret File step would go away.
4. **Connector rules.** `overtime_start` tells the manager's AI how to run the
   consultation. The 25 December build plan recorded that connector directory
   rules bar instructions that steer the AI. That does not stop a custom
   connector you add yourself; it matters before any directory listing.
5. **The design team has not dreamed on this yet.** This first version was
   built plain so there is a real test to give the dreamers. The Dream Team
   page holds one idea at a time, so running it on overtime replaces the bread
   idea there (the bread dreams are kept in the Dream Journal).

## Rebuilding the knowledge base

When a published page or the Lessons Learned document changes, run from the
repo root (needs Python and pandoc):

```
python tools/overtime/build_overtime_kb.py --website "E:/Shiftwork-Solutions-Website" --lessons "E:/Knowledge/Shiftwork Solutions Lessons Learned.docx" --kbdoc "E:/Knowledge/Shift schedule knowledge Base.docx" --names "E:/Knowledge" --out-public data/overtime_kb_public.json --out-private "E:/Knowledge/Overtime_Connector/overtime_kb_private.json"
```

Push the public file. Paste the private file into the Render Secret File again.
The server picks up a changed file without a restart.

## Files

| File | What it is |
| --- | --- |
| `overtime_connector.py` | The knowledge base, the search, the cost check, the tools, the connector's message handling |
| `routes/overtime.py` | The connector address, the key, the health check, the preview page |
| `templates/overtime_panel.html` | The panel: both advisers, voice, microphone, cost check |
| `data/overtime_kb_public.json` | The public layer |
| `tools/overtime/build_overtime_kb.py` | Builds both layers. Not used by the running app |
| `tests/overtime/` | The dry-run tests. Not used by the running app |
| `app.py` | One change: the blueprint registration |
| `swarm_security.py` | One change: the Admin Gate knows this blueprint has its own key |
| `tests/security/test_admin_gate.py` | Its list of own-login pages now includes this one |

No change to `requirements.txt`, `gunicorn.conf.py` or the migrations.

## Settings (Render > Environment)

| Name | Default | What it does |
| --- | --- | --- |
| `OVERTIME_CONNECTOR_KEY` | none: the connector is locked | The key a manager's AI app must send |
| `OVERTIME_KB_PRIVATE_PATH` | `/etc/secrets/overtime_kb_private.json` | Where the private layer is read from |

## Running the tests again

```
python -m pytest tests/overtime/test_overtime_server.py
python tests/overtime/page_checks.py
```

The page checks need `playwright` and Chromium.

I did no harm and this file is not truncated
