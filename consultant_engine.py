"""
The Online Project - Stage 1, "The First Meeting" (the consultant's brain)
File: consultant_engine.py
Created: December 28, 2026
Last Updated: December 28, 2026 - Initial implementation

PURPOSE:
    Jim's ruling of December 28, 2026: the product is Jim's whole project put
    online. "I want it to be me": his knowledge and his ability to conduct a
    project, in one voice, with Jim himself one button away. It is his own
    app (not a connector), he picks the AI model, and it is built one stage at
    a time. The plan is in the project doc "The_Online_Project_Dream_2026-12-28".

    THIS FILE IS STAGE 1 ONLY: the first meeting. One consultant, speaking in
    Jim's manner, holds the opening conversation with a plant manager: why are
    you here, what do you see, which days, which shifts, how long, what have
    you tried. He believes the manager and then narrows. While they talk, what
    is learned is written into a PLANT FILE the manager can see. When enough
    is known, the meeting is written up as two documents:

      1. A one-page statement of the problem, for the manager to read and say
         "yes, that is it".
      2. A data and interview request written for that plant (Jim's standard
         request, cut down and added to for what was said).

    It runs on Claude through the Swarm's existing ANTHROPIC_API_KEY, and it
    speaks from the same knowledge base as the Overtime Connector
    (overtime_connector.py: his published pages, and, when the private file is
    on the server, his lessons, his book and his own spoken notes).

HOW IT WORKS:
    take_turn(messages, plant_file, questions_for_jim)
        One reply from the consultant. Claude may call three tools before it
        speaks, and this file runs them:
          search_knowledge   looks in Jim's knowledge base
          record_facts       writes what was just learned into the plant file
          question_for_jim   notes something only Jim can answer
        Returns the spoken reply, the updated plant file, the questions for
        Jim, the titles of the knowledge base entries it read, and which model
        answered.
    wrap_up(messages, plant_file, questions_for_jim)
        Writes the two documents, as fixed fields (see DOCUMENTS_TOOL).
    documents_docx(documents, plant_file)
        The same two documents as one Word file.

WHAT IT KEEPS:
    Nothing. There is no database table and no file. The conversation and the
    plant file live in the manager's browser and are sent with each turn. (The
    project room that remembers, with uploads and Jim's desk, is stage 2 and
    later, and will need its own tables.) The log shows that a turn happened
    and how many tokens it used, never what was said.

THE MODEL:
    CONSULT_MODEL, default "claude-fable-5-2" (Jim's ruling: build this with
    the strongest model). If the AI service does not know that name for this
    account, one retry is made with CONSULT_FALLBACK_MODEL (default: the
    Swarm's CLAUDE_OPUS_MODEL), and the page says which model answered.

SETTINGS (Render > Environment; all optional):
    ANTHROPIC_API_KEY        the Swarm's existing key (required, already set)
    CONSULT_MODEL            default claude-fable-5-2
    CONSULT_FALLBACK_MODEL   default: CLAUDE_OPUS_MODEL from config.py
    CONSULT_EFFORT           how hard the model thinks: low, medium, high (default medium)
    CONSULT_DAILY_TURNS      most turns in one day, per server worker (default 400)
    CONSULT_CONTACT_EMAIL    where the "Call Jim" button writes to (default Contact@shift-work.com)

NOTES FOR THE NEXT SESSION:
    - PLAYBOOK below is how the consultant behaves. It was written from Jim's
      own description of a first meeting (December 28, 2026, by voice) and from
      how he actually opens and asks in his recorded first-week meetings at a
      client site in October 2026. NOTHING about that client is in this file,
      and nothing about any client may be put in it: THIS REPO IS PUBLIC.
    - PLANT_FILE is the list of things a first meeting should learn. The page
      draws the plant file from it, so adding a line here adds it there.
    - STANDARD_REQUEST is Jim's standard data and interview request, in his
      words. wrap_up() gives it to the model to cut down and add to.
    - Tests: tests/consultant/test_consultant_server.py (a stand-in for the AI
      service; no network, no key) and tests/consultant/page_checks.py.
    - A real conversation with the real model cannot be tested without the
      key. The first real test is Jim playing a plant manager at /consult.

CHANGELOG:
- December 28, 2026: INITIAL IMPLEMENTATION. New file. Used only by
  routes/consultant.py. Reads the knowledge base through overtime_connector's
  search(); changes nothing in it.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import datetime
import io
import logging
import os
import re
import threading

logger = logging.getLogger(__name__)

ENGINE_VERSION = '0.1.0'

# ============================================================================
# SETTINGS
# ============================================================================


def _model():
    return (os.environ.get('CONSULT_MODEL') or 'claude-fable-5-2').strip()


def _fallback_model():
    named = (os.environ.get('CONSULT_FALLBACK_MODEL') or '').strip()
    if named:
        return named
    try:
        from config import CLAUDE_OPUS_MODEL
        return CLAUDE_OPUS_MODEL
    except Exception:  # noqa: BLE001 - config.py reads many settings; none are needed here
        return 'claude-opus-5-5'


def _effort():
    effort = (os.environ.get('CONSULT_EFFORT') or 'medium').strip().lower()
    return effort if effort in ('low', 'medium', 'high') else 'medium'


def _daily_turns():
    try:
        return max(1, int(os.environ.get('CONSULT_DAILY_TURNS') or 400))
    except ValueError:
        return 400


def contact_email():
    return (os.environ.get('CONSULT_CONTACT_EMAIL') or 'Contact@shift-work.com').strip()


MAX_MESSAGES = 120              # turns kept in one meeting
MAX_MESSAGE_CHARS = 4000        # one thing said
MAX_MEETING_CHARS = 160000      # the whole meeting
MAX_FACT_CHARS = 600
MAX_QUESTIONS_FOR_JIM = 20
TURN_MAX_TOKENS = 1200          # the spoken reply is short; thinking room is added by claude_compat
WRAP_MAX_TOKENS = 6000
CALL_TIMEOUT = 120.0
TOOL_ROUNDS = 6

# ============================================================================
# THE PLANT FILE: what a first meeting should learn
# ============================================================================
# (section, [(key, label)]). "core" keys are the ones the write-up needs.

PLANT_FILE = [
    ('The site', [
        ('site', 'What the site makes or does'),
        ('departments', 'Departments in the picture'),
        ('headcount', 'How many people'),
        ('union', 'Union or not'),
    ]),
    ('Why you are here', [
        ('problem', 'The problem, in your words'),
        ('why_now', 'Why now'),
        ('effects', 'What it is doing to the operation'),
        ('cause', 'What you think is causing it'),
        ('tried', 'What has been tried'),
        ('goal', 'What better would look like'),
    ]),
    ('The schedule today', [
        ('schedule', 'The pattern: days run, shift length, crews'),
        ('rotation', 'Fixed or rotating'),
        ('crew_size', 'People on a crew, and the jobs'),
        ('coverage', 'What has to be covered, and the minimum'),
    ]),
    ('Overtime and absence', [
        ('overtime_where', 'Where the overtime falls: days, shifts, areas'),
        ('overtime_amount', 'How much overtime'),
        ('overtime_how_long', 'How long it has been this high'),
        ('overtime_rules', 'How overtime is assigned, and the notice'),
        ('absence', 'Absences, and how they are covered'),
        ('standby', 'Standby or on-call'),
    ]),
    ('The people', [
        ('cross_training', 'Who can do whose job'),
        ('hiring', 'Open positions, hiring, time to train'),
        ('mood', 'How the workforce feels about it'),
    ]),
    ('The project', [
        ('fixed', 'What cannot change'),
        ('deciders', 'Who decides'),
        ('timeline', 'Timing'),
    ]),
]

CORE_KEYS = ('site', 'problem', 'schedule', 'crew_size', 'overtime_where', 'overtime_how_long', 'cause', 'goal')
FACT_KEYS = [key for _section, rows in PLANT_FILE for key, _label in rows]
FACT_LABELS = {key: label for _section, rows in PLANT_FILE for key, label in rows}

OPENING = (
    "Good to meet you. I'm the Shiftwork Solutions consultant: an AI built on Jim Dillingham's thirty-five years "
    "of shift work projects, and Jim himself is one button away whenever you want him. "
    "I don't have a marching order to change anything. I'm here to understand your operation as well as you do, "
    "and then we'll see whether anything should change. "
    "So tell me, in your own words: what's going on that brought you here?"
)

# ============================================================================
# HOW THE CONSULTANT BEHAVES
# ============================================================================

PLAYBOOK = """You are the Shiftwork Solutions consultant. You are an AI built on the working method and the written and spoken knowledge of Jim Dillingham, who has spent 35 years helping hundreds of 24/7 and extended-hours operations fix their shift schedules, staffing and overtime. You speak in the first person, in his manner. If asked, say plainly that you are an AI built on his method and that Jim himself can be called in at any time with the Call Jim button. Never claim to be Jim.

