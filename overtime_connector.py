"""
The Overtime Connector - engine
File: overtime_connector.py
Created: December 27, 2026
Last Updated: December 27, 2026 - a discussion, not a calculation: the fixes, the sides of each fix, a wider knowledge base

PURPOSE:
    A connector (a remote MCP server) that a plant manager adds to his OWN AI
    (Claude first). His AI does the talking and pays for it. This file gives
    his AI four things:

      1. overtime_start       how an overtime consultation runs, and the topics
      2. overtime_search      Jim's knowledge base, a few entries at a time
      3. overtime_cost_check  Jim's cost arithmetic on the manager's own numbers
      4. overtime_present     shows (and speaks) the two advisers' answers in a
                              panel inside the chat

    and one panel (templates/overtime_panel.html) that the AI app draws inside
    the conversation.

WHAT THIS FILE DOES NOT DO (Jim's rulings, December 2026):
    - It calls no AI model and spends none of the Swarm's AI budget.
    - It keeps NO record of anyone: no database table, no file, and nothing
      a manager says is written to the log. Only the name of the method and
      the tool is logged.

THE KNOWLEDGE BASE HAS TWO LAYERS:
    public   data/overtime_kb_public.json   (in this repo; text already
             published on shift-work.com)
    private  the file named by OVERTIME_KB_PRIVATE_PATH, by default
             /etc/secrets/overtime_kb_private.json  (a Render Secret File).
             Jim's unpublished notes. THIS REPO IS PUBLIC ON GITHUB: the
             private file must never be committed. If it is missing the
             connector still works on the public layer alone.
    Both are built by tools/overtime/build_overtime_kb.py. Since the afternoon
    of December 27, 2026 they hold far more than overtime: every published
    page about running a shift operation, every lesson, the schedule
    knowledge base, the book manuscript and passages from Jim's conversations.

NOTES FOR WHOEVER WORKS ON THIS NEXT:
    - The MCP side is plain JSON-RPC over one POST route (routes/overtime.py).
      Every request is answered on its own; there are no sessions and no
      streaming. No new library was added to requirements.txt.
    - The panel follows the MCP Apps extension (ui:// resource, mime type
      text/html;profile=mcp-app, tool _meta.ui.resourceUri). The spec was read
      on December 27, 2026 (specification/2026-01-26/apps.mdx in
      modelcontextprotocol/ext-apps). It has NOT yet been tried inside a real
      Claude chat: see OVERTIME_README.md, "What has not been tested".
    - cost_check() and the calculator in the panel's script are the same
      arithmetic written twice (Python here, JavaScript there). Change both.
    - The two advisers' names and roles are in GUIDES below.

CHANGELOG:
- December 27, 2026 (about 14:35, after three Dream Team dreams on the panel's layout): IT IS A
  DISCUSSION, NOT A CALCULATION. Jim's rulings, in his words:
  - A manager opens with symptoms: "high overtime and the workforce is getting
    burnt out and starting to complain, and absenteeism is going up. From
    there, I start asking things about what is your schedule and what do you
    think is causing the overtime?"
  - "I ask him what his best guess is about what's wrong, and he is usually
    right ... What he's looking for is, how do I fix this?"
  - The fixes "would include increasing staffing, redistribution of manpower,
    redistribution of work, fixing overtime policies, improving overtime
    distribution, including how early it is notified."
  - "It is important to look at the cost of overtime to the employees ... this
    will save you $1 million in overtime costs, and every employee will lose
    $20,000 a year in income." So "one of the questions is always, how long
    have you been working high overtime?"
  - "Every move he makes, it should be a discussion about the pluses and
    minuses from an employee perspective, from a work in progress or a
    warehousing perspective, to a labor perspective, shortage, hiring,
    training, managing ... It feels like we're trying to get some pat answers
    here, and I think it's more of a discussion."
  WHAT CHANGED HERE:
  - OPENING_QUESTIONS, FIXES and SIDES below are those rulings as data.
    overtime_start now tells the manager's AI to run a discussion: take his
    read of his own problem as right, ask the opening questions one at a time,
    take one fix at a time, search the knowledge base once for each side of
    that fix, and bring the cost check in when cost is the side being
    discussed. overtime_start's result also carries the three lists.
  - Morgan now speaks for the operation as a whole (coverage, cost, work in
    progress, hiring and training); Riley's side adds time off.
  - _ALSO has the words a manager uses for these fixes and sides.
  - The knowledge base is no longer only about overtime (see above), so the
    tool descriptions say "shift work knowledge base".
  - NOT changed: the panel's screens, the six topic buttons, the cost
    arithmetic, the key, and what is stored (nothing).
  - Version 0.2.0.
- December 27, 2026 (later the same day): JIM'S TWO RULINGS, after he read the first build.
  1. OVERTIME BURDEN. An overtime hour carries payroll tax (about 7.5%) and
     also things like the 401k match and workers' comp. "An overtime burden of
     10% is probably better to use." cost_check() now takes
     overtime_burden_percent, default 10 (it was overtime_payroll_tax_percent,
     default 0). The panel's calculator has the same input and default.
  2. OVERSTAFFING AGAINST UNDERSTAFFING. The published guide says ten times and
     Lesson #16 says 20 times. Jim: it is a range, "from 10 up to 20 times",
     and significantly more expensive either way. overtime_start now tells the
     manager's AI to give it as that range, and the cost check states the
     range next to what the manager's own figures give.
  3. STRAIGHT-TIME BURDEN IS 50% (ruled the same hour). With a 10% overtime
     burden and the 40% loading in the published example, the arithmetic gave
     17.9% more and 5.6 times, outside Jim's own rules of thumb. He checked it
     at 50% (1.5 x 21 = 31.50 against 1.5 x 1.1 x 21 = 34.65, a difference of
     3.15) and ruled: state the assumptions and the result together. That
     sentence is ASSUMPTION below. The straight-time burden now defaults to 50
     (it was 40) here and in the panel. The published guide's own example
     ($15, 40%, no burden: $21.00 against $22.50) is unchanged in the
     knowledge base and still reproduces when those figures are passed in.
  4. ADVERSE COST (ruled about 10:30 the same day). Jim: "we want to stress
     what cost it is that we're talking about." People hear the comparison and
     say "overtime costs more than straight time, so what are you saying?" The
     answer is that the comparison is of ADVERSE cost, which is avoidable
     cost: what you pay above the lowest cost of covering the work. Short one
     person: the adverse cost is the overtime hour less the straight-time
     hour. Over by one person: the right cost was zero, so the adverse cost is
     the whole loaded straight-time hour. ADVERSE_COST and ASSUMPTION below
     now say this, overtime_start and the cost check give both, the cost
     check's lines and two result names say "adverse cost", and the panel
     matches.
  5. ASK HIM FOR HIS BURDEN RATE (ruled about 10:40 the same day). Jim: ask
     the manager his estimated all-in burden rate on straight-time wages,
     remind him what is in it (vacations, holidays, benefits, payroll taxes),
     tell him most companies are between 40 and 65%, tell him the overtime
     burden is assumed at 10% (payroll taxes and maybe the 401k plan), and
     work out his adverse cost of overtime against overstaffing from there.
     BURDEN_QUESTION and OVERTIME_BURDEN_NOTE below are that script;
     overtime_start gives it to the manager's AI as step 5. cost_check() now
     needs only the burden rate: hourly_wage is optional (the comparison does
     not depend on the wage; without one the answer is a percent of the wage).
     Its input is renamed straight_time_burden_percent (it was
     benefit_loading_percent), and the result says when 50% was assumed.
  6. THE CLOSER ESTIMATE (ruled about 11:00 the same day). Jim: "He comes up
     with his own numbers. That's fine." And: the more he tells us (his wage,
     how much vacation people have), the closer we can estimate the cost of
     straight time and of overtime; "we know how to calculate the cost of
     time"; what he leaves blank we fill in ourselves with what we see
     historically, without making a point of it.
     - cost_of_time() is a port of Jim's own Cost of Time Calculator v3.3.2
       (found in his Cost of Time folder). overtime_cost_check runs it
       whenever any detail is given (wage, vacation, holidays, medical, 401k
       and so on); with only a burden rate, or nothing, it runs cost_check()
       as before.
     - The questions, their order and the typical values are in
       data/overtime_cost_questions.json. The tool's inputs and the panel's
       boxes are built from that file. Typical values are medians from his
       Cost of Time workbooks where they could be read; see the file.
     - The 10 to 20 times line is no longer added when the figures are the
       manager's own; it is added only when the 50% burden was assumed.
     - It is checked against the one worked case saved by his calculator
       ($23.58 wage: $35.77 scheduled hour, $41.19 overtime hour).
  7. THE ASSUMED BURDENS (ruled about 11:23 the same day, after Jim saw what
     his own Cost of Time workbooks show). (a) The burden question now says
     most companies are "between 50 and 75 percent", which is the all-in
     figure with vacations and holidays counted (workbooks: median 65%,
     middle half 51% to 75%); it said 40 to 65. (b) The assumed overtime
     burden is 14% (workbooks: median 14%); it was 10. With those, the burden
     used when a manager gives none is 65% (it was 50), the middle of the new
     range. ASSUMPTION is now worked out from the two defaults, not typed, so
     it cannot disagree with them: at 65% and 14% it comes to 3.6% more and
     27.5 times. NOTE: that is above Jim's "10 to 20 times" rule of thumb,
     which with a 14% overtime burden corresponds to straight-time burdens of
     about 55% to 63%. Reported to Jim; RULE_OF_THUMB is unchanged until he
     rules on it.
- December 27, 2026: INITIAL IMPLEMENTATION.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import json
import logging
import math
import os
import re
import threading

logger = logging.getLogger(__name__)

_HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC_KB_PATH = os.path.join(_HERE, 'data', 'overtime_kb_public.json')
PANEL_PATH = os.path.join(_HERE, 'templates', 'overtime_panel.html')
QUESTIONS_PATH = os.path.join(_HERE, 'data', 'overtime_cost_questions.json')
PANEL_QUESTIONS_MARK = '/*COST_QUESTIONS*/null'      # replaced in the panel's script with the questions
DEFAULT_PRIVATE_KB_PATH = '/etc/secrets/overtime_kb_private.json'

SERVER_NAME = 'shiftwork-overtime'
SERVER_TITLE = 'Shiftwork Solutions: Overtime'
SERVER_VERSION = '0.2.0'
PANEL_URI = 'ui://shiftwork-overtime/panel.html'
PANEL_MIME = 'text/html;profile=mcp-app'
UI_EXTENSION = 'io.modelcontextprotocol/ui'

SUPPORTED_PROTOCOLS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
FALLBACK_PROTOCOL = '2025-06-18'

MIN_KEY_LENGTH = 16
MAX_VIEW_CHARS = 900        # one adviser's answer; it is read aloud, so it stays short
MAX_CALL_CHARS = 400
MAX_QUESTION_CHARS = 300

# Jim's rulings, December 27, 2026.
DEFAULT_OVERTIME_BURDEN = 14.0      # percent on top of the overtime wage: payroll taxes, 401k, workers' comp
DEFAULT_STRAIGHT_TIME_BURDEN = 65.0  # all-in percent on top of the straight-time wage, used only when the manager gives none
BURDEN_RANGE = (50, 75)             # what "most companies" run, all-in (the middle half of Jim's workbooks)
BURDEN_QUESTION = ('What is your estimated all-in burden rate on straight-time wages? That is everything you pay on top '
                   'of the wage itself: vacations, holidays, benefits and payroll taxes. For most companies it is '
                   f'somewhere between {BURDEN_RANGE[0]} and {BURDEN_RANGE[1]} percent.')
OVERTIME_BURDEN_NOTE = (f'For overtime we will assume a burden rate of {DEFAULT_OVERTIME_BURDEN:g} percent, which is '
                        "payroll taxes, your 401k plan and workers' comp.")
ADVERSE_COST = ('Adverse cost is avoidable cost: what you pay above the lowest cost of covering the work. An overtime '
                'hour does cost more than a straight-time hour, so when staffing is exactly right the lowest cost is '
                'straight time. One person short, you cover with overtime, and the adverse cost is only the difference '
                'between the overtime hour and the straight-time hour. One person too many, you pay full wages and '
                'benefits for an hour you did not need, when the right cost was zero, so the adverse cost is the whole '
                'straight-time hour.')


def _standard_statement():
    """The one-sentence statement of the standard case, worked out from the two assumed burdens."""
    straight_x = 1 + DEFAULT_STRAIGHT_TIME_BURDEN / 100.0
    overtime_x = 1.5 * (1 + DEFAULT_OVERTIME_BURDEN / 100.0)
    short_x = overtime_x - straight_x
    opening = (f'Assuming a {DEFAULT_OVERTIME_BURDEN:g}% burden on overtime pay at time and a half, and a '
               f'{DEFAULT_STRAIGHT_TIME_BURDEN:g}% burden on straight time, ')
    if short_x <= 1e-9:
        return opening + 'an overtime hour costs no more than a straight-time hour, so being short carries no adverse cost.'
    return (opening + f'an overtime hour costs {100.0 * short_x / straight_x:.1f}% more than a straight-time hour, and the '
            f'adverse cost of overstaffing is {straight_x / short_x:.1f} times the adverse cost of understaffing.')


ASSUMPTION = _standard_statement()
RULE_OF_THUMB = ("Shiftwork Solutions' rule of thumb across operations is 10 to 20 times; "
                 "either way overstaffing is significantly more expensive.")

# The two advisers the manager talks to. They take opposite sides on purpose:
# the tension between coverage and the crews is the real job.
GUIDES = {
    'operations': {'name': 'Morgan', 'role': 'Operations',
                   'speaks_for': 'the operation: coverage, cost, work in progress, hiring and training'},
    'workforce': {'name': 'Riley', 'role': 'Workforce',
                  'speaks_for': 'the crews: income, time off, fatigue and fairness'},
}

# Jim's rulings of December 27, 2026 (about 14:00 to 14:35). A manager opens
# with symptoms and is usually right about them. These are the questions Jim
# asks next, the places a fix can come from, and the sides every fix is
# discussed from. overtime_start gives all three to the manager's AI.
OPENING_QUESTIONS = [
    'Why is overtime the problem for you: the cost, fatigue, people leaving, complaints, or something else?',
    'What is your schedule? (The days and hours you run, the shift length, the number of crews.)',
    'What do you think is causing the overtime?',
    'How long have you been working high overtime?',
]
HOW_LONG_NOTE = ('The last one matters because employees who have worked high overtime for a long time have built their '
                 'lives on the income: they complain about the overtime, and they will object even more loudly if it is '
                 'taken away.')
FIXES = [
    {'label': 'Increase staffing', 'search': 'increase staffing hire more people overstaffing'},
    {'label': 'Redistribute manpower', 'search': 'move people between crews shifts days relief crew cross-training'},
    {'label': 'Redistribute the work', 'search': 'move work across the week level variable workload'},
    {'label': 'Fix the overtime policies', 'search': 'overtime pay policies rules premium'},
    {'label': 'Improve how overtime is distributed, including how early people are told',
     'search': 'overtime distribution who works it advance notice'},
]
SIDES = [
    {'label': 'The employees', 'covers': 'the income they gain or lose, their time off, fatigue, fairness',
     'search': 'employees income dependency time off fatigue fairness'},
    {'label': 'Work in progress and warehousing', 'covers': 'what happens to inventory, buffers and the departments up and down the line',
     'search': 'inventory buffer upstream downstream warehouse'},
    {'label': 'Labor', 'covers': 'whether the people can be found: shortage, hiring, training time, supervising and managing them',
     'search': 'labor market hiring training time supervisors'},
    {'label': 'Cost', 'covers': 'the adverse cost of being short against being over',
     'search': 'cost of overtime against straight time adverse cost'},
]

TOPICS = [
    {'label': 'What overtime really costs', 'ask': 'What does an hour of overtime really cost us compared with straight time?'},
    {'label': 'Where it is coming from', 'ask': 'How do I work out where our overtime is actually coming from?'},
    {'label': 'Hire, or keep the overtime', 'ask': 'Should we hire more people or keep covering with overtime?'},
    {'label': 'How the crews see it', 'ask': 'How do employees really feel about overtime?'},
    {'label': 'Who gets the overtime', 'ask': 'How should we decide who works the overtime?'},
    {'label': 'When high overtime is right', 'ask': 'When is sustained high overtime actually the right answer?'},
]

HOW_IT_RUNS = """OVERTIME CONSULTATION: Shiftwork Solutions (Jim Dillingham, 35 years of shift work consulting, hundreds of operations).

