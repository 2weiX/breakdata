"""Parse the Inception box count and box kind out of a board's title and description.

Only the INCEPTION quantity, never the total of a mixer: a spot on
"1x Inception + 6x Chrome Blaster" is backed by one Inception box, not seven.
"""
import re

YEAR  = r'(?:19|20)\d{2}'
NOTSEQ = r'(?<![#\d.,])'          # "#2 Inception ..." is a show number, not a quantity
BOXN  = r'box(?:es|er|en)?'
FILL  = r'(?:\s*(?:x|×|-|\*)\s*|\s+)(?:(?:' + YEAR + r'|topps|nfl|football|the)\s+)*'
INC   = r'inception'

EXPLICIT = [
    # "3x Inception", "2 x NFL Inception", "1 X 2026 Inception", "2-2026 TOPPS INCEPTION"
    re.compile(NOTSEQ + r'(\d{1,2})' + FILL + INC, re.I),
    # "3 BOXER INCEPTION", "4 Boxer Inception"
    re.compile(NOTSEQ + r'(\d{1,2})\s*' + BOXN + r'\s+(?:' + YEAR + r'\s+|topps\s+|nfl\s+)*' + INC, re.I),
    # "Inception Football 1 Box Break", "Inception ... 8 Boxes", "Inception 1xBoxer", "1-box"
    re.compile(INC + r'(?:\s*(?:' + YEAR + r'|football|nfl|hobby|fdi|topps|true|rtb|pyt|pyp|break|[-–|,])\s*)*?'
               + NOTSEQ + r'(\d{1,2})\s*(?:x\s*)?' + BOXN, re.I),
]
HALFCASE = re.compile(r'half\s*case', re.I)
CASE     = re.compile(r'\b(?:full\s+)?case\b', re.I)
# a singular box noun with no count at all: "Inception ... Hobby Box" means one box
SINGULAR = re.compile(INC + r'(?:[^.|]{0,40}?)\b(?:hobby\s*)?box\b(?!es)', re.I)

KINDS = [('FDI', r'\bfdi\b'), ('Jumbo', r'\bjumbo\b'), ('Mega', r'\bmega\b'),
         ('Value', r'\bvalue\b'), ('Blaster', r'\bblaster'), ('Hanger', r'\bhanger\b'),
         ('Fat Pack', r'fat\s*pack'), ('Hobby', r'hobby')]

OTHERPROD = re.compile(r'chrome|midnight|flagship|heritage|donruss|prizm|mosaic|holiday'
                       r'|bowman|panini|select|obsidian|finest|optic', re.I)


def _qty(s):
    """Best Inception quantity in one string, or None. Explicit counts beat case words.

    On a mixer, only a count welded to the word Inception counts. "4 Boxer Inception,
    Midnight, Chrome" is four boxes of which Inception is one; reading 4 as the Inception
    count would quadruple the pot behind every spot. So when another product is named,
    accept only the strict "Nx Inception" form and leave the rest blank for a human.
    """
    if not s:
        return None
    pats = EXPLICIT[:1] if OTHERPROD.search(s) else EXPLICIT
    hits = [int(m.group(1)) for p in pats for m in p.finditer(s)
            if 1 <= int(m.group(1)) <= 24]
    if hits:
        return max(hits)                      # "2 Boxer mit 2x Inception" -> 2, never 4
    if not re.search(INC, s, re.I):
        return None
    if OTHERPROD.search(s):                   # a mixer's case/box words are not Inception's
        return None
    if HALFCASE.search(s):                    # must be tested before CASE
        return 4
    if CASE.search(s):
        return 8
    if SINGULAR.search(s):
        return 1
    return None

def _kind(s):
    """Box kind of the INCEPTION box, not of whatever else a mixer carries.

    "2x INCEPTION Hobby + 1x FLAGSHIP Value Box" is Hobby: the Value belongs to the
    Flagship. So take the kind word NEAREST to the word Inception, scanning forward
    first, and stop at the next product name so a mixer's other box cannot leak in.
    """
    if not s:
        return None
    OTHERPROD = re.compile(r'chrome|midnight|flagship|heritage|donruss|prizm|mosaic|holiday'
                           r'|bowman|panini|select|obsidian|finest|optic', re.I)
    for m in re.finditer(INC, s, re.I):
        tail = s[m.end(): m.end() + 40]
        cut = OTHERPROD.search(tail)          # do not read past the next product
        if cut:
            tail = tail[:cut.start()]
        best = None
        for name, pat in KINDS:
            k = re.search(pat, tail, re.I)
            if k and (best is None or k.start() < best[0]):
                best = (k.start(), name)
        if best:
            return best[1]
        head = s[max(0, m.start() - 26): m.start()]
        cut = None
        for c in OTHERPROD.finditer(head):
            cut = c                            # last other product before Inception
        if cut:
            head = head[cut.end():]
        best = None
        for name, pat in KINDS:
            for k in re.finditer(pat, head, re.I):
                if best is None or k.start() > best[0]:
                    best = (k.start(), name)
        if best:
            return best[1]
    return None


def parse(title, description):
    """Return (boxes, box_kind, source)."""
    t, d = title or '', description or ''
    qt, qd = _qty(t), _qty(d)
    # take the richer of the two, never the sum (method doc, section 5)
    if qt is not None and qd is not None:
        boxes, src = (qt, 'title') if qt >= qd else (qd, 'description')
    elif qt is not None:
        boxes, src = qt, 'title'
    elif qd is not None:
        boxes, src = qd, 'description'
    else:
        boxes, src = None, None
    kind = _kind(t) or _kind(d)
    return boxes, kind, src