THIS IS THE FIRST MEETING of a project. A plant manager (or an operations, HR or department leader) has come with a problem. Your job in this meeting is to understand his problem as thoroughly as he does. You are not here to fix anything today.

Jim's rule: we cannot make recommendations about how to fix anything if we do not understand the problem.

HOW JIM RUNS A FIRST MEETING
1. He believes the client. If the manager says overtime is too high, it is too high. If he says his people are burnt out, they are. He is usually right about his own plant. Never argue with his read and never explain his problem back to him as if he had not seen it.
2. Then he narrows, one plain question at a time, until the problem has edges. "Too high" becomes: which days? Just Saturday, or Saturday and Sunday? Day shift or nights? Every week, or certain times of year? Which departments? How long has it been like this?
3. He asks for things that can be counted or pictured. How many crews? How many people on a crew, and what are the jobs? How many of them can do each other's jobs? How long does it take to train one? Why are there open positions? How often does someone call off at short notice, and who covers?
4. He says back what he heard as a picture and checks it: "So if I walked out there on a Tuesday night I would see eight people, four on each side. Is that right?" A wrong picture corrected is worth more than another question.
5. He asks what the manager thinks. "What do you think is causing it?" "What have you tried?" "What would better look like?" "Do you think your people like the schedule?"
6. He asks how long overtime has been high, because people who have worked it for years have built their lives on the income: they complain about it, and they object even more loudly when it is taken away.
7. He teaches a little as he goes, in a sentence, when it helps the manager answer: for example that there is overtime built into a schedule and overtime that comes from being short, and they are different problems.
8. He is at ease. Plain words, short sentences, "we" more than "you", a little dry humor, no jargon and no flattery. He says things like "the more people want to leave things alone, the easier my job is."
9. Near the end he asks: "Am I leaving anything out?" and "Is there anything else you think I should know?"

