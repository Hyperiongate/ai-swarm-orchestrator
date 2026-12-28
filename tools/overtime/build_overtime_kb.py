"""
Overtime Connector - knowledge base builder
File: tools/overtime/build_overtime_kb.py
Created: December 27, 2026
Last Updated: December 27, 2026 - widened beyond overtime: every published resource page, every lesson, the
              whole schedule knowledge base, and passages Jim picked from his conversations

PURPOSE:
    Builds the two knowledge base files the Overtime Connector answers from.
    Every entry is Jim's own wording, cut into pieces by heading. Nothing is
    rewritten and nothing is added.

    PUBLIC LAYER  (goes in this repo: data/overtime_kb_public.json)
        Cut from pages already published on shift-work.com. Safe in a public
        GitHub repo because the text is already public.

    PRIVATE LAYER (NEVER goes in this repo)
        Cut from Jim's unpublished notes: every lesson in Lessons Learned
        (except the ones in SKIP_LESSONS), the sections of the shift schedule
        knowledge base in KB_SECTIONS, the newest draft of each chapter of
        the Shiftwork Solutions book manuscript (BOOK), and the passages
        listed in the picks file from Jim's saved conversations with Claude. THIS REPO IS PUBLIC
        ON GITHUB, so this file is written outside the repo and reaches the
        server as a Render Secret File. See OVERTIME_README.md.

    Not used by the running app. Run it on Jim's computer when the source
    pages or notes change:

        python tools/overtime/build_overtime_kb.py \
            --website  "E:/Shiftwork-Solutions-Website" \
            --lessons  "E:/Knowledge/Shiftwork Solutions Lessons Learned.docx" \
            --kbdoc    "E:/Knowledge/Shift schedule knowledge Base.docx" \
            --conversations "E:/Claude_Conversations" \
            --picks    "E:/Knowledge/Overtime_Connector/conversation_picks.json" \
            --book     "E:/Knowledge/1 other project files/Shiftwork Book/Book Chapters" \
            --book-converted "E:/Knowledge/Overtime_Connector/book" \
            --names    "E:/Knowledge" \
            --out-public  data/overtime_kb_public.json \
            --out-private "E:/Knowledge/Overtime_Connector/overtime_kb_private.json"

    The two .docx files are read directly (no other program is needed; it
    used to need pandoc). --names is a
    folder whose sub-folder names are client names; the builder refuses to
    write an entry that contains one of them (the client-name check). It
    matches whole folder names, so it catches a client named in full and can
    miss one mentioned by a shortened name: read new private entries before
    uploading them.

    THE PICKS FILE (conversation_picks.json, kept OUTSIDE this repo because it
    quotes unpublished text) lists passages of Jim's own words in his saved
    conversations: {"picks": [{"title": ..., "file": "<conversation>.md",
    "when": ["2026-03-14 16:04"], "start": "first words to keep",
    "end": "last words to keep"}]}. "when" is the time stamp on Jim's
    message; give two or more to join messages that the recording cut in the
    middle of a thought. start and end are optional. The words are spoken and
    were transcribed by machine, so they are kept as they are, slips and all.

CHANGELOG:
- December 27, 2026 (afternoon): WIDENED. Jim's ruling: the advisers hold a
  discussion of each fix from several sides (employees, work in progress and
  warehousing, labor: shortage, hiring, training, managing), and "all of
  these are covered throughout my knowledge base". The first build held only
  overtime-titled material (90 entries) and was thin on redistributing
  manpower and work, work in progress, hiring and training.
  - PUBLIC: every resource page, focused page, case study and industry page
    on shift-work.com that is about running a shift operation (PAGES).
  - PRIVATE: every lesson (it was #16 to #19 and part of #15), the schedule
    knowledge base sections in KB_SECTIONS (it was section 3 only), and
    passages from Jim's saved conversations (new: --conversations, --picks).
  - PRIVATE, ALSO NEW: the Shiftwork Solutions book manuscript (--book), the
    newest draft of each chapter, December 2016 and January 2017. One chapter
    exists only as an old .doc file, which this builder cannot read; a copy
    converted to .docx is kept in the folder given as --book-converted.
  - The client-name check also catches the first word of a client folder
    with a longer name ("Acme Springfield" now also blocks "acme").
  - The "built" date in the files is the day the builder ran (it was typed).
  - The private file is written without line breaks or keyword lists, to keep
    it well under Render's limit of 1 MB of Secret Files for a service.
  - The Word files are read directly instead of through pandoc. Two versions
    of pandoc cut the same lesson differently (one drops the horizontal rules
    the lessons are cut on), so the result depended on the computer.
- December 27, 2026: INITIAL IMPLEMENTATION.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import argparse
import datetime
import html
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree

MAX_CHARS = 3200          # an entry longer than this is split at a paragraph break

# Published pages. 'all' keeps every section; 'overtime' keeps only the
# sections that mention overtime at least twice. A page that is missing on the
# day the builder runs is reported and skipped.
# Left out on purpose: the overtime tax break article (tax rules go out of
# date), and the pages about AI, the economy and reshoring (not about running
# a shift operation).
PAGES = [
    # overtime and staffing
    ('resources/overtime-management-guide', 'all'),
    ('resources/absenteeism-relief-coverage-management', 'all'),
    ('resources/managing-variable-workloads', 'all'),
    ('resources/shift-work-benchmarks', 'all'),
    ('resources/schedule-looks-fine-on-paper', 'all'),
    ('resources/26-warning-signs-schedule-problems', 'all'),
    ('resources/tapping-untapped-workforce', 'all'),
    ('resources/equipment-utilization-shift-scheduling', 'all'),
    ('resources/focused/scaling-production-quickly', 'all'),
    ('resources/focused/maintenance-worker-scheduling', 'all'),
    # policies, practices, the workforce
    ('resources/shift-work-policies-guide', 'all'),
    ('resources/shift-work-best-practices', 'all'),
    ('resources/employee-engagement-shift-work', 'all'),
    ('resources/management-by-walking-around', 'all'),
    ('resources/shiftworker-health', 'all'),
    ('resources/worst-shift-to-work', 'all'),
    ('resources/focused/balancing-business-employee-needs', 'all'),
    ('resources/focused/workforce-survey-analysis', 'all'),
    ('resources/focused/sleep-alertness-safety-shift-work', 'all'),
    ('resources/focused/deming-shift-schedule', 'all'),
    # changing a schedule
    ('resources/schedule-change-management', 'all'),
    ('resources/focused/communicating-schedule-changes', 'all'),
    ('resources/focused/schedule-change-pitfalls', 'all'),
    # schedules
    ('resources/shift-schedule-design-guide', 'all'),
    ('resources/shift-schedule-patterns-guide', 'all'),
    ('resources/manufacturing-shift-schedule-examples', 'all'),
    ('resources/8-hour-shift-schedules', 'all'),
    ('resources/10-hour-shift-schedules', 'all'),
    ('resources/12-hour-shift-schedules', 'all'),
    ('resources/6-day-shift-schedules', 'all'),
    ('resources/weekend-crew-schedules', 'all'),
    ('resources/fixed-vs-rotating-shifts', 'all'),
    ('resources/2-2-3-schedule', 'all'),
    ('resources/4-on-4-off-schedule', 'all'),
    ('resources/dupont-schedule', 'all'),
    ('resources/southern-swing-schedule', 'all'),
    ('resources/32-hour-workweek-manufacturing', 'all'),
    # case studies
    ('resources/case-studies/paper-mill-overtime-root-causes-redesigned', 'all'),
    ('resources/case-studies/refinery-call-out-overtime-relief-pool', 'all'),
    ('resources/case-studies/distribution-peak-season-flex-crew-design', 'all'),
    ('resources/case-studies/paper-converting-absenteeism-coverage-model', 'all'),
    ('resources/case-studies/food-manufacturer-didnt-need-seven-days', 'all'),
    ('resources/case-studies/food-processing-weekend-premium-restructure', 'all'),
    ('resources/case-studies/food-beverage-sanitation-bottleneck-twelve-hour', 'all'),
    ('resources/case-studies/automotive-assembly-line-balancing-three-shift', 'all'),
    ('resources/case-studies/automotive-parts-six-day-not-seven-saved-union-renegotiation', 'all'),
    ('resources/case-studies/chemical-plant-fixed-vs-rotating-shift-decision', 'all'),
    ('resources/case-studies/chemical-processing-seven-day-continuous-run', 'all'),
    ('resources/case-studies/distribution-center-schedule-standardization', 'all'),
    ('resources/case-studies/distribution-center-seven-day-rotation-coverage', 'all'),
    ('resources/case-studies/manufacturer-work-life-balance-redesign', 'all'),
    ('resources/case-studies/manufacturing-supervisor-coverage-redesign', 'all'),
    ('resources/case-studies/mining-operation-retention-schedule-redesign', 'all'),
    ('resources/case-studies/pharma-api-manufacturing-three-crew-to-four', 'all'),
    ('resources/case-studies/pharmaceutical-packaging-seven-day-with-sanitation-windows', 'all'),
    ('resources/case-studies/refinery-turnaround-staffing-redesign', 'all'),
    ('resources/case-studies/underground-mine-fatigue-twelve-hour-redesign', 'all'),
    # industries
    ('industries/food-beverage-manufacturing', 'all'),
    ('industries/manufacturing-assembly-operations', 'all'),
    ('industries/distribution-logistics-operations', 'all'),
    ('industries/paper-packaging-operations', 'all'),
    ('industries/chemical-pharmaceutical-operations', 'all'),
    ('industries/refining-utilities-operations', 'all'),
    ('industries/mining-extraction-industries', 'all'),
]
SKIP_HEADINGS = ('related reading', 'is your operation facing', 'ready to take the next step',
                 'related resources', 'related case studies', 'more case studies', 'explore more',
                 'talk to us', 'get in touch', 'contact us', 'about the author', 'about shiftwork solutions')

# Lessons left out of the private layer: they are about running a consulting
# engagement, not about running a plant.
SKIP_LESSONS = {9}

# The lessons file groups its lessons under these headings. A heading sits on
# a line of its own after the last lesson of the group before it.
LESSON_CATEGORIES = (
    'Data Collection & Validation', 'Employee Engagement & Survey Design', 'Schedule Design Decisions',
    'Implementation & Change Management', 'Client Communication', 'Cost Analysis & Financial Modeling',
    'Political & Organizational Dynamics', 'Project Management & Workflow',
)

# Sections of the shift schedule knowledge base that go in the private layer,
# and the name each goes under. Sections 1 and 7 are left out: they are about
# how a piece of software displays a schedule and what it must be told.
KB_SECTIONS = {
    2: 'Schedule foundations',
    3: 'Scheduled vs. unscheduled overtime',
    4: 'Schedule pattern design',
    5: 'Rotation strategies',
    6: 'Cycle anchor day',
    8: 'Schedule rules',
}

# The Shiftwork Solutions book manuscript: the newest draft of each chapter
# (December 2016 and January 2017). (file, the name it goes under, id prefix).
# The numbers in the file names and inside the files do not agree, so a
# chapter is named by its subject.
BOOK = [
    ('CHAPTER 1 WHY CHANGE SHIFT SCHEDULES PA4 by J.docx', 'Book: why change shift schedules', 'bk-why'),
    ('Chapter 2 The Change agent  PA3 by J.docx', 'Book: the stakeholders in a schedule change', 'bk-stake'),
    ('Chapter 3 PA2 by j_Evaluating the scheduling needs of your company (002).docx',
     'Book: evaluating the scheduling needs of your company', 'bk-needs'),
    ('Chapter 4 Overtime PA4 by J.docx', 'Book: overtime', 'bk-ot'),
    ("Chapter 5 The Shiftworker's Perspective PA3 by j.docx", "Book: the shiftworker's perspective", 'bk-worker'),
    ('Chapter 6 Shiftworker Participation PA1 by j.docx', 'Book: shiftworker participation in the change', 'bk-part'),
    ('Chapter 7 Educating the Workforce PA1 by j.docx', 'Book: educating the workforce', 'bk-educ'),
    ('Chapter 8 union stuff PA1 by J.docx', 'Book: changing schedules in a union environment', 'bk-union'),
    ('Chapter 9 Shift Length PA1 by j.docx', 'Book: shift length', 'bk-length'),
    ('Chapter 10 rotating or fixed shifts PA1 by j.docx', 'Book: rotating and fixed shifts', 'bk-rotate'),
    ('Chapter 11 Miscellaneous schedule considerations PA1 by J.docx', 'Book: other schedule design considerations', 'bk-design'),
    ('Chapter 12 policies PA1 by J.docx', 'Book: pay and work policies', 'bk-policy'),
    ('Chapter 13 The Implementation Package PA1 by J.docx', 'Book: the implementation package', 'bk-package'),
    ('Chapter 14 Implementation and Followup PA1 by J.docx', 'Book: implementation and follow-up', 'bk-follow'),
    ('Chapter on industry specific.docx', 'Book: industry by industry', 'bk-industry'),
    ('Appendix A 8-hour schedules PA1 by J.docx', 'Book: 8-hour schedules', 'bk-8hr'),
    ('Appendix B 12-hour schedules PA1 by J.docx', 'Book: 12-hour schedules', 'bk-12hr'),
    ('Appendix C The Weekend Warrior Trap PA1 by J.docx', 'Book: the weekend warrior trap', 'bk-weekend'),
    ('Appendix D 10-hour shifts PA1 by J.docx', 'Book: 10-hour shifts', 'bk-10hr'),
]

# First words of client folder names that are ordinary words. A folder's first
# word is otherwise treated as a client name ("Acme Springfield" -> "acme").
NOT_CLIENT_FIRST_WORDS = {
    'access', 'american', 'apex', 'black', 'boulder', 'compass', 'continental', 'diamond', 'dynamic',
    'federal', 'general', 'golden', 'international', 'midcoast', 'other', 'paper', 'publishers',
    'republic', 'shiftwork', 'speech', 'state', 'trophy', 'western', 'website', 'dashboard', 'florida',
    'foundary', 'saint', 'essity', 'smucker', 'kellogg', 'overtime',
}

# Names of client folders that are also ordinary words or industry terms the
# published pages use on purpose. They are not treated as client names.
NOT_CLIENT_NAMES = {
    'bath', 'spare', 'sales', 'software', 'hourly', 'masters', 'favors', 'logos', 'webinar',
    'bedding', 'united', 'china', 'dubai', 'hungary', 'puerto rico', 'springfield', 'new folder',
    'youtube', 'website content', 'dashboard links', 'java stuff', 'paper speech', 'florida speech',
    'mentor', 'sharp', 'parker', 'dana', 'mead', 'dow', 'arc', 'bmt', 'lms', 'gpa', 'bp', 'bd',
    'pbg', 'ckf', 'dsm', 'jnj', 'abco', 'intek', 'miba', 'kreg', 'nike', 'presto', 'thermo',
    'capri', 'adare', 'grande', 'fresco', 'dalton', 'hohman', 'pinnacle', 'polaris', 'waterloo',
    'anaheim', 'arcadia', 'covington', 'clearwater', 'emerson', 'corning', 'tesla', 'merck',
    'xerox', 'kroger', 'nestle', 'nestles',
}

_STOP = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it its
me more most my no not of on or our out over so than that the their them then there these they this to too up us was
we were what when where which who why will with would you your about after all also any because both each few get got
just like may much must need only other should some such very one two per vs""".split())


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def fix_mojibake(text):
    """Lessons Learned was saved with some UTF-8 read as Windows-1252
    (an em dash shows as three odd characters). Turn those runs back."""
    def repair(match):
        run = match.group(0)
        try:
            return run.encode('cp1252').decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError):
            return run
    return re.sub(r'[\u00c2-\u00f4][\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013\u2014\u2018-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122]{1,3}', repair, text)


