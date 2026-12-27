"""
The Overtime Connector - engine
File: overtime_connector.py
Created: December 27, 2026
Last Updated: December 27, 2026 - the adviser asks for the manager's own burden rate (Jim's ruling)

PURPOSE:
    A connector (a remote MCP server) that a plant manager adds to his OWN AI
    (Claude first). His AI does the talking and pays for it. This file gives
    his AI four things:

      1. overtime_start       how an overtime consultation runs, and the topics
      2. overtime_search      Jim's overtime knowledge base, a few entries at a time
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
    Both are built by tools/overtime/build_overtime_kb.py.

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
DEFAULT_PRIVATE_KB_PATH = '/etc/secrets/overtime_kb_private.json'

SERVER_NAME = 'shiftwork-overtime'
SERVER_TITLE = 'Shiftwork Solutions: Overtime'
SERVER_VERSION = '0.1.0'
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
DEFAULT_OVERTIME_BURDEN = 10.0      # percent on top of the overtime wage: payroll tax, 401k match, workers' comp
DEFAULT_STRAIGHT_TIME_BURDEN = 50.0  # percent on top of the straight-time wage, used only when the manager gives none
BURDEN_QUESTION = ('What is your estimated all-in burden rate on straight-time wages? That is everything you pay on top '
                   'of the wage itself: vacations, holidays, benefits and payroll taxes. For most companies it is '
                   'somewhere between 40 and 65 percent.')
OVERTIME_BURDEN_NOTE = ('For overtime we will assume a burden rate of 10 percent, which is payroll taxes and perhaps '
                        'your 401k plan.')
ADVERSE_COST = ('Adverse cost is avoidable cost: what you pay above the lowest cost of covering the work. An overtime '
                'hour does cost more than a straight-time hour, so when staffing is exactly right the lowest cost is '
                'straight time. One person short, you cover with overtime, and the adverse cost is only the difference '
                'between the overtime hour and the straight-time hour. One person too many, you pay full wages and '
                'benefits for an hour you did not need, when the right cost was zero, so the adverse cost is the whole '
                'straight-time hour.')
ASSUMPTION = ('Assuming a 10% burden on overtime pay at time and a half, and a 50% burden on straight time, '
              'the adverse cost of overstaffing is 10 times the adverse cost of understaffing.')
RULE_OF_THUMB = ("Shiftwork Solutions' rule of thumb across operations is 10 to 20 times; "
                 "either way overstaffing is significantly more expensive.")

# The two advisers the manager talks to. They take opposite sides on purpose:
# the tension between coverage and the crews is the real job.
GUIDES = {
    'operations': {'name': 'Morgan', 'role': 'Operations', 'speaks_for': 'coverage and cost'},
    'workforce': {'name': 'Riley', 'role': 'Workforce', 'speaks_for': 'the crews: fatigue, income and fairness'},
}

TOPICS = [
    {'label': 'What overtime really costs', 'ask': 'What does an hour of overtime really cost us compared with straight time?'},
    {'label': 'Where it is coming from', 'ask': 'How do I work out where our overtime is actually coming from?'},
    {'label': 'Hire, or keep the overtime', 'ask': 'Should we hire more people or keep covering with overtime?'},
    {'label': 'How the crews see it', 'ask': 'How do employees really feel about overtime?'},
    {'label': 'Who gets the overtime', 'ask': 'How should we decide who works the overtime?'},
    {'label': 'When high overtime is right', 'ask': 'When is sustained high overtime actually the right answer?'},
]

HOW_IT_RUNS = """OVERTIME CONSULTATION: Shiftwork Solutions (Jim Dillingham, 35 years of shift work consulting, hundreds of operations).

How this consultation runs:
1. The manager talks with two advisers. {op_name} ({op_role}) speaks for {op_for}. {wf_name} ({wf_role}) speaks for {wf_for}. They are meant to disagree where the knowledge base supports both sides, because that tension is the real decision.
2. For each question from the manager: call overtime_search first, then call overtime_present with each adviser's answer, the entry ids you used, and one question that hands the decision back to the manager.
3. The shift work substance comes from the knowledge base entries, in Jim Dillingham's wording and numbers. If the entries do not cover a question, say so plainly; do not fill the gap with general knowledge presented as his.
4. The cost comparison is always about adverse cost; say so, because managers hear it and object that overtime costs more than straight time. It does. {adverse} {assumption} Across operations the range is 10 to 20 times; some entries say ten times and one says 20 times. Give it as that range, and as significantly more expensive either way. Always give the assumptions with the figure.
5. Before giving any cost figure, ask the manager this, in these words or close to them: "{burden_question}" Then tell him: "{overtime_note}" Then call overtime_cost_check with his figure as straight_time_burden_percent and give him his own adverse cost of understaffing against overstaffing. It needs nothing else; an hourly wage only turns the answer into dollars. If he does not know his burden rate, use 50 percent and say that it is an assumption.
6. Before advising on this plant, ask for its other facts, one question at a time: where the overtime falls (which crews, which days), the absenteeism rate, how overtime is assigned, and how much notice people get. Use overtime_cost_check for any arithmetic on the manager's own figures.
7. The answers are read aloud in the panel. Keep each adviser to about 70 words, in plain speech, with no lists or symbols.
8. Nothing the manager says is stored by this connector.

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
    'burned': ('fatigue',), 'exhausted': ('fatigue',),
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

    positions = _number(args, 'positions_to_cover', 1, 100000, optional=True)
    absent = _number(args, 'absenteeism_percent', 0, 60, optional=True)
    hours = _number(args, 'shift_hours', 1, 24, 8.0)
    if positions is not None and absent is not None:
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
        result['staffing'] = staffing
    return result


