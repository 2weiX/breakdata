#!/usr/bin/env python3
"""The pricing table: one fair per-box price per product x box kind x team, plus the
rules that say exactly when it is calculable.

The normalizing idea: a team spot's price is the value of that team's cards from the
boxes behind the board - so the comparable unit is EUR per team per BOX, not per board.
A Chiefs spot in a 12x Hobby case break and one in a 2x Jumbo break are different prices
for the same object.

Inputs: breaks.csv + spots/ + tools/parse_boxes_all.py (box counts for boards where the
ledger has none). Scope: COMPLETED, SOLD-OUT (sold == filled), PICK_YOUR, TEAM, product
named. RANDOM is a lottery and is never a price source. EUR throughout.

    python3 tools/fair_price.py [repo_dir]

Writes summaries/pricing_table.csv and summaries/pricing_rules.md.
"""
import csv
import os
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_boxes_all import parse_boxes_all  # noqa: E402

TEAMS = [
    "Arizona Cardinals", "Atlanta Falcons", "Baltimore Ravens", "Buffalo Bills",
    "Carolina Panthers", "Chicago Bears", "Cincinnati Bengals", "Cleveland Browns",
    "Dallas Cowboys", "Denver Broncos", "Detroit Lions", "Green Bay Packers",
    "Houston Texans", "Indianapolis Colts", "Jacksonville Jaguars", "Kansas City Chiefs",
    "Las Vegas Raiders", "Los Angeles Chargers", "Los Angeles Rams", "Miami Dolphins",
    "Minnesota Vikings", "New England Patriots", "New Orleans Saints", "New York Giants",
    "New York Jets", "Philadelphia Eagles", "Pittsburgh Steelers", "San Francisco 49ers",
    "Seattle Seahawks", "Tampa Bay Buccaneers", "Tennessee Titans", "Washington Commanders",
]
CASES = [  # boxes per case, the domain's own rules
    ("half jumbo case", "Jumbo", 4), ("full hobby case", "Hobby", 12),
    ("half hobby case", "Hobby", 6), ("full jumbo case", "Jumbo", 8),
]
MIN_DIRECT = 5   # observations in the window for CALCULABLE
MIN_THIN = 2     # below this: not calculable, observations only
WINDOW_DAYS = 90


def pct(values, p):
    vs = sorted(values)
    k = (len(vs) - 1) * p / 100.0
    f = int(k)
    c = min(f + 1, len(vs) - 1)
    return round(vs[f] + (vs[c] - vs[f]) * (k - f), 2)