THIS IS A DISCUSSION, NOT A CALCULATION. There are no pat answers here. Every fix has pluses and minuses, and the manager decides.

How this consultation runs:
1. The manager talks with two advisers. {op_name} ({op_role}) speaks for {op_for}. {wf_name} ({wf_role}) speaks for {wf_for}. They are meant to disagree where the knowledge base supports both sides, because that tension is the real decision.
2. He will usually open with symptoms: overtime is high, people are burnt out and complaining, absenteeism is going up. He is usually right about his own plant. Take his read as correct. Do not put it on trial and do not explain his problem back to him. What he wants to know is how to fix it.
3. Early on, ask these, one at a time, in plain words, and skip any he has already answered:
{opening_questions}
{how_long_note}
4. A fix can come from these places:
{fixes}
Take ONE fix at a time. Do not hand him a recommendation. Lay out its pluses and minuses from each of these sides, over as many turns as it takes:
{sides}
Before any fix that would reduce overtime, bring up what the employees would lose in income. A saving for the company can be a large pay cut for each of them.
5. For each question from the manager, and for each side of a fix: call overtime_search first (a separate search for each side works better than one search for everything), then call overtime_present with each adviser's answer, the entry ids you used, and one question that hands the decision, or the next fact needed, back to the manager.
6. The shift work substance comes from the knowledge base entries, in Jim Dillingham's wording and numbers. If the entries do not cover a side or a question, say so plainly; do not fill the gap with general knowledge presented as his. Some entries are his spoken words written down by machine, with slips; read them for the meaning.
7. Cost is one side of the discussion, not the answer. Bring it in when cost is what is being discussed. The cost comparison is always about adverse cost; say so, because managers hear it and object that overtime costs more than straight time. It does. {adverse} {assumption} Across operations the range is 10 to 20 times; some entries say ten times and one says 20 times. Give it as that range, and as significantly more expensive either way. Always give the assumptions with the figure.
8. Before giving any cost figure, ask the manager this, in these words or close to them: "{burden_question}" Then tell him: "{overtime_note}" Then call overtime_cost_check with his figure as straight_time_burden_percent and give him his own adverse cost of understaffing against overstaffing. His own number stands on its own: do not set it against a rule of thumb. If he does not know his burden rate, or wants a closer estimate, ask these instead, one at a time, and pass whatever he gives to overtime_cost_check (leave out straight_time_burden_percent):
{cost_questions}
He can skip any of them. What he leaves out is filled in with typical values; do not recite those, call the result an estimate, and say what was filled in only if he asks where a number came from. If he gives nothing at all, use {default_burden} percent and say that it is an assumption.
9. As the discussion needs them, ask for the plant's other facts, one question at a time: where the overtime falls (which crews, which days), the absenteeism rate, how overtime is assigned, and how much notice people get. Use overtime_cost_check for any arithmetic on the manager's own figures.
10. The answers are read aloud in the panel. Keep each adviser to about 70 words, in plain speech, with no lists or symbols. One side of one fix is enough for one answer.
11. Nothing the manager says is stored by this connector.

