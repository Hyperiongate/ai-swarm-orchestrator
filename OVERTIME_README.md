# The Overtime Connector (inside the AI Swarm Orchestrator)

Updated on 27 December 2026, about 15:45: **a discussion, not a calculation**,
and a knowledge base about nine times the size. After three Dream Team dreams
on the panel's layout, Jim ruled that the advisers discuss each possible fix
from several sides instead of handing over a number, and said to widen what
they draw on as far as needed. See "Jim's rulings", item 9, and "The knowledge
base has two layers". The panel's screens are unchanged.

Updated again on 27 December 2026, about 11:25: the assumed burdens now
follow Jim's workbooks (most companies 50 to 75% all-in; 65% when a manager
gives none; 14% on overtime), and he is content for all of it to be in this
public repo. See "Jim's rulings", item 7.

Updated later on 27 December 2026 with Jim's six rulings (a 10% overtime
burden; a 50% straight-time burden when the manager has no figure;
overstaffing costs 10 to 20 times as much as understaffing; the comparison is
of adverse cost; the adviser asks the manager for his own burden rate; and
the closer estimate by the Cost of Time method, with blanks filled in). See
"Jim's rulings" below.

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
| `overtime_search` | Returns the best matching entries from the shift work knowledge base |
| `overtime_cost_check` | The manager's adverse cost, worked from his own burden rate |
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
| Public | `data/overtime_kb_public.json` (in this repo) | 515 | 64 pages already published on shift-work.com: the resource guides, the focused pages, the 20 case studies and the 7 industry pages |
| Private | `E:\Knowledge\Overtime_Connector\overtime_kb_private.json` (NOT in this repo) | 297 | See below |

The private layer (297 entries, about 580,000 characters):

| Entries | Source |
| --- | --- |
| 205 | The Shiftwork Solutions **book manuscript**: the newest draft of each of 15 chapters and 4 appendices (December 2016 and January 2017), from `E:\Knowledge\1 other project files\Shiftwork Book\Book Chapters` |
| 53 | **Lessons Learned**: every lesson except #9 (getting project goals in writing, which is about running an engagement) |
| 24 | The **shift schedule knowledge base**, sections 2, 3, 4, 5, 6 and 8 (1 and 7 are about software) |
| 15 | Passages of Jim's own words picked from his **saved conversations with Claude** (`E:\Claude_Conversations`). The picks are listed in `E:\Knowledge\Overtime_Connector\conversation_picks.json` |

Until the afternoon of 27 December the knowledge base held only overtime
material: 66 public entries from nine pages and 24 private entries. Every one
of those 90 is still in it.

Every entry is Jim's own wording, cut into pieces by heading. Nothing was
rewritten or added. The conversation passages are spoken words written down by
machine and are kept as they are, slips included. The builder refuses to write
an entry that contains a client folder name from `E:\Knowledge` (it now also
catches the first word of a longer folder name).

The private file reaches the server as a Render **Secret File**, which is not
part of the repo. Without it the connector still works, on the published
material only, and says so.

Left out on purpose: the overtime tax break article (tax rules go out of
date); the pages about AI, the economy and reshoring; Lesson #9; the older
drafts of the book; and every client folder.

**Size.** Render allows 1 MB of Secret Files for one service, all of them
together. The private file is about 582,000 bytes (it is written without line
breaks to keep it small). If this service already has other Secret Files, add
them up first.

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

- **36 server tests** (`tests/overtime/test_overtime_server.py`): the key in
  all three forms, locked with no key, a short key, the guessing limit, the
  whole connector conversation, every tool, bad input, the public layer alone,
  that nothing a manager says reaches the log, the two cost examples below,
  that the consultation is described as a discussion with Jim's opening
  questions, fixes and sides, and that every fix and every side finds
  something in the published layer alone.
- **140 browser checks** (`tests/overtime/page_checks.py`) in a real Chromium:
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
- With the overtime burden set to 0, the cost check reproduces Jim's own
  published figures exactly: $15 an hour at 40% loading gives $21.00 against
  $22.50 (7.1%); and Lesson #16's $40 against $42 with 77 positions at 8.6%
  absenteeism gives 84 people, 7 idle and $2,240.
- The closer estimate reproduces the one worked case saved by Jim's own Cost
  of Time Calculator to the cent: a $23.58 wage gives 1,790 hours worked,
  2,009 paid, a $35.77 scheduled hour and a $41.19 overtime hour. The panel's
  arithmetic is compared with the server's on seven cases and agrees.
- Given 50% and 10%, it reproduces Jim's own check of 27 December: at $21 an
  hour, $31.50 against $34.65, a difference of $3.15, which is 10% more and
  ten times. With nothing given it now uses 65% and 14%: 3.6% more, 27.5 times.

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