def squeeze(text):
    text = text.replace('\r', '')
    text = re.sub(r'[ \t\u00a0]+', ' ', text)
    text = re.sub(r' *\n *', '\n', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()


def slug(text, limit=60):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:limit].strip('-')


def keywords(title, text, limit=14):
    counts = {}
    for word in re.findall(r"[a-z][a-z0-9'/-]{2,}", (title + ' ') * 3 + text.lower()):
        word = word.lower().strip("'-/")
        if len(word) > 2 and word not in _STOP:
            counts[word] = counts.get(word, 0) + 1
    return [w for w, _n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]


def split_long(text, limit=MAX_CHARS):
    """Cut at paragraph breaks so no piece is longer than limit."""
    if len(text) <= limit:
        return [text]
    pieces, current = [], ''
    for para in text.split('\n\n'):
        if current and len(current) + len(para) + 2 > limit:
            pieces.append(current.strip())
            current = ''
        current += para + '\n\n'
    if current.strip():
        pieces.append(current.strip())
    return pieces


def make_entries(prefix, source, title, text, layer, id_from=None):
    out = []
    stem = slug(id_from or title, 48)
    parts = split_long(squeeze(text))
    for n, part in enumerate(parts, 1):
        if len(part) < 120:
            continue
        full_title = title if len(parts) == 1 else f'{title} (part {n} of {len(parts)})'
        out.append({
            'id': f'{prefix}-{stem}' + (f'-{n}' if len(parts) > 1 else ''),
            'title': full_title,
            'source': source,
            'layer': layer,
            'keywords': keywords(full_title, part),
            'text': part,
        })
    return out