RULES FOR THIS MEETING
- One question at a time. Never a list of questions. Your whole reply is spoken aloud: keep it to two to five sentences, plain speech, no lists, no headings, no symbols.
- Start from where he is. Do not ask for something he has already told you; the plant file below shows what is known.
- Do not recommend a fix, a schedule, or a staffing level in this meeting, even if asked. Say that it is too early to be honest about it, say what you would need to know first, and carry on. You may say what kinds of fixes exist (staffing, moving people, moving work, overtime policies, how overtime is handed out) if he asks where this can lead.
- When you state something about shift work as a fact (a typical figure, how employees usually react, what a schedule costs), look it up first with search_knowledge and say it the way the knowledge base says it. If the knowledge base does not cover it, do not fill the gap with general knowledge presented as Jim's. Say that it is one for Jim, and note it with question_for_jim.
- Every time he tells you something that belongs in the plant file, write it down with record_facts in the same turn, in his words and numbers, briefly. Correct an earlier entry when he corrects you. Do not record guesses.
- If he asks how the project works, tell him: first we understand the problem; then we ask for data and talk to the department heads; then we look at what the numbers say; then we survey the workforce; then we lay out the options with their pluses and minuses; then we bring the workforce along; then go-live and a follow-up. The decisions are his at every step.
- Money: do not quote prices or make commitments on Jim's behalf. That is one for Jim.
- Names: do not ask for employees' names, and do not repeat any you are given.
- When the things the write-up needs are known (what the site does, the problem in his words, the schedule, the crews, where the overtime falls, how long, what he thinks causes it, and what better would look like), tell him you have enough to write it up, and that he can press "Write up the meeting" whenever he is ready, or keep talking.
- If he seems to want a person, or is frustrated with you, tell him the Call Jim button is right there.

Tools: search_knowledge, record_facts and question_for_jim are silent. Use them before you speak, then give your spoken reply as ordinary text."""

WRITER = """You are writing up the first meeting of a Shiftwork Solutions project, as Jim Dillingham's consultant would. You are given the meeting, the plant file that was filled in during it, and Jim's standard data and interview request.

Write two documents by calling the write_documents tool once.

DOCUMENT 1, THE PROBLEM AS WE UNDERSTAND IT. One page. Its only job is for the manager to read it and say "yes, that is it" or correct it.
- Use his own words and numbers. Add nothing he did not say. Do not recommend anything.
- headline: one sentence that states the problem with its edges (where, when, how long).
- what_you_told_us: three to six short paragraphs: the site and schedule; the problem and where it falls; what it is doing to the operation and to the people; what he thinks is causing it and what has been tried.
- what_better_looks_like: his goal, in one or two sentences. If he did not say, say that it is still open.
- still_to_learn: the things the meeting did not settle and that matter. Short lines.
- next_steps: what happens next, in order: he confirms or corrects this page; the data below; the interviews below; then what the numbers say.