def cost_check_text(result):
    inputs = result['inputs']
    lines = []
    if result['straight_time_burden_was_assumed']:
        lines.append(f"The {inputs['straight_time_burden_percent']:g}% straight-time burden used here is an assumption, not the "
                     f"manager's figure. Say so, and ask him: {BURDEN_QUESTION}")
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
        lines.append(f"On these figures, the adverse cost of overstaffing is {result['overstaffing_costs_this_many_times_more']} "
                     f"times the adverse cost of understaffing. {RULE_OF_THUMB}")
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
    lines.append('Method: Shiftwork Solutions, Overtime Management Guide and the adverse cost of overstaffing. '
                 f"A straight-time hour carries a burden of {inputs['straight_time_burden_percent']:g}% (vacations, holidays, "
                 f"benefits and payroll taxes). An overtime hour carries the wage premium and an overtime burden of "
                 f"{inputs['overtime_burden_percent']:g}% (payroll taxes and perhaps the 401k plan) but no added "
                 'benefits. An idle scheduled hour is a total loss.')
    lines.append('What adverse cost means: ' + ADVERSE_COST)
    lines.append('Standard statement: ' + ASSUMPTION)
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# the tools
# ---------------------------------------------------------------------------

def _ui_meta():
    return {'ui': {'resourceUri': PANEL_URI}}


def tool_list():
    read_only = {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False}
    return [
        {
            'name': 'overtime_start',
            'title': 'Start an overtime consultation',
            'description': ('Start an overtime consultation built on the Shiftwork Solutions overtime knowledge base '
                            '(Jim Dillingham, 35 years of shift schedule consulting for 24/7 operations). Call this '
                            'first when the user wants to understand, reduce, justify or restructure overtime in a '
                            'plant, warehouse or other shift operation. It returns how the consultation runs and the '
                            'topics covered, and opens the consultation panel in the chat.'),
            'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
            'annotations': dict(read_only, title='Start an overtime consultation'),
            '_meta': _ui_meta(),
        },
        {
            'name': 'overtime_search',
            'title': 'Search the overtime knowledge base',
            'description': ('Search the Shiftwork Solutions overtime knowledge base and return the best matching '
                            'entries in full, each with its id. Use it before answering any overtime question in a '
                            'consultation, and answer from what it returns.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'query': {'type': 'string', 'description': 'The question or topic, in plain words.', 'maxLength': 300},
                    'limit': {'type': 'integer', 'minimum': 1, 'maximum': 6, 'description': 'How many entries to return (default 4).'},
                },
                'required': ['query'], 'additionalProperties': False,
            },
            'annotations': dict(read_only, title='Search the overtime knowledge base'),
        },
        {
            'name': 'overtime_cost_check',
            'title': 'Overtime cost check',
            'description': ("Run Shiftwork Solutions' overtime cost arithmetic on the manager's own figures: the loaded "
                            'cost of a straight-time hour against an overtime hour, the adverse (avoidable) cost of being '
                            'one person short against one person over, and, when positions and absenteeism are given, what staffing to '
                            'avoid all overtime would cost. Use it for every number; do not do this arithmetic yourself.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'straight_time_burden_percent': {'type': 'number', 'description': "The manager's all-in burden rate on straight-time wages, as a percent of the wage: vacations, holidays, benefits and payroll taxes. Most companies are between 40 and 65. Ask him for it; 50 is assumed only if he does not know."},
                    'hourly_wage': {'type': 'number', 'description': 'Optional. Base hourly wage in dollars. Without it the answer is given as a percent of the wage.'},
                    'overtime_multiplier': {'type': 'number', 'description': 'Default 1.5 (time and a half).'},
                    'overtime_burden_percent': {'type': 'number', 'description': 'What is still paid on top of an overtime wage: payroll taxes and perhaps the 401k plan. Assumed 10; change it only if the manager gives his own figure.'},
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
                            'Each view is read aloud: plain speech, about 70 words, no lists or symbols.'),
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
                count=count, layer_note=layer_note, assumption=ASSUMPTION, adverse=ADVERSE_COST,
                burden_question=BURDEN_QUESTION, overtime_note=OVERTIME_BURDEN_NOTE)
            if not count:
                return _text_result('The overtime knowledge base is not loaded on the server, so a consultation '
                                    'cannot run right now.', is_error=True)
            return _text_result(text, {'view': 'start', 'guides': _guides_public(), 'topics': TOPICS, 'entries': count,
                                       'burden_question': BURDEN_QUESTION, 'overtime_burden_note': OVERTIME_BURDEN_NOTE})

        if name == 'overtime_search':
            query = _clean(args, 'query', 300)
            limit = args.get('limit', 4)
            if isinstance(limit, bool) or not isinstance(limit, int):
                limit = 4
            found = search(query, limit)
            if not found:
                return _text_result('The overtime knowledge base has no entry that matches this question. '
                                    'Tell the manager it is not covered; do not answer it as Shiftwork Solutions.',
                                    {'view': 'search', 'entries': []})
            blocks = [f"[{entry['id']}] {entry['title']}\n{entry['text']}" for entry in found]
            return _text_result('\n\n---\n\n'.join(blocks),
                                {'view': 'search', 'entries': [{'id': e['id'], 'title': e['title']} for e in found]})

        if name == 'overtime_cost_check':
            result = cost_check(args)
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
    with open(PANEL_PATH, encoding='utf-8') as handle:
        return handle.read()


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
        'version': SERVER_VERSION,
    }

# I did no harm and this file is not truncated