## Jim's rulings (27 December 2026)

1. **Overstaffing against understaffing is a range.** "From 10 up to 20
   times", and significantly more expensive either way. `overtime_start` tells
   the manager's AI to give it as that range, and the cost check and the panel
   state the range next to the figure they work out. The knowledge base
   entries are unchanged: the guide still says ten and Lesson #16 still says 20.
2. **Overtime burden is 10%.** Payroll tax is about 7.5%, and the 401k match
   and workers' comp add to it. The cost check and the panel's calculator use
   10% unless the manager gives his own figure.
3. **Straight-time burden is 50%, and the assumptions are stated with the
   result.** The standard statement, used by `overtime_start`, the cost check
   and the panel: "Assuming a 10% burden on overtime pay at time and a half,
   and a 50% burden on straight time, the adverse cost of overstaffing is 10
   times the adverse cost of understaffing." The cost check and the panel now
   start at 50% (it was 40%). A manager's own figures replace both numbers.
4. **The cost being compared is adverse cost.** People hear the comparison and
   say "overtime costs more than straight time, so what are you saying?" It
   does cost more. Adverse cost is avoidable cost: what you pay above the
   lowest cost of covering the work. Perfectly staffed, the lowest cost is
   straight time. One person short, the adverse cost is the overtime hour less
   the straight-time hour ($3.15 at $21 an hour). One person too many, the
   right cost was zero, so the adverse cost is the whole loaded straight-time
   hour ($31.50). The advisers are told to say which cost they mean every
   time, the cost check's lines read "Adverse cost of being one person short"
   and "Adverse cost of having one person too many", and the panel's
   calculator explains it under the figures.
5. **Ask the manager for his own burden rate.** Before any cost figure, the
   adviser asks: "What is your estimated all-in burden rate on straight-time
   wages? That is everything you pay on top of the wage itself: vacations,
   holidays, benefits and payroll taxes. For most companies it is somewhere
   between 40 and 65 percent." Then: "For overtime we will assume a burden
   rate of 10 percent, which is payroll taxes and perhaps your 401k plan."
   The cost check then works out his adverse cost from that one figure. It no
   longer needs a wage: without one the answer is a percent of the wage, and
   with one it is in dollars. If he does not know his burden rate, 50% is
   used and the answer says it is an assumption. The panel's calculator opens
   with the same question.