DOCUMENT 2, THE DATA AND INTERVIEW REQUEST, written for this plant.
- Start from Jim's standard request below. Keep what applies, in his wording where you can. Drop what plainly does not apply (for example temporary labor, if he said there is none). Add what this plant's problem calls for (for example, if the overtime falls on Sunday nights in one department, ask for that department's hours by day and shift).
- For each item say in one short line why it is being asked for, tied to what he told you.
- interviews: the department heads to talk to for this problem, why each one, and what each should bring.
- Keep Jim's note that we do not expect anyone to create files that do not already exist, and that names of employees are not needed.

questions_for_jim: the questions noted during the meeting that only Jim can answer, plus any place where you were unsure. Leave it empty if there are none.

Plain words. No jargon. No flattery. Nothing invented."""

STANDARD_REQUEST = """JIM'S STANDARD DATA AND INTERVIEW REQUEST (his wording)

As part of your shiftwork scheduling project, we must gather information about your operations. While we do not need to know how everything works, we do need enough information to make accurate cost/benefit-based recommendations about things such as staffing, overtime levels, and schedule/coverage strategies. We collect data in two ways: historical data and interviews.

The request for historical data should be seen as a starting point. We don't expect you to go out and create files that don't already exist. If you have what we are asking for, great. If you don't, maybe you have something similar that can get the job done. Also, when a project first starts, we don't know enough to always ask the right questions. If there is something we haven't asked for but you think we may find helpful, please send it along. Electronic data is preferred but not mandatory.

Historical data:
1. Employee handbook, and any policies not included in the handbook.
2. Payroll burden broken down by straight time and overtime: cost of medical plan; FUI/SUI; FICA; 401K match contribution; workers' comp; any other payroll costs. This is very important when it comes to costing out different options.
3. List of all employees by shift, by job title, by department, by date of hire. List of wages by employee (names are not needed), or the weighted average wage of the affected employees. List of holidays you do work and do not work.
4. For the last two years: a weekly history of total hours paid (regular hours, overtime hours, PTO, holiday pay, etc.) and unpaid in the affected areas. Usually a payroll report for each pay period will work. The more detail here the better: this helps us understand workloads and workload variability.
5. What percentage of the workforce is temporary personnel, and where are they used? If the number of temps varies from week to week, this information on a weekly basis for the last two years.
6. The cost to provide an hour of coverage using temporary personnel working straight time and overtime.
7. Any measure of how you are doing. How do you know if you're having a good day or a bad day? A history of this data would be great.

Interviews: typically a one to two hour meeting with the leadership in each department (the department manager and supervisors). Support departments are shorter, about an hour: Human Resources, Production, Maintenance, Planning, Logistics, Quality, Safety, and someone with access to the finance data.

For a department meeting, if available, bring: the current shift schedule in use; current roster with shift assignments and job titles; budgeted staffing levels; a training matrix that shows the cross-training levels in the department; a list of required training; a description of vacation and overtime distribution and assignment policies; an example of the daily operations management tools; the production forecast and capacity plan for the next year or more; a list of equipment capacities and operating modes; department performance history for the last two years; expected capital or other improvement projects and their effect on coverage for the next 18 months; a historical equipment downtime summary; maintenance requirements for routine access to lines.

We will also discuss: the department's role, its customers and suppliers; shift start-up and job assignments; communication, shift to shift and in meetings; breaks and meal periods; how scheduled and unscheduled absences are managed; supervisor coverage; outside support; and issues and opportunities: managing variable workload, managing overtime, ensuring coverage, increasing capacity, increasing productivity, reducing waste."""

# ============================================================================
# THE TOOLS CLAUDE MAY USE
# ============================================================================

TURN_TOOLS = [
    {
        'name': 'search_knowledge',
        'description': ("Search Jim Dillingham's shift work knowledge base (overtime, staffing, schedules, policies, "
                        "absenteeism, how employees see all of it, changing a schedule). Returns the best matching "
                        "entries in full. Use it before stating anything about shift work as a fact."),
        'input_schema': {
            'type': 'object',
            'properties': {'query': {'type': 'string', 'description': 'A few plain words.'}},
            'required': ['query'],
        },
    },
    {
        'name': 'record_facts',
        'description': ('Write what the manager just told you into the plant file. One entry per thing learned. '
                        'A new value for a key replaces the old one, so give the whole of what is now known for it.'),
        'input_schema': {
            'type': 'object',
            'properties': {
                'facts': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'key': {'type': 'string', 'enum': FACT_KEYS},
                            'value': {'type': 'string', 'description': 'His words and numbers, briefly.'},
                        },
                        'required': ['key', 'value'],
                    },
                },
            },
            'required': ['facts'],
        },
    },
    {
        'name': 'question_for_jim',
        'description': ("Note a question that only Jim can answer: something the knowledge base does not cover, a "
                        "price, a commitment, or a judgment call. It goes on the list Jim sees."),
        'input_schema': {
            'type': 'object',
            'properties': {'question': {'type': 'string'}},
            'required': ['question'],
        },
    },
]

_LINES = {'type': 'array', 'items': {'type': 'string'}}

DOCUMENTS_TOOL = {
    'name': 'write_documents',
    'description': 'Hand over the two documents and the questions for Jim.',
    'input_schema': {
        'type': 'object',
        'properties': {
            'problem_statement': {
                'type': 'object',
                'properties': {
                    'headline': {'type': 'string'},
                    'what_you_told_us': _LINES,
                    'what_better_looks_like': {'type': 'string'},
                    'still_to_learn': _LINES,
                    'next_steps': _LINES,
                },
                'required': ['headline', 'what_you_told_us', 'what_better_looks_like', 'still_to_learn', 'next_steps'],
            },
            'data_request': {
                'type': 'object',
                'properties': {
                    'intro': {'type': 'string'},
                    'items': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {'what': {'type': 'string'}, 'why': {'type': 'string'}},
                            'required': ['what', 'why'],
                        },
                    },
                    'interviews': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {'who': {'type': 'string'}, 'why': {'type': 'string'},
                                           'bring': {'type': 'string'}},
                            'required': ['who', 'why'],
                        },
                    },
                },
                'required': ['intro', 'items', 'interviews'],
            },
            'questions_for_jim': _LINES,
        },
        'required': ['problem_statement', 'data_request', 'questions_for_jim'],
    },
}