def main(repo):
    rows = list(csv.DictReader(open(os.path.join(repo, "breaks.csv"), newline="", encoding="utf-8")))
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=WINDOW_DAYS)).date().isoformat()

    priceable = [r for r in rows if r["wn_status"] == "completed" and r["wn_format"] == "PICK_YOUR"
                 and r["wn_spot_type"] == "TEAM" and r["product"]
                 and r["wn_sold_spot_count"] and r["wn_filled_break_spots"]
                 and r["wn_sold_spot_count"] == r["wn_filled_break_spots"]]

    obs = defaultdict(list)  # (product, kind, team) -> [(eur_per_box, date, break_id)]
    n_box_parsed = 0
    for r in priceable:
        count = int(r["boxes"]) if r["boxes"] else None
        kind = r["box_kind"] or None
        conf = "ledger"
        if not count:
            res = parse_boxes_all(r["title"], r["description"], r["product"])
            count, kind = res["count"], res["kind"] or res["kind"]
            conf = res["confidence"]
            if not count:
                continue
        n_box_parsed += 1
        sp = os.path.join(repo, r["spots_file"])
        if not os.path.isfile(sp):
            continue
        per_team = defaultdict(list)
        for s in csv.DictReader(open(sp, newline="", encoding="utf-8")):
            if s["state"] != "SOLD":
                continue
            team = next((t for t in TEAMS if s["spot"].startswith(t)), None)
            if team:
                try:
                    per_team[team].append(float(s["price"]))
                except ValueError:
                    pass
        if not per_team:
            continue
        date = r["first_seen"] or ""
        for team, prices in per_team.items():
            per_box = statistics.mean(prices) / count
            # mixed-kind boards are ambiguous: record under the named kind only when
            # a single kind was parsed, else under "mixed"
            kk = kind if (kind and "/" not in (r["box_kind"] or "") and "+" not in (r["box_kind"] or "")) else "mixed"
            obs[(r["product"], kk, team)].append((round(per_box, 2), date, r["break_id"]))

    out = os.path.join(repo, "summaries")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "pricing_table.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["product", "box_kind", "team", "n_boards", "eur_per_box_min",
                    "eur_per_box_median", "eur_per_box_p75", "eur_per_box_max",
                    "last90_n", "calculable", "basis"])
        n_calc = 0
        for (prod, kind, team), o in sorted(obs.items()):
            recent = [o2 for o2 in o if o2[1] >= cutoff]
            use = recent if len(recent) >= MIN_THIN else o
            eurs = [v for v, _, _ in o]
            n_win = len(recent)
            if n_win >= MIN_DIRECT:
                calc, basis = "yes", f"median of {n_win} boards in {WINDOW_DAYS}d"
            elif len(o) >= MIN_THIN:
                calc, basis = "thin", f"only {len(o)} boards total - median shown, treat as a range"
            else:
                calc, basis = "no", f"{len(o)} board(s) - observations only, no fair price"
            n_calc += calc == "yes"
            vals = [v for v, _, _ in use]
            w.writerow([prod, kind, team, len(o),
                        round(min(vals), 2), pct(vals, 50), pct(vals, 75), round(max(vals), 2),
                        n_win, calc, basis])

    n_obs = sum(len(o) for o in obs.values())
    prods = sorted({p for p, _, _ in obs})
    with open(os.path.join(out, "pricing_rules.md"), "w") as fh:
        fh.write(f"""# Pricing rules — when a fair price is calculable

Generated {now.isoformat(timespec='seconds')}Z by `tools/fair_price.py`. The unit is
**EUR per team per BOX** (a team spot's price divided by the boxes behind its board).
Source boards: completed, sold-out, PICK_YOUR, TEAM, product named. RANDOM never
contributes. EUR throughout.

## The calculability ladder

| label | condition | what the agent may do |
|---|---|---|
| `yes` | ≥ {MIN_DIRECT} boards for product+kind+team within {WINDOW_DAYS} days | quote the per-box median as the fair price; p25-p75 as the range |
| `thin` | 2-{MIN_DIRECT - 1} boards total | show the median as a RANGE, say how thin it is; never a single number |
| `no` | 0-{MIN_THIN - 1} boards | no fair price exists - show the raw observations or nothing |

## Mixers

`fair(mixer) = sum over products of (boxes_of_that_product x fair_per_box(product, kind, team))`
using each product's row in `pricing_table.csv`. **A mixer is calculable only when every
component is calculable** - one `no` component blocks the whole mixer (say so, and name
the blocking row). Example: "2x Chrome Hobby + 1x Flagship Jumbo, Chiefs" =
2 x fair(Chrome, Hobby, Chiefs) + 1 x fair(Flagship, Jumbo, Chiefs).

## Cases

`fair(case) = fair_per_box x boxes_per_case` with the domain's own counts:
""" + "\n".join(f"- {label} = {n} boxes ({kind})" for label, kind, n in CASES) + f"""

A case may price below its per-box sum (buyers get a volume discount). Where case-level
observations exist the measured discount belongs here; v1 does not apply one - measure first.

## Coverage of this build

Boards with a parsed box count: {n_box_parsed} of {len(priceable)} priceable
({100 * n_box_parsed // max(len(priceable), 1)}%). Observations: {n_obs} over
{len(obs)} product+kind+team rows; CALCULABLE (`yes`): {n_calc}. Products covered:
{", ".join(prods)}

## Honesty rules

- Never average across box kinds silently: Hobby, Jumbo, Mega, Blaster are different
  products price-wise. The table is per kind; `mixed` rows are separate.
- Recency: the {WINDOW_DAYS}-day window is the default; older boards enter only when the
  window is too thin (and the row says so).
- A `no` row is a finding, not a failure: it says the market has not priced this
  combination yet. Do not invent.
""")
    print(f"pricing table: {len(obs)} product+kind+team rows, {n_calc} calculable, "
          f"box counts on {n_box_parsed}/{len(priceable)} priceable boards")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