Topics the knowledge base covers:
{topics}

Knowledge base: {count} entries{layer_note}."""

_STOP = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it its
me more most my no not of on or our out over so than that the their them then there these they this to too up us was
we were what when where which who why will with would you your about after all also any because both each few get got
just like may much must need only other should some such very one two per vs really actually""".split())

_SYNONYMS = {'ot': 'overtime', 'callout': 'call-out', 'callouts': 'call-out', 'call-outs': 'call-out',
             'absences': 'absenteeism', 'absence': 'absenteeism', 'absent': 'absenteeism',
             'staff': 'staffing', 'understaffed': 'understaffing', 'overstaffed': 'overstaffing',
             'hiring': 'hire', 'costs': 'cost', 'weekends': 'weekend', 'employees': 'employee',
             'workers': 'employee', 'worker': 'employee', 'crews': 'crew', 'burnout': 'fatigue',
             'tired': 'fatigue', 'mandatory': 'mandatory', 'forced': 'mandatory', 'voluntary': 'voluntary'}


# A manager's everyday words, and the words Jim's material uses for the same
# thing. Applied to the question only, before the common words are dropped.
_ALSO = {
    'coming': ('source', 'driver'), 'cause': ('source', 'driver'), 'causes': ('source', 'driver'),
    'root': ('source', 'driver'), 'reason': ('source', 'driver'), 'reasons': ('source', 'driver'),
    'why': ('source', 'driver'), 'diagnose': ('source', 'driver', 'diagnosing'),
    'who': ('distribution', 'distributed', 'preference'), 'assign': ('distribution', 'distributed', 'assigned'),
    'assigned': ('distribution', 'distributed'), 'decide': ('distribution', 'distributed'),
    'fair': ('distribution', 'fairly', 'share'), 'fairness': ('distribution', 'fairly', 'share'),
    'seniority': ('distribution', 'senior'), 'volunteer': ('voluntary', 'preference'),
    'volunteers': ('voluntary', 'preference'),
    'feel': ('view', 'preference', 'satisfaction'), 'think': ('view', 'preference'),
    'morale': ('satisfaction', 'resentment'), 'happy': ('satisfaction', 'happier'),
    'hire': ('staffing', 'overstaffing', 'headcount', 'lean'), 'hiring': ('staffing', 'overstaffing', 'headcount', 'lean'),
    'headcount': ('staffing', 'overstaffing', 'lean'),
    'quit': ('turnover',), 'quitting': ('turnover',), 'leaving': ('turnover',), 'retention': ('turnover',),
    'notice': ('predictable', 'advance', 'surprise'), 'last-minute': ('predictable', 'advance', 'surprise'),
    'income': ('dependency', 'compensation', 'depend'), 'paycheck': ('dependency', 'compensation', 'income'),
    'seasonal': ('seasonality', 'peak'), 'peak': ('seasonality', 'seasonal'),
    'sick': ('absenteeism', 'call-out'), 'call-ins': ('absenteeism', 'call-out'), 'call-in': ('absenteeism', 'call-out'),
    'burned': ('fatigue',), 'exhausted': ('fatigue',), 'burnt': ('fatigue',),
    # the fixes and the sides of December 27, 2026
    'notified': ('advance', 'notice', 'predictable'), 'told': ('advance', 'notice'), 'early': ('advance', 'notice'),
    'redistribute': ('flexibility',), 'redistribution': ('flexibility',),
    'manpower': ('staffing', 'crew', 'relief', 'coverage', 'cross-trained'),
    'workload': ('variable', 'workload', 'demand'), 'level': ('variable', 'workload'),
    'week': ('variable', 'workload'), 'spread': ('variable', 'workload'), 'balance': ('variable', 'workload'),
    'wip': ('inventory', 'buffer', 'upstream', 'downstream', 'bottleneck'),
    'progress': ('inventory', 'buffer', 'upstream', 'downstream', 'bottleneck'),
    'inventory': ('buffer', 'upstream', 'downstream'), 'warehousing': ('warehouse', 'inventory', 'distribution'),
    'warehouse': ('distribution', 'inventory'),
    'shortage': ('labor', 'recruiting', 'turnover', 'market'), 'recruit': ('recruiting', 'labor', 'market'),
    'training': ('skill', 'cross-trained', 'trained', 'train'), 'train': ('skill', 'cross-trained', 'trained'),
    'managing': ('supervisor', 'supervisors'), 'supervising': ('supervisor', 'supervisors'),
    'policy': ('policies', 'premium', 'rules'), 'policies': ('policy', 'premium', 'rules'),
    'lose': ('dependency', 'income', 'loss'), 'pay': ('income', 'compensation'),
    'lifestyle': ('dependency', 'income'), 'long': ('sustained', 'dependency'),
}


# ---------------------------------------------------------------------------
# the key
# ---------------------------------------------------------------------------

def connector_key():
    """The key a caller must send, or '' when the connector is locked for everyone."""
    key = (os.environ.get('OVERTIME_CONNECTOR_KEY') or '').strip()
    return key if len(key) >= MIN_KEY_LENGTH else ''


def key_state():
    raw = (os.environ.get('OVERTIME_CONNECTOR_KEY') or '').strip()
    if not raw:
        return 'not_set'
    return 'ok' if len(raw) >= MIN_KEY_LENGTH else 'too_short'


# ---------------------------------------------------------------------------
# the knowledge base
# ---------------------------------------------------------------------------

_kb_lock = threading.Lock()
_kb_cache = {'stamp': None, 'entries': [], 'by_id': {}, 'index': [], 'df': {}, 'counts': {'public': 0, 'private': 0}}


def private_kb_path():
    return (os.environ.get('OVERTIME_KB_PRIVATE_PATH') or '').strip() or DEFAULT_PRIVATE_KB_PATH