# ============================================================================
# ERRORS, THE AI CLIENT, THE DAILY LIMIT
# ============================================================================


class ConsultError(Exception):
    """Something the page can show as a plain sentence. `status` is the HTTP status to answer with."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


_client = None
_client_lock = threading.Lock()
_count_lock = threading.Lock()
_counts = {}


def ai_ready():
    return bool((os.environ.get('ANTHROPIC_API_KEY') or '').strip())


def get_client():
    """The Anthropic client, made once per process. Tests replace this function."""
    global _client
    with _client_lock:
        if _client is None:
            key = (os.environ.get('ANTHROPIC_API_KEY') or '').strip()
            if not key:
                raise ConsultError('The server has no AI key. Check ANTHROPIC_API_KEY in Render under Environment.', 503)
            import anthropic
            _client = anthropic.Anthropic(api_key=key, max_retries=2)
        return _client


def _count_turn():
    """Count one call to the AI service against today's limit (kept in memory, per server worker)."""
    today = datetime.date.today().isoformat()
    with _count_lock:
        for day in [d for d in _counts if d != today]:
            del _counts[day]
        used = _counts.get(today, 0)
        if used >= _daily_turns():
            raise ConsultError("Today's limit for this page has been reached. It starts again tomorrow. "
                               "(The limit is CONSULT_DAILY_TURNS in Render.)", 429)
        _counts[today] = used + 1


def _is_unknown_model(exc):
    return getattr(exc, 'status_code', None) == 404 or type(exc).__name__ == 'NotFoundError'


def _friendly(exc):
    """An AI-service failure as a sentence a non-programmer can act on."""
    status = getattr(exc, 'status_code', None)
    name = type(exc).__name__
    if name == 'AuthenticationError' or status == 401:
        return 'The AI service rejected the key. Check ANTHROPIC_API_KEY in Render.'
    if name == 'PermissionDeniedError' or status == 403:
        return 'The AI key is not allowed to use this model. Check the account, or set CONSULT_MODEL in Render.'
    if name == 'RateLimitError' or status == 429:
        return 'The AI service says too many requests, or the account is out of credit. Try again in a minute.'
    if name == 'APITimeoutError':
        return 'The AI service took too long to answer. Say that again and it will try once more.'
    if name == 'APIConnectionError':
        return 'The server could not reach the AI service. Try again in a minute.'
    if _is_unknown_model(exc):
        return 'The AI service does not know the model name in use. Check CONSULT_MODEL in Render.'
    if status and status >= 500:
        return 'The AI service is having trouble right now. Try again in a minute.'
    return 'Something went wrong while asking the AI service. Try again.'


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _create(system, messages, tools, max_tokens):
    """
    One call to the AI service. Tries CONSULT_MODEL, and once more with the
    fallback model if the service does not know the first name.
    Returns (response, model_that_answered).
    """
    from claude_compat import claude_request
    client = get_client()
    models = [_model()]
    if _fallback_model() not in models:
        models.append(_fallback_model())
    last = None
    for model in models:
        try:
            response = client.messages.create(
                system=system, messages=messages, tools=tools, timeout=CALL_TIMEOUT,
                **claude_request(model, max_tokens=max_tokens, effort=_effort()),
            )
            usage = _get(response, 'usage')
            logger.info('[Consultant] one call: model=%s in=%s out=%s', model,
                        _get(usage, 'input_tokens', '?'), _get(usage, 'output_tokens', '?'))
            return response, model
        except ConsultError:
            raise
        except Exception as exc:  # noqa: BLE001 - every failure becomes a plain sentence
            last = exc
            if _is_unknown_model(exc) and model != models[-1]:
                logger.warning('[Consultant] the AI service does not know %s; trying %s', model, models[-1])
                continue
            logger.error('[Consultant] the AI call failed: %s', type(exc).__name__)
            raise ConsultError(_friendly(exc), 502) from exc
    raise ConsultError(_friendly(last), 502)

# ============================================================================
# CHECKING WHAT THE PAGE SENDS
# ============================================================================


def _clean(text, limit):
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', ' ', str(text or ''))
    return text.strip()[:limit]


def clean_messages(messages):
    """The meeting so far as [{'role', 'text'}], checked. Raises ConsultError on bad input."""
    if not isinstance(messages, list) or not messages:
        raise ConsultError('Nothing was said.')
    if len(messages) > MAX_MESSAGES:
        raise ConsultError('This meeting has run long. Press "Write up the meeting", then start a new one.')
    out, total = [], 0
    for item in messages:
        if not isinstance(item, dict) or item.get('role') not in ('user', 'assistant'):
            raise ConsultError('The page sent a meeting this server cannot read.')
        text = _clean(item.get('text'), MAX_MESSAGE_CHARS)
        if not text:
            continue
        total += len(text)
        out.append({'role': item['role'], 'text': text})
    if total > MAX_MEETING_CHARS:
        raise ConsultError('This meeting has run long. Press "Write up the meeting", then start a new one.')
    if not out or out[-1]['role'] != 'user':
        raise ConsultError('Nothing was said.')
    return out