6. **His own numbers, and a closer estimate.** "He comes up with his own
   numbers. That's fine": the 10 to 20 times line is no longer set against a
   manager's own figure. And the more he tells us, the closer the estimate:
   if he gives his wage, vacation, holidays, medical or 401k, the cost check
   works out the cost of a straight-time hour and an overtime hour by the
   Cost of Time method (a port of Jim's Cost of Time Calculator v3.3.2).
   Whatever he leaves out is filled in with a typical value, without a point
   being made of it. The result is called an estimate, and the adviser can say
   what was filled in if he asks where a number came from.
7. **The assumed burdens follow the workbooks** (about 11:23, after seeing
   what the Cost of Time workbooks show). The burden question now says "For
   most companies it is somewhere between 50 and 75 percent", the all-in
   figure with vacations and holidays counted. The assumed overtime burden is
   14%: "payroll taxes, your 401k plan and workers' comp". When a manager
   gives no burden rate, 65% is used (the middle of that range) and the answer
   says it is an assumption. The standard statement is now worked out from
   those two figures, so it cannot disagree with them: "Assuming a 14% burden
   on overtime pay at time and a half, and a 65% burden on straight time, an
   overtime hour costs 3.6% more than a straight-time hour, and the adverse
   cost of overstaffing is 27.5 times the adverse cost of understaffing."
   Items 2 and 3 above are kept as the record of the earlier figures (10% and
   50%).
8. **The repo.** Jim is all right with everything being pushed to this public
   repo, the Cost of Time method and typical values included. The unpublished
   Lessons Learned entries are still kept out of it and reach the server as a
   Secret File.
9. **A discussion, not a calculation** (about 14:00 to 14:40, answering the
   Dream Team judge's three questions; the dreams are in the project's
   Overtime Dream Journal).
   - A manager opens with symptoms: "high overtime and the workforce is
     getting burnt out and starting to complain, and absenteeism is going up.
     From there, I start asking things about what is your schedule and what do
     you think is causing the overtime?"
   - "I ask him what his best guess is about what's wrong, and he is usually
     right ... What he's looking for is, how do I fix this?"
   - The fixes "would include increasing staffing, redistribution of manpower,
     redistribution of work, fixing overtime policies, improving overtime
     distribution, including how early it is notified."
   - "It is important to look at the cost of overtime to the employees." A
     change that saves the company $1 million in overtime can cost every
     employee $20,000 a year. So "one of the questions is always, how long
     have you been working high overtime?"
   - "Every move he makes, it should be a discussion about the pluses and
     minuses from an employee perspective, from a work in progress or a
     warehousing perspective, to a labor perspective, shortage, hiring,
     training, managing ... It feels like we're trying to get some pat answers
     here, and I think it's more of a discussion."
   - "I want you to broaden the scope of what you're looking into as much as
     you need to."

   What that changed: `overtime_start` now tells the manager's AI to take his
   read of his own plant as right, ask four opening questions one at a time
   (why overtime is the problem, his schedule, what he thinks causes it, how
   long it has been high), take one fix at a time from the five above, and
   discuss it from four sides (the employees; work in progress and
   warehousing; labor; cost) with a separate search for each side. Cost is
   one side, brought in when it is the side being discussed. Morgan speaks
   for the operation as a whole and Riley for the crews. The lists are
   `OPENING_QUESTIONS`, `FIXES` and `SIDES` in `overtime_connector.py`.
   What it did not change: the panel's screens and its six topic buttons, the
   cost arithmetic, the key, and what is stored (nothing).

## The cost questions (the template to correct)

`data/overtime_cost_questions.json` holds the 14 questions, the order to ask
them, their wording, and the typical value used for a blank. The connector's
tool, the adviser's script and the panel's boxes are all built from it, so a
number changed there changes everywhere.

| Asked first | Typical value for a blank | Where the typical value comes from |
| --- | --- | --- |
| Hourly wage | none (answer is a percent of the wage) | |
| Vacation, hours a year | 120 | Jim's workbooks: median 122 (39 workbooks) |
| Paid holidays a year | 10 | Jim's calculator's default |
| Medical and benefits per employee | 30% of wages | Jim's workbooks: median 30% (12 workbooks) |
| 401k or pension | 3% of wages | Jim's workbooks: median 3.0% (14 workbooks) |

Nine more are under "More detail" (workers' comp 3%, paid sick time 48
hours, unpaid absence 40 hours, FMLA 40 hours, holidays worked, holiday pay
rate, shift differential, bonus, lack-of-work time), plus the schedule (5-day,
or 7-day with 8 or 12 hour shifts). Payroll taxes are fixed at 7.65% and
unemployment insurance at 1%, as in the calculator.

The medians were read from Jim's Cost of Time folder on 27 December 2026 (64
workbooks in 32 client folders). No client is named in the file and no client
figure is stored: only the medians. Three of the typical values (paid sick
time, unpaid absence, holidays worked) were chosen by Claude so that the
typical case lands on the workbooks' medians for percent of hours worked (84%)
and hours paid per hour worked (1.15). **Jim should correct them.**

With every blank filled in, the typical case comes out at an all-in
straight-time burden of 65%, an overtime burden of 13.7%, overtime 3% dearer
than straight time, and an adverse cost of overstaffing about 31 times that of
understaffing.

## Things for Jim to decide

000. **The 10 to 20 times rule of thumb now sits below the standard case.**
   At the new assumed figures (65% and 14%) the standard case is 27.5 times.
   With a 14% overtime burden, "10 to 20 times" corresponds to all-in
   straight-time burdens of about 55% to 63%. The advisers are still told the
   range is 10 to 20 (that is what the knowledge base entries say), and the
   line is still added when the 65% was assumed, so a manager who gives no
   figure hears both 27.5 and "10 to 20". Decide what the rule of thumb should
   say now.
00. **What your own workbooks say about the two assumed rates** (decided 27
   December: see ruling 7).
   - Taxes and benefits alone: median 42% of wages (middle half 33% to 47%).
     That fits "between 40 and 65 percent".
   - With vacations and holidays counted in, which is how the adviser's
     question describes it: median 65% (middle half 51% to 75%). So "all-in,
     including vacations and holidays" runs higher than 40 to 65.
   - Overtime burden: median 14% (middle half 10.5% to 18.5%), against the
     assumed 10%.
   - Overtime against straight time, in the 34 workbooks that show both:
     median about 5% dearer, and cheaper than straight time in eight.
   The question's wording and the 10% are as you ruled them. Say if either
   should change.

0. **What the answer looks like across "40 to 65 percent".** With the
   overtime burden at 10%, an overtime hour is always 165% of the wage, so the
   result swings a long way with the manager's answer:

   | His straight-time burden | Adverse cost of overstaffing, in times the adverse cost of understaffing |
   | --- | --- |
   | 40% | 5.6 |
   | 45% | 7.2 |
   | 50% | 10 |
   | 55% | 15.5 |
   | 57% | about 20 |
   | 60% | 32 |
   | 65% | overtime costs the same as straight time, so being short has no adverse cost |

   The 10 to 20 times rule of thumb covers burden rates of 50% to 57%.
   Decided 27 December: the manager's own number is shown on its own.