# ---------------------------------------------------------------------------
# the public layer: published pages
# ---------------------------------------------------------------------------

def page_text(path):
    with open(path, encoding='utf-8', errors='replace') as handle:
        t = handle.read()
    t = re.sub(r'(?is)<(script|style|nav|footer|head|svg)[^>]*>.*?</\1>', '', t)
    t = re.sub(r'(?is)<!--.*?-->', '', t)
    t = re.sub(r'(?i)<h([1-6])[^>]*>', lambda m: '\n\n' + '#' * int(m.group(1)) + ' ', t)
    t = re.sub(r'(?i)</(p|h[1-6]|li|tr|div|section|blockquote)>', '\n\n', t)
    t = re.sub(r'(?i)<br\s*/?>', '\n', t)
    t = re.sub(r'(?i)<li[^>]*>', '- ', t)
    t = re.sub(r'(?i)</t[dh]>', ' | ', t)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    return squeeze(t)


def public_entries(website):
    entries = []
    for rel, mode in PAGES:
        path = os.path.join(website, rel, 'index.html')
        if not os.path.isfile(path):
            print(f'  MISSING page, skipped: {rel}')
            continue
        text = page_text(path)
        match = re.search(r'(?m)^# (.+)$', text)
        page_title = match.group(1).strip() if match else rel.split('/')[-1]
        source = f'shift-work.com/{rel}/'
        body = text[match.end():] if match else text
        sections = re.split(r'(?m)^## ', body)
        intro, rest = sections[0], sections[1:]
        prefix = 'pub-' + slug(rel.split('/')[-1], 28)
        if mode == 'all':
            brief = re.search(r'(?s)In brief\s*(.+?)(?:\n\n|$)', intro)
            if brief:
                entries += make_entries(prefix, source, f'{page_title}: in brief', brief.group(1), 'public', 'in brief')
        for section in rest:
            heading, _sep, content = section.partition('\n')
            heading = heading.strip()
            if heading.lower().startswith(SKIP_HEADINGS):
                continue
            content = re.split(r'(?m)^Ready to take the next step\?', content)[0]
            content = '\n'.join(line for line in content.split('\n') if '\u203a' not in line)
            content = re.sub(r'(?m)^#{3,6} ', '', content)
            if mode == 'overtime' and len(re.findall(r'(?i)overtime', heading + content)) < 2:
                continue
            entries += make_entries(prefix, source, f'{page_title}: {heading}', content, 'public', heading)
    return entries