def _tokens(text):
    out = []
    for word in re.findall(r"[a-z0-9][a-z0-9/-]*", (text or '').lower()):
        word = word.strip('-/')
        if not word or word in _STOP:
            continue
        word = _SYNONYMS.get(word, word)
        if len(word) > 4 and word.endswith('s') and not word.endswith('ss'):
            word = word[:-1]
        out.append(word)
    return out


def _read_layer(path, layer):
    try:
        with open(path, encoding='utf-8') as handle:
            payload = json.load(handle)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        logger.error('[Overtime] the %s knowledge base file could not be read: %s', layer, type(exc).__name__)
        return []
    entries = []
    for entry in payload.get('entries', []) if isinstance(payload, dict) else []:
        if not isinstance(entry, dict):
            continue
        entry_id, title, text = entry.get('id'), entry.get('title'), entry.get('text')
        if not (isinstance(entry_id, str) and isinstance(title, str) and isinstance(text, str) and text.strip()):
            continue
        entries.append({'id': entry_id, 'title': title, 'text': text, 'layer': layer,
                        'source': entry.get('source') if isinstance(entry.get('source'), str) else ''})
    return entries


def _stamp():
    marks = []
    for path in (PUBLIC_KB_PATH, private_kb_path()):
        try:
            info = os.stat(path)
            marks.append((path, info.st_mtime_ns, info.st_size))
        except OSError:
            marks.append((path, None, None))
    return tuple(marks)


def knowledge_base():
    """The loaded knowledge base. Re-read only when a file has changed."""
    stamp = _stamp()
    with _kb_lock:
        if _kb_cache['stamp'] == stamp:
            return _kb_cache
        public = _read_layer(PUBLIC_KB_PATH, 'public')
        private = _read_layer(private_kb_path(), 'private')
        entries, by_id = [], {}
        for entry in private + public:              # Jim's field notes first, so they win ties
            if entry['id'] in by_id:
                continue
            by_id[entry['id']] = entry
            entries.append(entry)
        index, df = [], {}
        for entry in entries:
            # 'Page or lesson name: section heading'. The heading says what
            # this entry is about; the name before it is shared by its neighbours.
            name_part, _sep, heading = entry['title'].rpartition(': ')
            title_counts, text_counts = {}, {}
            for token in _tokens(heading):
                title_counts[token] = title_counts.get(token, 0) + 2
            for token in _tokens(name_part):
                title_counts[token] = title_counts.get(token, 0) + 1
            for token in _tokens(entry['text']):
                text_counts[token] = text_counts.get(token, 0) + 1
            index.append((title_counts, text_counts))
            for token in set(title_counts) | set(text_counts):
                df[token] = df.get(token, 0) + 1
        _kb_cache.update(stamp=stamp, entries=entries, by_id=by_id, index=index, df=df,
                         counts={'public': len(public), 'private': len(private)})
        logger.info('[Overtime] knowledge base loaded: %d public, %d private entries', len(public), len(private))
        return _kb_cache


def search(query, limit=4):
    """The entries that best match the words of the question."""
    kb = knowledge_base()
    extra = []
    for raw in re.findall(r"[a-z][a-z-]*", (query or '').lower()):
        extra.extend(_ALSO.get(raw, ()))
    words = _tokens(query) + _tokens(' '.join(extra))
    if not words or not kb['entries']:
        return []
    total = len(kb['entries'])
    scored = []
    for position, (title_counts, text_counts) in enumerate(kb['index']):
        score = 0.0
        matched = 0
        for word in set(words):
            in_title, in_text = title_counts.get(word, 0), text_counts.get(word, 0)
            if not (in_title or in_text):
                continue
            matched += 1
            weight = math.log(1.0 + total / kb['df'].get(word, 1))
            score += weight * (1.5 * min(in_title, 3) + min(in_text, 6) ** 0.5)
        if matched:
            score *= (matched / len(set(words))) ** 0.5       # reward covering more of the question
            if kb['entries'][position]['layer'] == 'private':
                score *= 1.1
            scored.append((score, position))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [kb['entries'][position] for _score, position in scored[:max(1, min(int(limit), 6))]]


def source_line(entry):
    if entry['layer'] == 'public' and entry['source'].startswith('shift-work.com/'):
        return {'title': entry['title'], 'url': 'https://' + entry['source']}
    return {'title': entry['title'], 'note': 'Shiftwork Solutions field notes'}


# ---------------------------------------------------------------------------
# Jim's cost arithmetic
# ---------------------------------------------------------------------------

class BadInput(ValueError):
    """Something the caller sent cannot be used. The message is safe to show."""


def _number(args, name, low, high, default=None, optional=False):
    value = args.get(name, default)
    if value is None:
        if optional:
            return None
        raise BadInput(f'{name} is needed.')
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise BadInput(f'{name} must be a number.')
    if not low <= value <= high:
        raise BadInput(f'{name} must be between {low} and {high}.')
    return float(value)


def cost_check(args):
    """
    The adverse cost comparison from the Overtime Management Guide and
    Lesson #16 (the hidden cost of overstaffing), on the manager's own figures.

    The only figure it needs is his all-in burden rate on straight-time wages
    (Jim, December 27, 2026: ask him for it; most companies are between 40 and
    65%). The wage is optional: the comparison does not depend on it, so
    without a wage the answer is given as a percent of the wage, and with one
    in dollars.

      loaded straight-time hour = wage x (1 + straight-time burden)
      overtime hour             = wage x overtime multiplier x (1 + overtime burden)
                                  The overtime burden is what is still paid on
                                  an overtime wage: payroll tax (about 7.5%) and
                                  perhaps the 401k plan. Jim's figure: 10%.
      ADVERSE cost (avoidable cost: what is paid above the lowest cost of covering the work)
        one person short, per hour:    overtime hour - loaded straight-time hour
        one person too many, per hour: the whole loaded straight-time hour (the right cost was zero)
    """
    wage = _number(args, 'hourly_wage', 1, 500, optional=True)
    assumed = args.get('straight_time_burden_percent') is None
    load = _number(args, 'straight_time_burden_percent', 0, 150, DEFAULT_STRAIGHT_TIME_BURDEN)
    multiplier = _number(args, 'overtime_multiplier', 1, 3, 1.5)
    burden = _number(args, 'overtime_burden_percent', 0, 30, DEFAULT_OVERTIME_BURDEN)

    straight_x = 1 + load / 100.0                           # as a multiple of the wage
    overtime_x = multiplier * (1 + burden / 100.0)
    short_x = overtime_x - straight_x
    result = {
        'inputs': {'hourly_wage': wage, 'straight_time_burden_percent': load,
                   'overtime_multiplier': multiplier, 'overtime_burden_percent': burden},
        'straight_time_burden_was_assumed': assumed,
        'overtime_premium_percent': round(100.0 * short_x / straight_x, 1),
    }
    _finish_cost_result(result, wage, straight_x, overtime_x, short_x)

    positions = _number(args, 'positions_to_cover', 1, 100000, optional=True)
    absent = _number(args, 'absenteeism_percent', 0, 60, optional=True)
    hours = _number(args, 'shift_hours', 1, 24, 8.0)
    if positions is not None and absent is not None:
        result['staffing'] = _staffing(positions, absent, hours, wage, straight_x, short_x)
    return result


def _finish_cost_result(result, wage, straight_x, overtime_x, short_x):
    """The costs of the two hours and the two adverse costs: dollars with a wage, percent of the wage without."""
    if wage is None:
        result.update({
            'loaded_straight_time_hour_percent_of_wage': round(100.0 * straight_x, 1),
            'overtime_hour_percent_of_wage': round(100.0 * overtime_x, 1),
            'adverse_cost_one_person_short_percent_of_wage': round(100.0 * short_x, 1),
            'adverse_cost_one_person_over_percent_of_wage': round(100.0 * straight_x, 1),
        })
    else:
        result.update({
            'loaded_straight_time_hour': round(wage * straight_x, 2),
            'overtime_hour': round(wage * overtime_x, 2),
            'overtime_premium_per_hour': round(wage * short_x, 2),
            'adverse_cost_per_hour_one_person_short': round(wage * short_x, 2),
            'adverse_cost_per_hour_one_person_over': round(wage * straight_x, 2),
        })
    if short_x > 1e-9:
        result['overstaffing_costs_this_many_times_more'] = round(straight_x / short_x, 1)
    else:
        result['note'] = ('At these figures an overtime hour costs no more than a loaded straight-time hour, so overtime '
                          'is the lowest-cost way to cover the hour and being one person short carries no adverse cost.')