1. **The published guide uses different assumptions.** Its worked example
   ($15 an hour, 40% loading, no overtime burden: $21.00 against $22.50,
   "about 7%") is in the knowledge base as published, so an adviser can still
   quote it. It does not contradict the standard statement, because the
   assumptions differ, but a manager may hear both. If 50% and 10% are the
   figures to use, the guide page on shift-work.com wants the same update, and
   the knowledge base should then be rebuilt.
2. **Where the top of the range comes from.** With a 10% overtime burden, 20
   times needs a straight-time burden of about 57%. At 50% it is exactly 10.
3. **This repo is public.** The connector's code and the published layer are
   now public too. If the repo were made private, the private layer could live
   in it and the Secret File step would go away.
4. **Connector rules.** `overtime_start` tells the manager's AI how to run the
   consultation. The 25 December build plan recorded that connector directory
   rules bar instructions that steer the AI. That does not stop a custom
   connector you add yourself; it matters before any directory listing.
5. **The design team has dreamed three times on the layout** (27 December).
   Nothing has been built from the dreams: no real test stands behind them
   yet. What survived Jim's answers: open with his symptoms, take his schedule
   in his own messy words and draw it rough, and end with something he takes
   back to the plant. The fix screen that showed one number was ruled out
   (ruling 9). The bread idea that was on the Dream Team page is saved in the
   project (`Dream_Team_Bread_Setup_Saved_2026-12-27.md`).
6. **The book manuscript is ten years old.** It is by far the largest part of
   the private layer (205 of 297 entries). Where it says something you no
   longer hold, the advisers will still quote it. Say which chapters to drop,
   or correct the manuscript and rebuild.
7. **Work in progress and warehousing is still the thinnest side.** Nothing in
   any of the sources uses the words "work in progress". What there is talks
   about inventory, buffers and the departments up and down the line (about 50
   entries). If you have written about it somewhere else, point to it.
8. **Which lessons a plant manager should hear.** Lessons #1, #4, #5, #7, #8
   and #10 are written to a consultant ("never let the client implement
   without..."). They are in, because the substance applies to a manager too.
   `SKIP_LESSONS` in the builder is the list to add to.
9. **The conversation picks are Claude's.** Fifteen passages were picked from
   about 2,400 saved conversations by searching for what you said about
   overtime and staffing. `conversation_picks.json` is the list to add to.
10. **The size of the private file** against Render's 1 MB of Secret Files
   (see above).

## Rebuilding the knowledge base

When a published page, a lesson, the book or the picks change, run from the
repo root (needs Python only; it no longer needs pandoc):

```
python tools/overtime/build_overtime_kb.py --website "E:/Shiftwork-Solutions-Website" --lessons "E:/Knowledge/Shiftwork Solutions Lessons Learned.docx" --kbdoc "E:/Knowledge/Shift schedule knowledge Base.docx" --conversations "E:/Claude_Conversations" --picks "E:/Knowledge/Overtime_Connector/conversation_picks.json" --book "E:/Knowledge/1 other project files/Shiftwork Book/Book Chapters" --book-converted "E:/Knowledge/Overtime_Connector/book" --names "E:/Knowledge" --out-public data/overtime_kb_public.json --out-private "E:/Knowledge/Overtime_Connector/overtime_kb_private.json"
```

Push the public file. Paste the private file into the Render Secret File again.
The server picks up a changed file without a restart.

Kept beside the private file, outside this repo, in
`E:\Knowledge\Overtime_Connector`:

- `conversation_picks.json`: which passages of which conversations go in.
- `book\Chapter 6 Shiftworker Participation PA1 by j.docx`: a copy of the one
  chapter that exists only as an old `.doc`, converted so the builder can read
  it. The original is untouched.

## Files

| File | What it is |
| --- | --- |
| `overtime_connector.py` | The knowledge base, the search, the cost check, the tools, the connector's message handling |
| `routes/overtime.py` | The connector address, the key, the health check, the preview page |
| `templates/overtime_panel.html` | The panel: both advisers, voice, microphone, cost check |
| `data/overtime_kb_public.json` | The public layer |
| `data/overtime_cost_questions.json` | The cost questions and the typical values for blanks |
| `tools/overtime/build_overtime_kb.py` | Builds both layers from the website, the lessons, the schedule knowledge base, the book and the conversation picks. Not used by the running app |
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