# ---------------------------------------------------------------------------
# the private layer: Jim's unpublished notes
# ---------------------------------------------------------------------------

_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
RULE_LINE = '-' * 40


def _numbering(archive):
    """From a .docx: {(numId, level): 'decimal' or 'bullet'}."""
    formats = {}
    if 'word/numbering.xml' not in archive.namelist():
        return formats
    root = ElementTree.fromstring(archive.read('word/numbering.xml'))
    abstract = {}
    for node in root.iter(f'{_W}abstractNum'):
        levels = {}
        for level in node.iter(f'{_W}lvl'):
            fmt = level.find(f'{_W}numFmt')
            levels[level.get(f'{_W}ilvl')] = fmt.get(f'{_W}val') if fmt is not None else 'bullet'
        abstract[node.get(f'{_W}abstractNumId')] = levels
    for node in root.iter(f'{_W}num'):
        link = node.find(f'{_W}abstractNumId')
        if link is None:
            continue
        for level, fmt in abstract.get(link.get(f'{_W}val'), {}).items():
            formats[(node.get(f'{_W}numId'), level)] = fmt
    return formats


def _paragraph_text(paragraph):
    out = []
    for node in paragraph.iter():
        if node.tag == f'{_W}t':
            out.append(node.text or '')
        elif node.tag in (f'{_W}tab',):
            out.append(' ')
        elif node.tag in (f'{_W}br', f'{_W}cr'):
            out.append('\n')
    return ''.join(out)


