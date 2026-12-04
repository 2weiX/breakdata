#!/usr/bin/env python3
"""Per-product box counts and kinds from a board's title + description, all products.

Generalizes tools/parse_boxes.py (which is Inception-only and is used by the hourly
watch - left untouched on purpose). Same discipline: only the NAMED product's quantity,
never a mixer's total. "4x Hobby & 1x Delight" on a Chrome board does not make 5 Chrome
Hobby boxes.

    from parse_boxes_all import parse_boxes_all
    parse_boxes_all(title, description, product) -> {"count": int|None, "kind": str|None,
                                                     "per_kind": {kind: n}, "confidence": "high"|"low"}

Confidence: high when a count is bound to the named product explicitly ("10 Boxer Topps
Chrome", "12x Hobby" with product in the title), low when it is inferred (single count,
single kind, product named elsewhere).
"""
import re

YEAR = r"(?:19|20)\d{2}"
NOTSEQ = r"(?<![#\d.,])"          # "#2 Inception" is a show number, not a quantity
PRODUCTS = {
    "Chrome":     r"chrome",
    "Flagship":   r"flagship",
    "Midnight":   r"midnight",
    "Inception":  r"inception",
    "Heritage":   r"heritage",
    "Donruss":    r"donruss",
    "Optic":      r"\boptic\b",
    "Prizm":      r"prizm",
    "Absolute":   r"absolute",
    "Score":      r"\bscore\b",
    "Bowman":     r"bowman",
    "Phoenix":    r"phoenix",
    "Illusions":  r"illusions",
    "Clearly":    r"clearly",
    "Prestige":   r"prestige",
    "Rookies & Stars": r"rookies\s*&?\s*stars",
    "Gridiron":   r"gridiron",
    "Luminance":  r"luminance",
    "XR":         r"\bxr\b",
}
BOXN = r"box(?:es|en|er)?"
FILL = r"(?:\s*(?:x|×|-|\*| stk\.?)\s*|\s+)(?:(?:" + YEAR + r"|topps|nfl|football|the)\s*)*"
KINDS = [("FDI", r"\bfdi\b"), ("Jumbo", r"\bjumbo\b"), ("Mega", r"\bmega\b"),
         ("Value", r"\bvalue\b"), ("Blaster", r"\bblaster"), ("Hanger", r"\bhangers?\b"),
         ("Fat Pack", r"fat\s*pack"), ("Hobby", r"\bhobby\b"), ("Breaker", r"\bbreakers?\b"),
         ("Delight", r"\bdelight\b"), ("Retail", r"\bretail\b")]
KIND_RES = [(k, re.compile(p, re.I)) for k, p in KINDS]

# count followed by kind (strong binding): "4x Jumbo", "3 Stk. Chrome MEGA", "12x Hobby"
COUNT_KIND = re.compile(NOTSEQ + r"(\d{1,2})\s*(?:x|×|-|\*| stk\.?)\s+([a-zäöüß]+)", re.I)
# kind followed by count in brackets: "Flagship Mega (10x)", "Jumbo (4x)"
KIND_COUNT = re.compile(r"\b([A-Za-z]{3,})\s*\(?\s*(\d{1,2})\s*x\b", re.I)
# count followed by box noun (the count binds to the following product mention)
COUNT_BOX = re.compile(NOTSEQ + r"(\d{1,2})\s*" + BOXN, re.I)
# count + product directly: "8 x Topps Chrome", "5x Flagship"
COUNT_PROD = None  # built after PRODUCTS below
# cases: domain rules (the doc's own examples: half jumbo case = 4x Jumbo,
# full hobby case = 12x Hobby, half hobby case = 6x Hobby)
CASES = [
    (re.compile(r"half\s*case\b.{0,30}?\bjumbo\b|\bjumbo\b.{0,30}?half\s*case", re.I), "Jumbo", 4),
    (re.compile(r"full\s*case\b.{0,30}?\bhobby\b|\bhobby\b.{0,30}?full\s*case", re.I), "Hobby", 12),
    (re.compile(r"half\s*case\b.{0,30}?\bhobby\b|\bhobby\b.{0,30}?half\s*case", re.I), "Hobby", 6),
    (re.compile(r"full\s*case\b.{0,30}?\bjumbo\b|\bjumbo\b.{0,30}?full\s*case", re.I), "Jumbo", 8),
]


def kinds_in(text):
    return [k for k, rx in KIND_RES if rx.search(text)]


COUNT_PROD = re.compile(NOTSEQ + r"(\d{1,2})\s*(?:x|×)\s+(?:" + YEAR + r"\s+|topps\s+|nfl\s+)*"
                        + r"[a-z]+", re.I)


def parse_boxes_all(title, description, product):
    text = " ".join(filter(None, [title or "", description or ""]))
    if not text:
        return {"count": None, "kind": None, "per_kind": {}, "confidence": "low"}
    prod_word = None
    for name, pat in PRODUCTS.items():
        if re.search(pat, text, re.I):
            prod_word = name
            break
    # the product argument wins when the text names several (board classification is
    # the hand-applied truth; the text may name a mixer's second product)
    named = product or prod_word

    per_kind = {}
    count = None
    for m in COUNT_KIND.finditer(text):
        n = int(m.group(1))
        if not (1 <= n <= 40):
            continue
        kw = m.group(2).lower()
        kind = next((k for k, rx in KIND_RES if rx.search(kw)), None)
        if kind:
            per_kind[kind] = per_kind.get(kind, 0) + n
    for m in KIND_COUNT.finditer(text):
        n = int(m.group(2))
        if not (1 <= n <= 40):
            continue
        kind = next((k for k, rx in KIND_RES if rx.fullmatch(m.group(1), re.I) or rx.search(m.group(1))), None)
        if kind and kind not in per_kind:
            per_kind[kind] = n
    if not per_kind:
        for case_rx, kind, n in CASES:
            if case_rx.search(text):
                per_kind[kind] = n
                break
    if not per_kind:
        m = COUNT_PROD.search(text)
        if m and 1 <= int(m.group(1)) <= 40:
            count = int(m.group(1))  # count bound to the product, kind unknown
    count = sum(per_kind.values()) if per_kind else count

    kind = None
    if per_kind and len(per_kind) == 1:
        kind = next(iter(per_kind))
    elif not per_kind:
        ks = kinds_in(text)
        if len(ks) == 1:
            kind = ks[0]
        # count bound via a box noun anywhere ("2 Boxer PYT Flagship": 2 boxes, kind
        # unstated), or a bare Nx before the product ("8 x Topps Chrome")
        m = COUNT_BOX.search(text)
        if m and 1 <= int(m.group(1)) <= 40:
            count = int(m.group(1))
        else:
            mx = re.search(NOTSEQ + r"(\d{1,2})\s*(?:x|×)\s+" + (PRODUCTS.get(named, r"chrome") if named else r"[a-z]+"), text, re.I)
            count = int(mx.group(1)) if mx and 1 <= int(mx.group(1)) <= 40 else None

    confidence = "low"
    if count and per_kind:
        confidence = "high"
    elif count and kind:
        confidence = "high" if named else "low"
    elif kind:
        confidence = "low"
    return {"count": count, "kind": kind, "per_kind": dict(per_kind), "confidence": confidence}