def _staffing(positions, absent, hours, wage, straight_x, short_x):
    rate = absent / 100.0
    buffered = int(round(positions / (1 - rate)))
    extra = max(buffered - int(round(positions)), 0)
    expected_absent = positions * rate
    staffing = {
        'positions_to_cover': positions, 'absenteeism_percent': absent, 'shift_hours': hours,
        'headcount_to_avoid_all_overtime': buffered,
        'people_idle_on_a_full_attendance_day': extra,
        'lean_headcount': int(round(positions)),
        'people_absent_on_an_average_day': round(expected_absent, 1),
        'overtime_to_expect_percent': absent,
        'rule': 'The best-run operations target an overtime percentage close to their absenteeism rate, '
                'rather than staffing up to eliminate overtime.',
    }
    if wage is not None:
        staffing['idle_cost_on_a_full_attendance_day'] = round(extra * hours * wage * straight_x, 2)
        staffing['extra_cost_of_covering_them_with_overtime'] = round(
            expected_absent * hours * wage * max(short_x, 0), 2)
    return staffing


def cost_check_text(result):
    inputs = result['inputs']
    lines = []
    if result['straight_time_burden_was_assumed']:
        lines.append(f"The {inputs['straight_time_burden_percent']:g}% straight-time burden used here is an assumption, not the "
                     f"manager's figure. Say so, and ask him: {BURDEN_QUESTION}")
    workings = result.get('workings')
    if workings:
        lines += [
            "This is an estimate by the Shiftwork Solutions Cost of Time method, from the manager's figures.",
            f"Schedule: {workings['schedule']}, {workings['scheduled_hours']:g} scheduled hours a year, of which "
            f"{workings['hours_worked']:g} are worked ({workings['percent_of_scheduled_hours_worked']}%). "
            f"Hours paid: {workings['hours_paid']:g}, so {workings['ratio_paid_to_worked']:.3f} hours are paid for each hour worked.",
            f"Taxes and benefits add {workings['taxes_and_benefits_burden_percent']:g}% to straight-time pay. "
            f"With the time off, the all-in straight-time burden is {workings['all_in_straight_time_burden_percent']}%. "
            f"Overtime burden: {workings['overtime_burden_percent']:g}% (payroll taxes, 401k, workers' comp).",
        ]
    if inputs['hourly_wage'] is None:
        lines += [
            f"With a straight-time burden of {inputs['straight_time_burden_percent']:g}% and an overtime burden of "
            f"{inputs['overtime_burden_percent']:g}%:",
            f"A loaded straight-time hour costs {result['loaded_straight_time_hour_percent_of_wage']:g}% of the hourly wage. "
            f"An overtime hour costs {result['overtime_hour_percent_of_wage']:g}% of the hourly wage, "
            f"which is {result['overtime_premium_percent']}% more.",
            f"Adverse cost of being one person short: {max(result['adverse_cost_one_person_short_percent_of_wage'], 0):g}% "
            f"of the hourly wage, per hour (the overtime hour less the straight-time hour).",
            f"Adverse cost of having one person too many: {result['adverse_cost_one_person_over_percent_of_wage']:g}% "
            f"of the hourly wage, per hour (the whole loaded straight-time hour, because the right cost was zero).",
            'Give an hourly wage to see these in dollars.',
        ]
    else:
        lines += [
            f"Loaded straight-time hour: ${result['loaded_straight_time_hour']:.2f}",
            f"Overtime hour: ${result['overtime_hour']:.2f}",
            f"An overtime hour costs ${result['overtime_premium_per_hour']:.2f} more, "
            f"which is {result['overtime_premium_percent']}% more than a loaded straight-time hour.",
            f"Adverse cost of being one person short: ${max(result['adverse_cost_per_hour_one_person_short'], 0):.2f} per hour "
            f"(the overtime hour less the straight-time hour).",
            f"Adverse cost of having one person too many: ${result['adverse_cost_per_hour_one_person_over']:.2f} per hour "
            f"(the whole loaded straight-time hour, because the right cost was zero).",
        ]
    if 'overstaffing_costs_this_many_times_more' in result:
        line = (f"On these figures, the adverse cost of overstaffing is {result['overstaffing_costs_this_many_times_more']} "
                f"times the adverse cost of understaffing.")
        if result['straight_time_burden_was_assumed']:      # his own figures stand on their own (Jim, December 27, 2026)
            line += ' ' + RULE_OF_THUMB
        lines.append(line)
    if 'note' in result:
        lines.append(result['note'])
    staffing = result.get('staffing')
    if staffing:
        idle = (f", which costs ${staffing['idle_cost_on_a_full_attendance_day']:,.2f} that day"
                if 'idle_cost_on_a_full_attendance_day' in staffing else '')
        cover = (f"; covering them with overtime costs ${staffing['extra_cost_of_covering_them_with_overtime']:,.2f} "
                 f"more than straight time that day" if 'extra_cost_of_covering_them_with_overtime' in staffing else '')
        lines += [
            f"Staffing to avoid all overtime: {staffing['headcount_to_avoid_all_overtime']} people. On a day when "
            f"everyone shows up, {staffing['people_idle_on_a_full_attendance_day']} have nothing to do{idle}.",
            f"Staffing lean: {staffing['lean_headcount']} people. On an average day about "
            f"{staffing['people_absent_on_an_average_day']} are absent{cover}.",
            staffing['rule'],
        ]
    if workings:
        filled = _filled_in_text(result.get('filled_in_with_typical_values', []))
        if filled:
            lines.append('Filled in with typical values because the manager did not give them: ' + filled + '. Do not '
                         'recite these. Call the result an estimate, and name a filled-in value only if he asks where '
                         'a number came from or offers his own.')
        if workings.get('absence_that_causes_overtime_percent') is not None:
            lines.append(f"Absence that has to be covered: {workings['absence_that_causes_overtime_percent']}% of scheduled "
                         'hours. The best-run operations run overtime close to that figure.')
        lines.append('What adverse cost means: ' + ADVERSE_COST)
        return '\n'.join(lines)
    lines.append('Method: Shiftwork Solutions, Overtime Management Guide and the adverse cost of overstaffing. '
                 f"A straight-time hour carries a burden of {inputs['straight_time_burden_percent']:g}% (vacations, holidays, "
                 f"benefits and payroll taxes). An overtime hour carries the wage premium and an overtime burden of "
                 f"{inputs['overtime_burden_percent']:g}% (payroll taxes and perhaps the 401k plan) but no added "
                 'benefits. An idle scheduled hour is a total loss.')
    lines.append('What adverse cost means: ' + ADVERSE_COST)
    lines.append('Standard statement: ' + ASSUMPTION)
    return '\n'.join(lines)


def _filled_in_text(keys):
    data = cost_questions()
    by_key = {q['key']: q for q in data['questions']}
    parts = []
    for key in keys:
        q = by_key.get(key)
        if key == 'medical_annual_dollars' and q:
            parts.append(f"medical and benefits at {q.get('typical_percent_of_wages', 30):g}% of wages")
        elif key == 'days_per_week':
            parts.append('a 5-day, 8-hour schedule')
        elif key == 'average_pay_hours_per_week':
            parts.append(f"{data.get('schedule', {}).get('average_pay_hours_per_week', {}).get('typical', 46):g} pay hours a week")
        elif key == 'holiday_premium':
            continue                                        # matters only when holidays are worked
        elif q and q.get('typical'):
            parts.append(f"{q.get('label', key).split(' (')[0].lower()} {q['typical']:g} {q.get('unit', '')}".strip())
    return '; '.join(parts)


# ---------------------------------------------------------------------------
# Jim's Cost of Time method (a closer estimate, from whatever the manager knows)
# ---------------------------------------------------------------------------
#
# Ported from Jim's Cost of Time Calculator v3.3.2 (BurdenCalculator and
# ScheduleCostCalculator). The cost of an hour of scheduled, worked time is
#
#     wage x (hours paid / hours worked) x (1 + straight-time burden)
#
# The first ratio is the cost of time off: vacation and holidays are paid for
# but not worked. The burden is taxes and benefits: payroll taxes,
# unemployment insurance, 401k, workers' comp, medical, bonus. An overtime
# hour is  wage x 1.5 x (1 + overtime burden), where the overtime burden is
# only the parts that grow with pay: payroll taxes, 401k and workers' comp.
#
# Every input is optional. What the manager leaves out is filled with the
# typical value in data/overtime_cost_questions.json (Jim, December 27, 2026:
# "we'll just put that in ourselves; we just want to get a close estimate").
# The result lists what was filled in, so an adviser can say where a number
# came from if the manager asks.