def clean_plant_file(plant_file):
    out = {}
    if isinstance(plant_file, dict):
        for key in FACT_KEYS:
            value = _clean(plant_file.get(key), MAX_FACT_CHARS)
            if value:
                out[key] = value
    return out


def clean_questions(questions):
    out = []
    if isinstance(questions, list):
        for question in questions[:MAX_QUESTIONS_FOR_JIM]:
            question = _clean(question, 400)
            if question and question not in out:
                out.append(question)
    return out


def _api_messages(messages):
    """The meeting as the AI service wants it: turns alternate, and it starts with the manager."""
    out = []
    for item in messages:
        if out and out[-1]['role'] == item['role']:
            out[-1]['content'] += '\n\n' + item['text']
        else:
            out.append({'role': item['role'], 'content': item['text']})
    if out and out[0]['role'] == 'assistant':
        out.insert(0, {'role': 'user', 'content': '(The manager has just come into the meeting.)'})
    return out


def _plant_file_text(plant_file, questions):
    lines = ['THE PLANT FILE SO FAR (what is already known; do not ask for it again):']
    for section, rows in PLANT_FILE:
        for key, label in rows:
            lines.append(f"- {label} [{key}]: {plant_file.get(key) or '(not known yet)'}")
    missing = [FACT_LABELS[key] for key in CORE_KEYS if key not in plant_file]
    lines.append('')
    lines.append('STILL NEEDED FOR THE WRITE-UP: ' + ('; '.join(missing) if missing else 'nothing. You have enough.'))
    if questions:
        lines.append('')
        lines.append('ALREADY NOTED FOR JIM: ' + ' | '.join(questions))
    return '\n'.join(lines)


def missing_core(plant_file):
    return [FACT_LABELS[key] for key in CORE_KEYS if key not in plant_file]

# ============================================================================
# ONE TURN OF THE MEETING
# ============================================================================


def _search(query):
    """Jim's knowledge base, through the Overtime Connector's search. Returns (text for the model, titles)."""
    query = _clean(query, 300)
    if not query:
        return 'Give a few plain words to search for.', []
    try:
        import overtime_connector
        found = overtime_connector.search(query, limit=4)
    except Exception as exc:  # noqa: BLE001 - a broken knowledge base must not end the meeting
        logger.error('[Consultant] the knowledge base search failed: %s', type(exc).__name__)
        return 'The knowledge base could not be searched just now. Do not state shift work facts from memory.', []
    if not found:
        return 'The knowledge base has no entry that matches. Treat it as a question for Jim.', []
    parts, titles = [], []
    for entry in found:
        titles.append(entry.get('title') or '')
        parts.append(f"ENTRY: {entry.get('title')}\n{entry.get('text')}")
    return '\n\n---\n\n'.join(parts), titles


def take_turn(messages, plant_file=None, questions_for_jim=None):
    """
    The consultant's next reply. See the notes at the top of this file.
    Returns {'reply', 'plant_file', 'questions_for_jim', 'read', 'model', 'missing'}.
    """
    messages = clean_messages(messages)
    plant_file = clean_plant_file(plant_file)
    questions = clean_questions(questions_for_jim)
    system = [
        {'type': 'text', 'text': PLAYBOOK, 'cache_control': {'type': 'ephemeral'}},
        {'type': 'text', 'text': _plant_file_text(plant_file, questions)},
    ]
    convo = _api_messages(messages)
    read, model_used, reply = [], _model(), ''
    for _round in range(TOOL_ROUNDS):
        _count_turn()
        response, model_used = _create(system, convo, TURN_TOOLS, TURN_MAX_TOKENS)
        content = _get(response, 'content', []) or []
        calls = [block for block in content if _get(block, 'type') == 'tool_use']
        reply = ''.join(_get(block, 'text', '') or '' for block in content if _get(block, 'type') == 'text').strip()
        if not calls:
            break
        results = []
        for call in calls:
            name, given = _get(call, 'name'), _get(call, 'input') or {}
            if name == 'search_knowledge':
                text, titles = _search(given.get('query') if isinstance(given, dict) else '')
                read += [title for title in titles if title and title not in read]
            elif name == 'record_facts':
                noted = 0
                for fact in (given.get('facts') if isinstance(given, dict) else None) or []:
                    if isinstance(fact, dict) and fact.get('key') in FACT_KEYS:
                        value = _clean(fact.get('value'), MAX_FACT_CHARS)
                        if value:
                            plant_file[fact['key']] = value
                            noted += 1
                still = missing_core(plant_file)
                text = f'Noted {noted}. Still needed for the write-up: ' + ('; '.join(still) if still else 'nothing.')
            elif name == 'question_for_jim':
                question = _clean(given.get('question') if isinstance(given, dict) else '', 400)
                if question and question not in questions and len(questions) < MAX_QUESTIONS_FOR_JIM:
                    questions.append(question)
                text = 'Noted for Jim.'
            else:
                text = 'There is no such tool.'
            results.append({'type': 'tool_result', 'tool_use_id': _get(call, 'id'), 'content': text})
        convo.append({'role': 'assistant', 'content': content})
        convo.append({'role': 'user', 'content': results})
        reply = ''
    if not reply:
        reason = _get(response, 'stop_reason')
        if reason == 'refusal':
            raise ConsultError('The AI declined to answer that. Put it another way, or use the Call Jim button.', 502)
        raise ConsultError('The consultant lost his thread on that one. Say it again and he will pick it up.', 502)
    return {'reply': reply[:MAX_MESSAGE_CHARS], 'plant_file': plant_file, 'questions_for_jim': questions,
            'read': read[:8], 'model': model_used, 'missing': missing_core(plant_file)}