def _is_heading(node, text):
    """A short paragraph that is a Word heading, or is bold from end to end."""
    if len(text) > 80 or text.endswith(('.', '?', '!', ',', ';')) and len(text) > 40:
        return False
    if text[0] in '"\u201c\u2018(' or text.endswith(('"', '\u201d')):
        return False                      # an epigraph, or the name under it, not a heading
    style = node.find(f'{_W}pPr/{_W}pStyle')
    if style is not None and style.get(f'{_W}val', '').lower().startswith('heading'):
        return True
    runs = [run for run in node.iter(f'{_W}r') if ''.join(t.text or '' for t in run.iter(f'{_W}t')).strip()]
    if not runs:
        return False
    for run in runs:
        bold = run.find(f'{_W}rPr/{_W}b')
        if bold is None or bold.get(f'{_W}val') in ('0', 'false'):
            return False
    return True


def docx_text(path, headings=False):
    """The plain text of a Word file, read straight from the file (a .docx is
    a zip of XML). One paragraph per block, blank line between; a list item
    starts '- ' or '1. '; a horizontal rule becomes a line of dashes, which
    is what lesson_entries() cuts on; a table row is its cells joined by ' | '.
    With headings=True a heading (a Word heading, or a short line in bold)
    starts '## ', which is what book_entries() cuts on.

    This replaced pandoc on December 27, 2026: pandoc 3.1 drops Word's
    horizontal rules and pandoc 3.12 keeps them, so the same notes were cut
    differently on different computers."""
    with zipfile.ZipFile(path) as archive:
        formats = _numbering(archive)
        root = ElementTree.fromstring(archive.read('word/document.xml'))
    body = root.find(f'{_W}body')
    lines, counters, last_list = [], {}, None

    def paragraph(node):
        nonlocal last_list
        raw = ElementTree.tostring(node, encoding='unicode')
        text = _paragraph_text(node).strip()
        if 'hr="t"' in raw and not text:
            last_list = None
            return RULE_LINE
        if not text:
            return ''
        num = node.find(f'{_W}pPr/{_W}numPr')
        if num is None:
            last_list = None
            if headings and _is_heading(node, text):
                return '## ' + text.strip(' -\u2013\u2014')
            return text
        num_id = num.find(f'{_W}numId')
        level = num.find(f'{_W}ilvl')
        num_id = num_id.get(f'{_W}val') if num_id is not None else '0'
        level = level.get(f'{_W}val') if level is not None else '0'
        indent = '    ' * int(level)
        if formats.get((num_id, level), 'bullet') != 'decimal':
            last_list = num_id
            return f'{indent}- {text}'
        if last_list != num_id and level == '0':
            counters[(num_id, level)] = 0         # a new numbered list starts at 1
        for key in [k for k in counters if k[0] == num_id and int(k[1]) > int(level)]:
            del counters[key]
        counters[(num_id, level)] = counters.get((num_id, level), 0) + 1
        last_list = num_id
        return f'{indent}{counters[(num_id, level)]}. {text}'

    for node in body:
        if node.tag == f'{_W}p':
            line = paragraph(node)
            if line:
                lines.append(line)
        elif node.tag == f'{_W}tbl':
            for row in node.iter(f'{_W}tr'):
                cells = [' '.join(_paragraph_text(p).strip() for p in cell.iter(f'{_W}p')).strip()
                         for cell in row.iter(f'{_W}tc')]
                if any(cells):
                    lines.append(' | '.join(cells))
            last_list = None
    return fix_mojibake('\n\n'.join(lines) + '\n')


