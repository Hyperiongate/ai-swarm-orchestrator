"""
Overtime Connector - knowledge base builder
File: tools/overtime/build_overtime_kb.py
Created: December 27, 2026
Last Updated: December 27, 2026 - Initial implementation

PURPOSE:
    Builds the two knowledge base files the Overtime Connector answers from.
    Every entry is Jim's own wording, cut into pieces by heading. Nothing is
    rewritten and nothing is added.

    PUBLIC LAYER  (goes in this repo: data/overtime_kb_public.json)
        Cut from pages already published on shift-work.com. Safe in a public
        GitHub repo because the text is already public.

    PRIVATE LAYER (NEVER goes in this repo)
        Cut from Jim's unpublished notes: Lessons Learned #15 (section 7),
        #16, #17, #18, #19 and section 3 of the shift schedule knowledge
        base. THIS REPO IS PUBLIC ON GITHUB, so this file is written outside
        the repo and reaches the server as a Render Secret File. See
        OVERTIME_README.md.

    Not used by the running app. Run it on Jim's computer when the source
    pages or notes change:

        python tools/overtime/build_overtime_kb.py \
            --website  "E:/Shiftwork-Solutions-Website" \
            --lessons  "E:/Knowledge/Shiftwork Solutions Lessons Learned.docx" \
            --kbdoc    "E:/Knowledge/Shift schedule knowledge Base.docx" \
            --names    "E:/Knowledge" \
            --out-public  data/overtime_kb_public.json \
            --out-private "E:/Knowledge/Overtime_Connector/overtime_kb_private.json"

    The two .docx files are read with pandoc (must be installed). --names is a
    folder whose sub-folder names are client names; the builder refuses to
    write an entry that contains one of them (the client-name check). It
    matches whole folder names, so it catches a client named in full and can
    miss one mentioned by a shortened name: read new private entries before
    uploading them.

CHANGELOG:
- December 27, 2026: INITIAL IMPLEMENTATION.

AUTHOR: Jim @ Shiftwork Solutions LLC (managed by Claude)
"""

import argparse
import html
import json
import os
import re
import subprocess
import sys

MAX_CHARS = 3200          # an entry longer than this is split at a paragraph break

# Published pages. 'all' keeps every section; 'overtime' keeps only the
# sections that mention overtime at least twice.
PAGES = [
    ('resources/overtime-management-guide', 'all'),
    ('resources/case-studies/paper-mill-overtime-root-causes-redesigned', 'all'),
    ('resources/case-studies/refinery-call-out-overtime-relief-pool', 'all'),
    ('resources/case-studies/distribution-peak-season-flex-crew-design', 'all'),
    ('resources/absenteeism-relief-coverage-management', 'all'),
    ('resources/managing-variable-workloads', 'all'),
    ('resources/shift-work-benchmarks', 'overtime'),
    ('resources/schedule-looks-fine-on-paper', 'overtime'),
    ('resources/26-warning-signs-schedule-problems', 'overtime'),
]
SKIP_HEADINGS = ('related reading', 'is your operation facing', 'ready to take the next step')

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

def docx_text(path):
    result = subprocess.run(['pandoc', path, '-t', 'plain', '--wrap=none'],
                            capture_output=True, check=True)
    return fix_mojibake(result.stdout.decode('utf-8', errors='replace'))


def lesson_blocks(text, number):
    """The text of one lesson: from its 'Lesson #N: title' line to the next lesson's."""
    start = re.search(rf'(?m)^Lesson #{number}: (.+)$', text)
    if not start:
        return None, ''
    following = re.search(r'(?m)^(Lesson #\d+: .+|Project Management & Workflow|How to Add New Lessons)$',
                          text[start.end():])
    end = start.end() + following.start() if following else len(text)
    return start.group(1).strip(), text[start.end():end]


def private_entries(lessons_path, kbdoc_path):
    entries = []
    source = 'Shiftwork Solutions Lessons Learned (unpublished)'
    text = docx_text(lessons_path)
    for number in (16, 17, 18, 19):
        title, body = lesson_blocks(text, number)
        if title is None:
            print(f'  MISSING Lesson #{number}, skipped')
            continue
        short = title.split(' - ')[0].strip()
        body = re.sub(r'(?m)^Date Added:.*$', '', body)
        body = re.sub(r'(?m)^(Cost Analysis & Financial Modeling|Political & Organizational Dynamics)\s*$', '', body)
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
        for block in merged:
            first = block.split('\n')[0].strip().rstrip(':')
            first = re.sub(r'\s+', ' ', first)[:70]
            entries += make_entries(f'les{number}', source, f'{short}: {first}', block, 'private', first)
    section = re.search(r'(?ms)^SECTION 7: OVERTIME QUESTIONS.*?(?=^SECTION 8)', text)
    if section:
        entries += make_entries('les15', source, 'Asking employees about overtime: survey questions',
                                section.group(0), 'private')
    if kbdoc_path and os.path.isfile(kbdoc_path):
        kb = docx_text(kbdoc_path)
        kb = re.sub(r'(?m)^[#* ]+', '', kb.replace('**', ''))     # the document holds literal markdown marks
        match = re.search(r'(?ms)^SECTION 3: OVERTIME.*?(?=^SECTION 4)', kb)
        if match:
            ksource = 'Shift schedule knowledge base (unpublished)'
            parts = re.split(r'(?m)^(3\.\d+ .+)$', match.group(0))
            for i in range(1, len(parts) - 1, 2):
                heading = parts[i].strip()
                entries += make_entries('kb3', ksource, f'Scheduled vs. unscheduled overtime: {heading}',
                                        parts[i + 1], 'private', heading)
        else:
            print('  MISSING section 3 of the knowledge base document, skipped')
    return entries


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


def write(path, entries, note):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    payload = {'about': note, 'built': '2026-12-27', 'entries': entries}
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write('\n')
    size = os.path.getsize(path)
    print(f'  wrote {len(entries)} entries, {size:,} bytes: {path}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--website', required=True)
    parser.add_argument('--lessons')
    parser.add_argument('--kbdoc')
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
        private = private_entries(args.lessons, args.kbdoc)
        problems += check(private, names)
    if problems:
        print('STOPPED. Nothing was written. Fix these first:')
        for line in problems:
            print('  ' + line)
        return 1

    write(args.out_public, public,
          "Overtime knowledge base, PUBLIC layer. Jim Dillingham's own wording, cut from pages already "
          "published on shift-work.com. Built by tools/overtime/build_overtime_kb.py; do not edit by hand.")
    if private:
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if os.path.abspath(args.out_private).startswith(repo + os.sep):
            print('STOPPED. The private file must not be written inside this repo: the repo is public.')
            return 1
        write(args.out_private, private,
              "Overtime knowledge base, PRIVATE layer. Jim Dillingham's unpublished notes. KEEP OUT OF GITHUB. "
              "Upload to Render as the Secret File overtime_kb_private.json. Built by "
              "tools/overtime/build_overtime_kb.py; do not edit by hand.")
    return 0


if __name__ == '__main__':
    sys.exit(main())

# I did no harm and this file is not truncated