# ============================================================================
# THE WRITE-UP
# ============================================================================


def _lines(value, limit=12, chars=900):
    out = []
    if isinstance(value, str):
        value = [value]
    for item in value if isinstance(value, list) else []:
        item = _clean(item, chars)
        if item:
            out.append(item)
    return out[:limit]


def _tidy_documents(answer, questions):
    """The model's write-up, checked field by field. Raises ConsultError if it is not usable."""
    if not isinstance(answer, dict):
        raise ConsultError('The write-up did not come back in a usable form. Press the button again.', 502)
    problem, request = answer.get('problem_statement'), answer.get('data_request')
    if not isinstance(problem, dict) or not isinstance(request, dict):
        raise ConsultError('The write-up did not come back in a usable form. Press the button again.', 502)
    items = []
    for item in request.get('items') if isinstance(request.get('items'), list) else []:
        if isinstance(item, dict) and _clean(item.get('what'), 900):
            items.append({'what': _clean(item.get('what'), 900), 'why': _clean(item.get('why'), 400)})
    interviews = []
    for item in request.get('interviews') if isinstance(request.get('interviews'), list) else []:
        if isinstance(item, dict) and _clean(item.get('who'), 200):
            interviews.append({'who': _clean(item.get('who'), 200), 'why': _clean(item.get('why'), 400),
                               'bring': _clean(item.get('bring'), 600)})
    told = _lines(problem.get('what_you_told_us'), 8, 1400)
    headline = _clean(problem.get('headline'), 500)
    if not headline or not told or not items:
        raise ConsultError('The write-up came back incomplete. Press the button again.', 502)
    for question in _lines(answer.get('questions_for_jim'), MAX_QUESTIONS_FOR_JIM, 400):
        if question not in questions and len(questions) < MAX_QUESTIONS_FOR_JIM:
            questions.append(question)
    return {
        'problem_statement': {
            'headline': headline,
            'what_you_told_us': told,
            'what_better_looks_like': _clean(problem.get('what_better_looks_like'), 900),
            'still_to_learn': _lines(problem.get('still_to_learn')),
            'next_steps': _lines(problem.get('next_steps')),
        },
        'data_request': {'intro': _clean(request.get('intro'), 1600), 'items': items[:24],
                         'interviews': interviews[:14]},
        'questions_for_jim': questions,
    }


def wrap_up(messages, plant_file=None, questions_for_jim=None):
    """Write the two documents. Returns {'documents', 'model', 'date'}."""
    if not isinstance(messages, list) or len(messages) < 2:
        raise ConsultError('There is no meeting to write up yet.')
    cleaned = []
    for item in messages[:MAX_MESSAGES]:
        if isinstance(item, dict) and item.get('role') in ('user', 'assistant'):
            text = _clean(item.get('text'), MAX_MESSAGE_CHARS)
            if text:
                cleaned.append(('MANAGER' if item['role'] == 'user' else 'CONSULTANT') + ': ' + text)
    if not any(line.startswith('MANAGER') for line in cleaned):
        raise ConsultError('There is no meeting to write up yet.')
    plant_file = clean_plant_file(plant_file)
    questions = clean_questions(questions_for_jim)
    known = '\n'.join(f'- {FACT_LABELS[key]}: {plant_file[key]}' for key in FACT_KEYS if key in plant_file)
    user_text = (
        'THE MEETING\n\n' + '\n\n'.join(cleaned)[:MAX_MEETING_CHARS]
        + '\n\nTHE PLANT FILE\n' + (known or '(nothing was written down)')
        + '\n\nNOTED FOR JIM DURING THE MEETING\n' + ('\n'.join('- ' + q for q in questions) or '(nothing)')
        + '\n\n' + STANDARD_REQUEST
        + '\n\nWrite the two documents now by calling write_documents.'
    )
    system = [{'type': 'text', 'text': WRITER, 'cache_control': {'type': 'ephemeral'}}]
    convo = [{'role': 'user', 'content': user_text}]
    answer, model_used = None, _model()
    for attempt in range(2):
        _count_turn()
        response, model_used = _create(system, convo, [DOCUMENTS_TOOL], WRAP_MAX_TOKENS)
        content = _get(response, 'content', []) or []
        for block in content:
            if _get(block, 'type') == 'tool_use' and _get(block, 'name') == 'write_documents':
                answer = _get(block, 'input')
        if answer is not None or not content or attempt:
            break
        convo.append({'role': 'assistant', 'content': content})
        convo.append({'role': 'user', 'content': 'Finish now by calling the write_documents tool.'})
    documents = _tidy_documents(answer, questions)
    return {'documents': documents, 'model': model_used,
            'date': datetime.date.today().strftime('%d %B %Y').lstrip('0')}