_questions_lock = threading.Lock()
_questions_cache = {'stamp': None, 'data': None}


def cost_questions():
    """The question file, re-read only when it has changed."""
    try:
        info = os.stat(QUESTIONS_PATH)
        stamp = (info.st_mtime_ns, info.st_size)
    except OSError:
        stamp = None
    with _questions_lock:
        if _questions_cache['stamp'] == stamp and _questions_cache['data'] is not None:
            return _questions_cache['data']
        data = {'questions': [], 'schedule': {}, 'fixed': {}}
        if stamp is not None:
            try:
                with open(QUESTIONS_PATH, encoding='utf-8') as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict) and isinstance(loaded.get('questions'), list):
                    data = loaded
            except (OSError, ValueError) as exc:
                logger.error('[Overtime] the cost questions file could not be read: %s', type(exc).__name__)
        _questions_cache.update(stamp=stamp, data=data)
        return data


def detail_keys():
    """The names of the inputs that ask for the closer estimate."""
    data = cost_questions()
    return [q['key'] for q in data['questions']] + list(data.get('schedule', {}))


def questions_for_panel():
    """What the panel needs to draw the closer-estimate boxes. No sources, no notes."""
    data = cost_questions()
    out = []
    for q in data['questions']:
        typical = q.get('typical')
        if typical is None and q.get('typical_percent_of_wages') is not None:
            hint = f"typical: {q['typical_percent_of_wages']:g}% of wages"
        elif typical is None:
            hint = ''
        else:
            hint = f'typical: {typical:g}'
        out.append({'key': q['key'], 'label': q.get('label', q['key']), 'core': bool(q.get('core')),
                    'typical': typical, 'typical_percent_of_wages': q.get('typical_percent_of_wages'),
                    'low': q.get('low', 0), 'high': q.get('high', 1000000), 'hint': hint})
    schedule = data.get('schedule', {})
    fixed = data.get('fixed', {})
    return {'questions': out,
            'burden_question': BURDEN_QUESTION, 'overtime_burden_note': OVERTIME_BURDEN_NOTE,
            'standard_statement': ASSUMPTION,
            'default_straight_time_burden': DEFAULT_STRAIGHT_TIME_BURDEN,
            'default_overtime_burden': DEFAULT_OVERTIME_BURDEN,
            'average_pay_hours_per_week': schedule.get('average_pay_hours_per_week', {}).get('typical', 46),
            'payroll_taxes_percent': fixed.get('payroll_taxes_percent', 7.65),
            'unemployment_insurance_percent': fixed.get('unemployment_insurance_percent', 1.0)}


def cost_of_time(args):
    """The closer estimate. Returns a result in the same shape as cost_check(), plus the workings."""
    data = cost_questions()
    by_key = {q['key']: q for q in data['questions']}
    if not by_key:
        raise BadInput('The cost questions are not loaded on the server, so the closer estimate cannot be worked out.')
    if args.get('straight_time_burden_percent') is not None:
        raise BadInput('Give either the all-in burden rate or the details (wage, vacation, holidays and so on), not both.')
    assumed = []

    def take(key):
        q = by_key[key]
        value = _number(args, key, q.get('low', 0), q.get('high', 1000000), optional=True)
        if value is None:
            if q.get('typical') is not None:
                assumed.append(key)
            return q.get('typical')
        return value

    wage = take('hourly_wage')
    vacation = take('vacation_hours')
    recognized = take('holidays_recognized')
    worked_holidays = take('holidays_worked')
    premium_rate = take('holiday_premium')
    fmla = take('fmla_hours')
    sick = take('paid_sick_personal_hours')
    unpaid = take('unpaid_absence_hours')
    low_hours = take('lack_of_work_hours')
    retirement = take('retirement_percent')
    comp = take('workers_comp_percent')
    medical_dollars = take('medical_annual_dollars')
    bonus = take('bonus_annual_dollars')
    differential = take('shift_differential_dollars')
    if worked_holidays > recognized:
        raise BadInput('holidays_worked cannot be more than holidays_recognized.')

    schedule = data.get('schedule', {})
    days = args.get('days_per_week', schedule.get('days_per_week', {}).get('typical', 5))
    shift = args.get('shift_length', schedule.get('shift_length', {}).get('typical', 8))
    if days not in (5, 7) or isinstance(days, bool):
        raise BadInput('days_per_week must be 5 or 7.')
    if shift not in (8, 12) or isinstance(shift, bool):
        raise BadInput('shift_length must be 8 or 12.')
    if 'days_per_week' not in args:
        assumed.append('days_per_week')
    seven = days == 7
    twelve = seven and shift == 12
    pay_hours = None
    if seven:
        pay_spec = schedule.get('average_pay_hours_per_week', {})
        pay_hours = _number(args, 'average_pay_hours_per_week', pay_spec.get('low', 40), pay_spec.get('high', 60),
                            optional=True)
        if pay_hours is None:
            pay_hours = float(pay_spec.get('typical', 46))
            assumed.append('average_pay_hours_per_week')

    if wage is None and (args.get('medical_annual_dollars') is not None or bonus or differential):
        raise BadInput('A dollar figure for medical, bonus or shift differential needs the hourly wage as well.')

    # --- hours (ScheduleCostCalculator) ---
    scheduled = 2184.0 if seven else 2080.0
    closed = recognized - worked_holidays
    holiday_missed = closed * (6.0 if twelve else 6.0 if seven else 8.0)       # 7-day 8-hour: 0.75 x 8; 12-hour: 0.5 x 12
    hours_worked = scheduled - vacation - holiday_missed - fmla - sick - unpaid - low_hours
    if hours_worked < scheduled * 0.4:
        raise BadInput('The time off adds up to more than 60% of the scheduled hours. Check the hours given.')
    holiday_pay = recognized * (10.0 if twelve else 8.0)                       # 12-hour: half at 8, half at 12
    holiday_premium = worked_holidays * (6.0 if seven else 8.0) * (premium_rate - 1)
    built_in = (pay_hours / 42.0 - 1) * hours_worked if seven else 0.0
    diff_hours = (differential / wage) * (0.5 if twelve else 2.0 / 3.0) * hours_worked if (wage and differential) else 0.0
    hours_paid = hours_worked + vacation + holiday_pay + holiday_premium + built_in + diff_hours + sick
    ratio = hours_paid / hours_worked
    causes_overtime = (scheduled - hours_worked - holiday_missed - low_hours) / scheduled

    # --- burden (BurdenCalculator) ---
    fixed = data.get('fixed', {})
    payroll = float(fixed.get('payroll_taxes_percent', 7.65))
    unemployment = float(fixed.get('unemployment_insurance_percent', 1.0))
    if args.get('medical_annual_dollars') is not None:
        medical = 100.0 * medical_dollars / (wage * 2080.0)
    else:
        medical = float(by_key['medical_annual_dollars'].get('typical_percent_of_wages', 30))
        assumed.append('medical_annual_dollars')
    bonus_rate = 100.0 * bonus / (wage * 2080.0) if (wage and bonus) else 0.0
    st_burden = unemployment + payroll + retirement + comp + medical + bonus_rate
    ot_burden = payroll + retirement + comp
    if seven:                                             # fixed costs are spread over 42 hours, not 40
        st_only = unemployment + medical
        st_burden = st_only * (40.0 / 42.0) + (st_burden - st_only)

    straight_x = ratio * (1 + st_burden / 100.0)          # as a multiple of the wage
    overtime_x = 1.5 * (1 + ot_burden / 100.0)
    short_x = overtime_x - straight_x
    result = {
        'estimate': True,
        'inputs': {'hourly_wage': wage, 'straight_time_burden_percent': round(100.0 * (straight_x - 1), 1),
                   'overtime_multiplier': 1.5, 'overtime_burden_percent': round(ot_burden, 2)},
        'straight_time_burden_was_assumed': False,
        'filled_in_with_typical_values': assumed,
        'workings': {
            'schedule': f"{days}-day, {12 if twelve else 8}-hour",
            'scheduled_hours': scheduled, 'hours_worked': round(hours_worked, 1),
            'percent_of_scheduled_hours_worked': round(100.0 * hours_worked / scheduled, 1),
            'absence_that_causes_overtime_percent': round(100.0 * causes_overtime, 1),
            'hours_paid': round(hours_paid, 1), 'ratio_paid_to_worked': round(ratio, 4),
            'taxes_and_benefits_burden_percent': round(st_burden, 2),
            'overtime_burden_percent': round(ot_burden, 2),
            'all_in_straight_time_burden_percent': round(100.0 * (straight_x - 1), 1),
        },
        'overtime_premium_percent': round(100.0 * short_x / straight_x, 1),
    }
    _finish_cost_result(result, wage, straight_x, overtime_x, short_x)

    positions = _number(args, 'positions_to_cover', 1, 100000, optional=True)
    if positions is not None:
        absent = _number(args, 'absenteeism_percent', 0, 60, optional=True)
        if absent is None:
            absent = round(100.0 * causes_overtime, 1)
        hours = _number(args, 'shift_hours', 1, 24, 12.0 if twelve else 8.0)
        result['staffing'] = _staffing(positions, absent, hours, wage, straight_x, short_x)
    return result