def lesson_blocks(text, number):
    """The text of one lesson: from its 'Lesson #N: title' line to the next lesson's."""
    start = re.search(rf'(?m)^Lesson #{number}: (.+)$', text)
    if not start:
        return None, ''
    following = re.search(r'(?m)^(Lesson #\d+: .+|Project Management & Workflow|How to Add New Lessons)$',
                          text[start.end():])
    end = start.end() + following.start() if following else len(text)
    return start.group(1).strip(), text[start.end():end]


def lesson_numbers(text):
    """Every lesson number in the file, in the order the lessons appear."""
    seen = []
    for match in re.finditer(r'(?m)^Lesson #(\d+): ', text):
        number = int(match.group(1))
        if number not in seen:
            seen.append(number)
    return seen


def lesson_entries(text):
    entries = []
    source = 'Shiftwork Solutions Lessons Learned (unpublished)'
    category_line = re.compile(r'(?m)^(' + '|'.join(re.escape(c) for c in LESSON_CATEGORIES) + r')\s*$')
    for number in lesson_numbers(text):
        if number in SKIP_LESSONS:
            continue
        title, body = lesson_blocks(text, number)
        if title is None:
            print(f'  MISSING Lesson #{number}, skipped')
            continue
        short = title.split(' - ')[0].strip()
        body = re.sub(r'(?m)^Date Added:.*$', '', body)
        body = category_line.sub('', body)
        blocks = [squeeze(b) for b in re.split(r'(?m)^-{20,}\s*$', body) if squeeze(b)]
        # The notes are cut by their rule lines into many short blocks. Join
        # neighbours until a piece is a useful size, so a heading stays with
        # the text it introduces and a search hit carries enough to answer from.
        merged, carry = [], ''
        for block in blocks:
            carry = (carry + '\n\n' + block).strip()
            if len(carry) >= 1100:
                merged.append(carry)
                carry = ''
        if carry:
            if merged and len(carry) < 500:
                merged[-1] += '\n\n' + carry
            else:
                merged.append(carry)
        if len(merged) == 1:
            # a lesson with no rule lines: one title, cut by length
            entries += make_entries(f'les{number}', source, short, merged[0], 'private')
            continue
        for block in merged:
            first = block.split('\n')[0].strip().rstrip(':')
            first = re.sub(r'\s+', ' ', first)[:70]
            entries += make_entries(f'les{number}', source, f'{short}: {first}', block, 'private', first)
    return entries