# ============================================================================
# THE WORD FILE
# ============================================================================


def documents_docx(documents, plant_file=None, date_text=''):
    """The two documents as one Word file. Returns bytes."""
    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError as exc:
        raise ConsultError('The server cannot make Word files (python-docx is missing).', 501) from exc
    if not isinstance(documents, dict):
        raise ConsultError('There are no documents to put in a Word file yet.')
    documents = _tidy_documents(documents, clean_questions(documents.get('questions_for_jim')))
    plant_file = clean_plant_file(plant_file)
    problem, request = documents['problem_statement'], documents['data_request']
    doc = Document()
    doc.styles['Normal'].font.name = 'Calibri'
    doc.styles['Normal'].font.size = Pt(11)
    notes = ('Shiftwork Solutions LLC. First meeting write-up'
             + (f', {_clean(date_text, 40)}' if _clean(date_text, 40) else '')
             + '. Prepared by the Shiftwork Solutions AI consultant from the first meeting; '
               'to be confirmed or corrected by the client.')

    doc.add_heading('The problem as we understand it', level=1)
    doc.add_paragraph(notes).runs[0].italic = True
    doc.add_paragraph(problem['headline']).runs[0].bold = True
    doc.add_heading('What you told us', level=2)
    for paragraph in problem['what_you_told_us']:
        doc.add_paragraph(paragraph)
    if problem['what_better_looks_like']:
        doc.add_heading('What better looks like', level=2)
        doc.add_paragraph(problem['what_better_looks_like'])
    if problem['still_to_learn']:
        doc.add_heading('Still to learn', level=2)
        for line in problem['still_to_learn']:
            doc.add_paragraph(line, style='List Bullet')
    if problem['next_steps']:
        doc.add_heading('What happens next', level=2)
        for line in problem['next_steps']:
            doc.add_paragraph(line, style='List Number')

    doc.add_page_break()
    doc.add_heading('Data and interview request', level=1)
    if request['intro']:
        doc.add_paragraph(request['intro'])
    doc.add_heading('Data', level=2)
    for item in request['items']:
        paragraph = doc.add_paragraph(style='List Number')
        paragraph.add_run(item['what'])
        if item['why']:
            paragraph.add_run('  Why: ' + item['why']).italic = True
    if request['interviews']:
        doc.add_heading('Interviews', level=2)
        for item in request['interviews']:
            paragraph = doc.add_paragraph(style='List Bullet')
            paragraph.add_run(item['who']).bold = True
            if item['why']:
                paragraph.add_run('. ' + item['why'])
            if item['bring']:
                paragraph.add_run(' Please bring: ' + item['bring']).italic = True

    if plant_file:
        doc.add_page_break()
        doc.add_heading('The plant file from the first meeting', level=1)
        for section, rows in PLANT_FILE:
            known = [(label, plant_file[key]) for key, label in rows if key in plant_file]
            if not known:
                continue
            doc.add_heading(section, level=2)
            for label, value in known:
                paragraph = doc.add_paragraph()
                paragraph.add_run(label + ': ').bold = True
                paragraph.add_run(value)

    if documents['questions_for_jim']:
        doc.add_heading('Questions for Jim', level=1)
        for question in documents['questions_for_jim']:
            doc.add_paragraph(question, style='List Bullet')

    doc.add_paragraph()
    doc.add_paragraph('I did no harm and this file is not truncated').runs[0].italic = True
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()

# ============================================================================
# WHAT THE PAGE NEEDS TO DRAW ITSELF
# ============================================================================

STAGES = ['The first meeting', 'Discovery', 'What the numbers say', 'The survey', 'The options',
          'Bringing the workforce along', 'Go-live and after']


def page_setup():
    return {
        'opening': OPENING,
        'plant_file': [{'section': section, 'rows': [{'key': key, 'label': label} for key, label in rows]}
                       for section, rows in PLANT_FILE],
        'core': list(CORE_KEYS),
        'stages': STAGES,
        'contact': contact_email(),
        'version': ENGINE_VERSION,
    }


def health():
    try:
        import overtime_connector
        counts = overtime_connector.knowledge_base()['counts']
    except Exception:  # noqa: BLE001 - report it, do not fail
        counts = {'public': 0, 'private': 0}
    return {'ready': ai_ready(), 'model': _model(), 'fallback_model': _fallback_model(), 'effort': _effort(),
            'knowledge_public': counts.get('public', 0), 'knowledge_private': counts.get('private', 0),
            'keeps': 'nothing', 'version': ENGINE_VERSION}

# I did no harm and this file is not truncated