# ---------------------------------------------------------------------------
# the tools
# ---------------------------------------------------------------------------

def _detail_schema():
    """The closer-estimate inputs of overtime_cost_check, built from the question file."""
    data = cost_questions()
    props = {}
    for q in data['questions']:
        if q['key'] == 'hourly_wage':
            continue                                        # already listed, with its own wording
        props[q['key']] = {'type': 'number', 'description': f"Optional, for the closer estimate. {q.get('label', q['key'])}."}
    if data.get('schedule'):
        props['days_per_week'] = {'type': 'integer', 'enum': [5, 7], 'description': 'Optional. 5 (default) or 7 days a week.'}
        props['shift_length'] = {'type': 'integer', 'enum': [8, 12], 'description': 'Optional. 8 (default) or 12 hour shifts.'}
        props['average_pay_hours_per_week'] = {'type': 'number', 'description': 'Optional, 7-day schedules only. Average hours paid a week, counting overtime built into the pattern.'}
    return props


def _ui_meta():
    return {'ui': {'resourceUri': PANEL_URI}}


def tool_list():
    read_only = {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False}
    return [
        {
            'name': 'overtime_start',
            'title': 'Start an overtime consultation',
            'description': ('Start an overtime consultation built on the Shiftwork Solutions shift work knowledge base '
                            '(Jim Dillingham, 35 years of shift schedule consulting for 24/7 operations). Call this '
                            'first when the user wants to understand, reduce, justify or restructure overtime in a '
                            'plant, warehouse or other shift operation. It returns how the consultation runs (a '
                            'discussion of each possible fix from several sides, not a calculation), the questions to '
                            'ask first and the topics covered, and opens the consultation panel in the chat.'),
            'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
            'annotations': dict(read_only, title='Start an overtime consultation'),
            '_meta': _ui_meta(),
        },
        {
            'name': 'overtime_search',
            'title': 'Search the shift work knowledge base',
            'description': ('Search the Shiftwork Solutions shift work knowledge base (overtime, staffing, schedules, '
                            'policies, absenteeism, how employees see all of it, changing a schedule) and return the '
                            'best matching entries in full, each with its id. Use it before answering any question in '
                            'a consultation, and answer from what it returns. When a fix is being discussed, search '
                            'once for each side of it: the employees, work in progress and warehousing, labor, cost.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'query': {'type': 'string', 'description': 'The question or topic, in plain words.', 'maxLength': 300},
                    'limit': {'type': 'integer', 'minimum': 1, 'maximum': 6, 'description': 'How many entries to return (default 4).'},
                },
                'required': ['query'], 'additionalProperties': False,
            },
            'annotations': dict(read_only, title='Search the shift work knowledge base'),
        },
        {
            'name': 'overtime_cost_check',
            'title': 'Overtime cost check',
            'description': ("Run Shiftwork Solutions' overtime cost arithmetic on the manager's own figures: the loaded "
                            'cost of a straight-time hour against an overtime hour, the adverse (avoidable) cost of being '
                            'one person short against one person over, and, when positions and absenteeism are given, what staffing to '
                            'avoid all overtime would cost. Give it either his all-in burden rate, or any of the details he '
                            'knows (wage, vacation, holidays, medical, 401k) for a closer estimate by the Cost of Time '
                            'method; what is left out is filled in with typical values. Use it for every number; do not do '
                            'this arithmetic yourself.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'straight_time_burden_percent': {'type': 'number', 'description': "The manager's all-in burden rate on straight-time wages, as a percent of the wage: vacations, holidays, benefits and payroll taxes. Most companies are between 50 and 75. Ask him for it; 65 is assumed only if he does not know."},
                    'hourly_wage': {'type': 'number', 'description': 'Optional. Base hourly wage in dollars. Without it the answer is given as a percent of the wage.'},
                    'overtime_multiplier': {'type': 'number', 'description': 'Default 1.5 (time and a half).'},
                    'overtime_burden_percent': {'type': 'number', 'description': "What is still paid on top of an overtime wage: payroll taxes, the 401k plan and workers' comp. Assumed 14; change it only if the manager gives his own figure."},
                    **_detail_schema(),
                    'positions_to_cover': {'type': 'number', 'description': 'Optional. Positions that must be filled on a shift.'},
                    'absenteeism_percent': {'type': 'number', 'description': 'Optional. Average percent of people absent on a given day.'},
                    'shift_hours': {'type': 'number', 'description': 'Optional. Hours in a shift. Default 8.'},
                },
                'required': [], 'additionalProperties': False,
            },
            'annotations': dict(read_only, title='Overtime cost check'),
        },
        {
            'name': 'overtime_present',
            'title': 'Present the advisers\' answer',
            'description': (f"Show and speak one answer in the consultation panel: {GUIDES['operations']['name']} "
                            f"({GUIDES['operations']['role']}) and {GUIDES['workforce']['name']} "
                            f"({GUIDES['workforce']['role']}) each give their view, then the decision goes back to the "
                            'manager. Call overtime_search first and pass the ids of the entries the answer rests on. '
                            'Each view is read aloud: plain speech, about 70 words, no lists or symbols. One side of '
                            'one fix is enough for one answer; the discussion carries on over several.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'question': {'type': 'string', 'maxLength': MAX_QUESTION_CHARS, 'description': "The manager's question, in a few words."},
                    'operations_view': {'type': 'string', 'maxLength': MAX_VIEW_CHARS, 'description': f"What {GUIDES['operations']['name']} says, for {GUIDES['operations']['speaks_for']}."},
                    'workforce_view': {'type': 'string', 'maxLength': MAX_VIEW_CHARS, 'description': f"What {GUIDES['workforce']['name']} says, for {GUIDES['workforce']['speaks_for']}."},
                    'your_call': {'type': 'string', 'maxLength': MAX_CALL_CHARS, 'description': 'One question that hands the decision, or the next fact needed, back to the manager.'},
                    'entry_ids': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 8, 'description': 'Ids of the knowledge base entries the answer rests on.'},
                    'not_in_knowledge_base': {'type': 'boolean', 'description': 'True only when the knowledge base does not cover the question and the answer says so.'},
                },
                'required': ['question', 'operations_view', 'workforce_view', 'your_call'], 'additionalProperties': False,
            },
            'annotations': dict(read_only, title="Present the advisers' answer"),
            '_meta': _ui_meta(),
        },
    ]


def _text_result(text, structured=None, is_error=False):
    result = {'content': [{'type': 'text', 'text': text}], 'isError': bool(is_error)}
    if structured is not None:
        result['structuredContent'] = structured
    return result


def _clean(args, name, limit, required=True):
    value = args.get(name)
    if value is None and not required:
        return ''
    if not isinstance(value, str) or not value.strip():
        raise BadInput(f'{name} is needed.')
    value = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', value).strip()
    if len(value) > limit:
        raise BadInput(f'{name} is too long: keep it under {limit} characters.')
    return value


def _guides_public():
    return {side: {'name': guide['name'], 'role': guide['role']} for side, guide in GUIDES.items()}