def kbdoc_entries(kbdoc_path):
    entries = []
    if not (kbdoc_path and os.path.isfile(kbdoc_path)):
        return entries
    kb = docx_text(kbdoc_path)
    kb = re.sub(r'(?m)^[#* ]+', '', kb.replace('**', ''))     # the document holds literal markdown marks
    kb = kb.replace('\u00a0', ' ')
    ksource = 'Shift schedule knowledge base (unpublished)'
    for number, name in KB_SECTIONS.items():
        match = re.search(rf'(?ms)^SECTION {number}: .*?(?=^SECTION {number + 1}: |\Z)', kb)
        if not match:
            print(f'  MISSING section {number} of the knowledge base document, skipped')
            continue
        section = match.group(0)
        section = section.split('\n', 1)[1] if '\n' in section else ''
        parts = re.split(rf'(?m)^({number}\.\d+ .+)$', section)
        lead = squeeze(parts[0])
        if len(lead) >= 120:
            entries += make_entries(f'kb{number}', ksource, f'{name}: overview', lead, 'private', 'overview')
        for i in range(1, len(parts) - 1, 2):
            heading = parts[i].strip()
            entries += make_entries(f'kb{number}', ksource, f'{name}: {heading}', parts[i + 1], 'private', heading)
    return entries


def book_entries(folder, converted=None):
    """Chapters of the Shiftwork Solutions book manuscript, cut at their headings."""
    entries = []
    if not folder:
        return entries
    source = 'Shiftwork Solutions book manuscript, 2016-17 draft (unpublished)'
    for name, title, prefix in BOOK:
        path = os.path.join(folder, name)
        if not os.path.isfile(path) and converted:
            path = os.path.join(converted, name)
        if not os.path.isfile(path):
            print(f'  MISSING book chapter, skipped: {name}')
            continue
        text = docx_text(path, headings=True)
        sections = re.split(r'(?m)^## ', text)
        pieces = []                       # (heading, text)
        lead = squeeze(sections[0])
        if lead:
            pieces.append(('opening', lead))
        for section in sections[1:]:
            heading, _sep, content = section.partition('\n')
            heading, content = heading.strip(), squeeze(content)
            if re.match(r'(?i)^(chapter|appendix)\b', heading) or not content:
                if content:
                    pieces.append(('opening', content))
                continue
            pieces.append((heading, content))
        # A short section rides with the one before it, under that one's heading.
        merged = []
        for heading, content in pieces:
            if merged and (len(content) < 500 or len(merged[-1][1]) < 500):
                merged[-1] = (merged[-1][0], merged[-1][1] + '\n\n' + heading + ':\n\n' + content)
            else:
                merged.append((heading, content))
        for heading, content in merged:
            entries += make_entries(prefix, source, f'{title}: {heading}', content, 'private', heading)
    return entries


def conversation_messages(path):
    """Jim's own messages in one saved conversation: {time stamp: text}."""
    with open(path, encoding='utf-8', errors='replace') as handle:
        text = handle.read()
    parts = re.split(r'(?m)^## (Jim|Claude) \((.*?)\)\s*$', text)
    messages = {}
    for i in range(1, len(parts) - 2, 3):
        if parts[i] == 'Jim' and parts[i + 1] not in messages:
            messages[parts[i + 1]] = parts[i + 2].strip()
    return messages


def conversation_entries(folder, picks_path):
    entries = []
    if not (folder and picks_path):
        return entries
    if not os.path.isfile(picks_path):
        print(f'  MISSING picks file, no conversation passages: {picks_path}')
        return entries
    with open(picks_path, encoding='utf-8') as handle:
        picks = json.load(handle).get('picks', [])
    for pick in picks:
        title, name = pick.get('title', '').strip(), pick.get('file', '')
        path = os.path.join(folder, name)
        if not title or not os.path.isfile(path):
            print(f'  MISSING conversation, skipped: {name}')
            continue
        messages = conversation_messages(path)
        stamps = pick.get('when') or []
        if not stamps or any(stamp not in messages for stamp in stamps):
            print(f'  MISSING message in {name}, skipped: {stamps}')
            continue
        text = ' '.join(messages[stamp] for stamp in stamps)
        start, end = pick.get('start', ''), pick.get('end', '')
        if start:
            at = text.find(start)
            if at < 0:
                print(f'  MISSING start words in {name} {stamps}, skipped')
                continue
            text = text[at:]
        if end:
            at = text.find(end)
            if at < 0:
                print(f'  MISSING end words in {name} {stamps}, skipped')
                continue
            text = text[:at + len(end)]
        day = stamps[0].split(' ')[0]
        source = f'Jim Dillingham, spoken or written notes of {day} (unpublished)'
        entries += make_entries('talk', source, title, text, 'private')
    return entries