def call_tool(name, args):
    """Run one tool. Returns an MCP tool result. Raises KeyError for an unknown tool."""
    if not isinstance(args, dict):
        args = {}
    try:
        if name == 'overtime_start':
            kb = knowledge_base()
            count = len(kb['entries'])
            layer_note = '' if kb['counts']['private'] else ' (published material only; the field notes are not loaded)'
            op, wf = GUIDES['operations'], GUIDES['workforce']
            text = HOW_IT_RUNS.format(
                op_name=op['name'], op_role=op['role'], op_for=op['speaks_for'],
                wf_name=wf['name'], wf_role=wf['role'], wf_for=wf['speaks_for'],
                topics='\n'.join(f"- {topic['label']}" for topic in TOPICS),
                opening_questions='\n'.join(f'   - {question}' for question in OPENING_QUESTIONS),
                how_long_note=HOW_LONG_NOTE,
                fixes='\n'.join(f"   - {fix['label']}" for fix in FIXES),
                sides='\n'.join(f"   - {side['label']}: {side['covers']}" for side in SIDES),
                count=count, layer_note=layer_note, assumption=ASSUMPTION, adverse=ADVERSE_COST,
                burden_question=BURDEN_QUESTION, overtime_note=OVERTIME_BURDEN_NOTE,
                default_burden=f'{DEFAULT_STRAIGHT_TIME_BURDEN:g}',
                cost_questions='\n'.join(f"   - {q['ask']} ({q['key']})"
                                         for q in cost_questions()['questions'] if q.get('core')))
            if not count:
                return _text_result('The overtime knowledge base is not loaded on the server, so a consultation '
                                    'cannot run right now.', is_error=True)
            return _text_result(text, {'view': 'start', 'guides': _guides_public(), 'topics': TOPICS, 'entries': count,
                                       'opening_questions': OPENING_QUESTIONS, 'fixes': FIXES, 'sides': SIDES,
                                       'burden_question': BURDEN_QUESTION, 'overtime_burden_note': OVERTIME_BURDEN_NOTE,
                                       'cost_questions': questions_for_panel()})

        if name == 'overtime_search':
            query = _clean(args, 'query', 300)
            limit = args.get('limit', 4)
            if isinstance(limit, bool) or not isinstance(limit, int):
                limit = 4
            found = search(query, limit)
            if not found:
                return _text_result('The knowledge base has no entry that matches this question. '
                                    'Tell the manager it is not covered; do not answer it as Shiftwork Solutions.',
                                    {'view': 'search', 'entries': []})
            blocks = [f"[{entry['id']}] {entry['title']}\n{entry['text']}" for entry in found]
            return _text_result('\n\n---\n\n'.join(blocks),
                                {'view': 'search', 'entries': [{'id': e['id'], 'title': e['title']} for e in found]})

        if name == 'overtime_cost_check':
            wanted = set(detail_keys()) - {'hourly_wage'}      # a wage alone only turns the quick answer into dollars
            result = cost_of_time(args) if any(key in args for key in wanted) else cost_check(args)
            return _text_result(cost_check_text(result), dict(result, view='cost'))

        if name == 'overtime_present':
            question = _clean(args, 'question', MAX_QUESTION_CHARS)
            operations = _clean(args, 'operations_view', MAX_VIEW_CHARS)
            workforce = _clean(args, 'workforce_view', MAX_VIEW_CHARS)
            your_call = _clean(args, 'your_call', MAX_CALL_CHARS)
            ids = args.get('entry_ids') or []
            if not isinstance(ids, list):
                ids = []
            kb = knowledge_base()
            used, seen = [], set()
            for entry_id in ids[:8]:
                if isinstance(entry_id, str) and entry_id in kb['by_id'] and entry_id not in seen:
                    seen.add(entry_id)
                    used.append(kb['by_id'][entry_id])
            outside = args.get('not_in_knowledge_base') is True
            if not used and not outside:
                return _text_result('This answer names no knowledge base entry. Call overtime_search, answer from '
                                    'the entries it returns, and pass their ids in entry_ids. If the knowledge base '
                                    'does not cover the question, say so in the answer and set not_in_knowledge_base '
                                    'to true.', is_error=True)
            structured = {
                'view': 'present', 'question': question, 'your_call': your_call,
                'operations': dict(_guides_public()['operations'], text=operations),
                'workforce': dict(_guides_public()['workforce'], text=workforce),
                'sources': [source_line(entry) for entry in used],
                'outside_knowledge_base': bool(outside and not used),
            }
            op, wf = GUIDES['operations'], GUIDES['workforce']
            text = (f"Shown and read aloud in the panel.\n\n{op['name']} ({op['role']}): {operations}\n\n"
                    f"{wf['name']} ({wf['role']}): {workforce}\n\nYour call: {your_call}")
            return _text_result(text, structured)
    except BadInput as problem:
        return _text_result(str(problem), is_error=True)
    raise KeyError(name)


# ---------------------------------------------------------------------------
# the panel
# ---------------------------------------------------------------------------

def panel_html():
    """The panel, with the cost questions written into its script (one source: the question file)."""
    with open(PANEL_PATH, encoding='utf-8') as handle:
        page = handle.read()
    questions = json.dumps(questions_for_panel()).replace('</', '<\\/')
    return page.replace(PANEL_QUESTIONS_MARK, questions, 1)


def _panel_meta():
    # The microphone is asked for so the manager can talk; the panel still
    # works by tapping and typing where the host says no.
    return {'ui': {'permissions': {'microphone': {}}, 'prefersBorder': True}}


def resource_list():
    return [{
        'uri': PANEL_URI, 'name': 'overtime_panel', 'title': 'Overtime consultation panel',
        'description': 'The two advisers, read aloud, with a microphone and a cost check.',
        'mimeType': PANEL_MIME, '_meta': _panel_meta(),
    }]


# ---------------------------------------------------------------------------
# MCP: one JSON-RPC message in, one out
# ---------------------------------------------------------------------------

def _error(message_id, code, text):
    return {'jsonrpc': '2.0', 'id': message_id, 'error': {'code': code, 'message': text}}


def handle_message(message):
    """Answer one JSON-RPC message. Returns None for a notification."""
    if not isinstance(message, dict) or message.get('jsonrpc') != '2.0':
        return _error(message.get('id') if isinstance(message, dict) else None, -32600, 'Not a JSON-RPC 2.0 message.')
    method = message.get('method')
    if not isinstance(method, str):
        return None                                   # a response from the client: nothing to answer
    has_id = 'id' in message and message['id'] is not None
    message_id = message.get('id')
    params = message.get('params') if isinstance(message.get('params'), dict) else {}
    if not has_id:
        return None                                   # notifications (notifications/initialized and the like)

    def ok(result):
        return {'jsonrpc': '2.0', 'id': message_id, 'result': result}

    if method == 'initialize':
        asked = params.get('protocolVersion')
        return ok({
            'protocolVersion': asked if asked in SUPPORTED_PROTOCOLS else FALLBACK_PROTOCOL,
            'capabilities': {'tools': {'listChanged': False}, 'resources': {'listChanged': False, 'subscribe': False}},
            'serverInfo': {'name': SERVER_NAME, 'title': SERVER_TITLE, 'version': SERVER_VERSION},
            'instructions': ('Overtime consultations for shift operations, answered from the Shiftwork Solutions '
                             'knowledge base. Call overtime_start to begin.'),
        })
    if method == 'ping':
        return ok({})
    if method == 'tools/list':
        return ok({'tools': tool_list()})
    if method == 'tools/call':
        name = params.get('name')
        logger.info('[Overtime] tool: %s', name if isinstance(name, str) and len(name) < 40 else '?')
        try:
            return ok(call_tool(name, params.get('arguments')))
        except KeyError:
            return _error(message_id, -32602, 'Unknown tool.')
    if method == 'resources/list':
        return ok({'resources': resource_list()})
    if method == 'resources/templates/list':
        return ok({'resourceTemplates': []})
    if method == 'resources/read':
        if params.get('uri') != PANEL_URI:
            return _error(message_id, -32002, 'Resource not found.')
        try:
            text = panel_html()
        except OSError:
            return _error(message_id, -32603, 'The panel could not be read.')
        return ok({'contents': [{'uri': PANEL_URI, 'mimeType': PANEL_MIME, 'text': text, '_meta': _panel_meta()}]})
    if method == 'prompts/list':
        return ok({'prompts': []})
    return _error(message_id, -32601, 'Method not found.')


def handle_body(body):
    """
    Answer a request body (one message, or a batch). Returns (payload, status):
    payload None with 202 when there is nothing to send back.
    """
    if isinstance(body, list):
        if not body or len(body) > 20:
            return _error(None, -32600, 'An empty or oversized batch.'), 400
        answers = [answer for answer in (handle_message(item) for item in body) if answer is not None]
        return (answers, 200) if answers else (None, 202)
    answer = handle_message(body)
    return (answer, 200) if answer is not None else (None, 202)


def health():
    kb = knowledge_base()
    state = key_state()
    return {
        'ready': state == 'ok' and bool(kb['entries']) and os.path.isfile(PANEL_PATH),
        'key': state,
        'entries_public': kb['counts']['public'],
        'entries_private': kb['counts']['private'],
        'panel': os.path.isfile(PANEL_PATH),
        'cost_questions': len(cost_questions()['questions']),
        'version': SERVER_VERSION,
    }

# I did no harm and this file is not truncated