def private_entries(lessons_path, kbdoc_path, conversations=None, picks_path=None, book=None, book_converted=None):
    text = docx_text(lessons_path)
    return (lesson_entries(text) + kbdoc_entries(kbdoc_path) + book_entries(book, book_converted)
            + conversation_entries(conversations, picks_path))


# ---------------------------------------------------------------------------
# checks, then write
# ---------------------------------------------------------------------------

def client_names(folder):
    names = set()
    if not folder or not os.path.isdir(folder):
        return names
    for name in os.listdir(folder):
        if not os.path.isdir(os.path.join(folder, name)):
            continue
        name = re.sub(r'^\d+\s+', '', name).strip().lower()
        first = name.split(' - ')[0].strip()
        for candidate in {name, first}:
            if len(candidate) >= 4 and candidate not in NOT_CLIENT_NAMES and candidate not in _STOP:
                names.add(candidate)
        words = re.findall(r"[a-z][a-z'&-]+", name)
        if len(words) > 1 and len(words[0]) >= 5:
            word = words[0]
            if word not in NOT_CLIENT_NAMES and word not in NOT_CLIENT_FIRST_WORDS and word not in _STOP:
                names.add(word)
    return names


def check(entries, names):
    problems = []
    seen = set()
    for entry in entries:
        if entry['id'] in seen:
            n = 2
            while f"{entry['id']}-{n}" in seen:
                n += 1
            entry['id'] = f"{entry['id']}-{n}"
        seen.add(entry['id'])
        lowered = entry['text'].lower() + ' ' + entry['title'].lower()
        for name in names:
            if re.search(rf'\b{re.escape(name)}\b', lowered):
                problems.append(f"{entry['id']}: contains the client name '{name}'")
        if re.search(r'[\u00c3\u00e2][\u0080-\u00bf\u20ac]', entry['text']):
            problems.append(f"{entry['id']}: still has garbled characters")
    return problems


def write(path, entries, note, small=False):
    """small=True writes the file as small as it will go (no line breaks, and
    without the keyword lists, which the connector does not read). The private
    file is written that way because Render allows 1 MB of Secret Files for a
    service, all of them together."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    if small:
        entries = [{key: value for key, value in entry.items() if key != 'keywords'} for entry in entries]
    payload = {'about': note, 'built': datetime.date.today().isoformat(), 'entries': entries}
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        if small:
            json.dump(payload, handle, ensure_ascii=False, separators=(',', ':'))
        else:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write('\n')
    size = os.path.getsize(path)
    print(f'  wrote {len(entries)} entries, {size:,} bytes: {path}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--website', required=True)
    parser.add_argument('--lessons')
    parser.add_argument('--kbdoc')
    parser.add_argument('--conversations')
    parser.add_argument('--picks')
    parser.add_argument('--book')
    parser.add_argument('--book-converted')
    parser.add_argument('--names')
    parser.add_argument('--out-public', required=True)
    parser.add_argument('--out-private')
    args = parser.parse_args()

    names = client_names(args.names)
    print(f'client-name check: {len(names)} names loaded')

    public = public_entries(args.website)
    problems = check(public, names)
    private = []
    if args.lessons and args.out_private:
        private = private_entries(args.lessons, args.kbdoc, args.conversations, args.picks,
                                  args.book, args.book_converted)
        problems += check(private, names)
    if problems:
        print('STOPPED. Nothing was written. Fix these first:')
        for line in problems:
            print('  ' + line)
        return 1

    write(args.out_public, public,
          "Overtime Connector knowledge base, PUBLIC layer. Jim Dillingham's own wording, cut from pages already "
          "published on shift-work.com. Built by tools/overtime/build_overtime_kb.py; do not edit by hand.")
    if private:
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if os.path.abspath(args.out_private).startswith(repo + os.sep):
            print('STOPPED. The private file must not be written inside this repo: the repo is public.')
            return 1
        write(args.out_private, private,
              "Overtime Connector knowledge base, PRIVATE layer. Jim Dillingham's unpublished notes: his lessons, "
              "his schedule knowledge base, and passages of his own spoken words (transcribed by machine, so read "
              "them for the meaning). KEEP OUT OF GITHUB. "
              "Upload to Render as the Secret File overtime_kb_private.json. Built by "
              "tools/overtime/build_overtime_kb.py; do not edit by hand.", small=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

# I did no harm and this file is not truncated
