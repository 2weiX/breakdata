#!/usr/bin/env python3
"""Generate the summaries/ directory: precomputed aggregates over breaks.csv + spots/.

Why: an agent asked to price a break cannot read 21k rows into context, and sampling the
raw CSV sees a biased few. These files are the full data, folded to the shape a pricing
decision needs. Deterministic, no LLM. Committed as a separate actor from the hourly
watch (the watch touches only breaks.csv and spots/, per the repo governance).

Data rules encoded here (from README):
- per-team statistics require COMPLETED + SOLD-OUT boards (sold == filled)
- RANDOM boards are lottery tickets, excluded from per-team figures entirely
- CUSTOM (player/college/mixed) and DIVISION boards are counted but not folded to teams
  in v1 (needs a player->team map; team_rollup.csv covers the Inception PYP case)
- sold counts (wn_sold_spot_count), never filled counts
- EUR throughout

    python3 tools/summaries.py [repo_dir]     # writes summaries/ in the repo

Output files:
  summaries/by_product.csv        product x format x spot_type x txn: the funnel
  summaries/team_stats.csv        per product x team over priceable completed boards
  summaries/recent_team_breaks.csv  the individual comparable breaks, newest first
  summaries/README.md             generated: how to read all of this, staleness stamp
"""
import csv
import os
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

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


def pct(values, p):
    if not values:
        return ""
    vs = sorted(values)
    k = (len(vs) - 1) * p / 100.0
    f = int(k)
    c = min(f + 1, len(vs) - 1)
    return round(vs[f] + (vs[c] - vs[f]) * (k - f), 1)


def main(repo):
    breaks_path = os.path.join(repo, "breaks.csv")
    spots_dir = os.path.join(repo, "spots")
    out_dir = os.path.join(repo, "summaries")
    os.makedirs(out_dir, exist_ok=True)
    now = datetime.now(timezone.utc)

    rows = list(csv.DictReader(open(breaks_path, newline="", encoding="utf-8")))
    for r in rows:
        r["_n_sold"] = int(r["wn_sold_spot_count"] or 0)
        r["_n_filled"] = int(r["wn_filled_break_spots"] or 0)
        r["_soldout"] = bool(r["_n_sold"]) and r["_n_sold"] == r["_n_filled"]

    # ---- by_product: the funnel per product x format x spot_type x txn -------------
    funnel = defaultdict(lambda: {"breaks": 0, "completed": 0, "soldout": 0,
                                  "priceable": 0, "take_eur": 0.0, "first": "", "last": ""})
    for r in rows:
        prod = r["product"] or "(none)"
        key = (prod, r["wn_format"], r["wn_spot_type"], r["wn_transaction_type"])
        f = funnel[key]
        f["breaks"] += 1
        if r["wn_status"] == "completed":
            f["completed"] += 1
            if r["_soldout"]:
                f["soldout"] += 1
                if r["wn_format"] == "PICK_YOUR" and r["wn_spot_type"] == "TEAM":
                    f["priceable"] += 1
        if r["take_eur"]:
            try:
                f["take_eur"] += float(r["take_eur"])
            except ValueError:
                pass
        fs = r["first_seen"] or ""
        if fs:
            f["first"] = min(f["first"], fs) if f["first"] else fs
            f["last"] = max(f["last"], fs) if f["last"] else fs
    with open(os.path.join(out_dir, "by_product.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["product", "format", "spot_type", "txn_type", "breaks", "completed",
                    "completed_soldout", "priceable_team", "take_eur_total", "first_seen", "last_seen"])
        for (prod, fmt, st, txn), f in sorted(funnel.items(), key=lambda kv: -kv[1]["breaks"]):
            w.writerow([prod, fmt, st, txn, f["breaks"], f["completed"], f["soldout"],
                        f["priceable"], round(f["take_eur"], 2), f["first"], f["last"]])

    # ---- team_stats: per product x team over the priceable completed boards --------
    # a board contributes a team observation when that team's spot(s) SOLD on it
    cutoff30 = (now - timedelta(days=30)).date().isoformat()
    cutoff90 = (now - timedelta(days=90)).date().isoformat()
    team_obs = defaultdict(list)      # (product, team) -> [(eur, date, break_id)]
    team_obs_fmt = defaultdict(list)  # (product, format, team) -> [eur per box]
    recent = []
    priceable = [r for r in rows if r["_soldout"] and r["wn_status"] == "completed"
                 and r["wn_format"] == "PICK_YOUR" and r["wn_spot_type"] == "TEAM"
                 and r["product"]]
    for r in priceable:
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
        try:
            n_boxes = float(r["boxes"] or 0) or 1.0
        except ValueError:
            n_boxes = 1.0
        date = r["first_seen"] or ""
        for team, prices in per_team.items():
            team_obs[(r["product"], team)].append(
                (statistics.mean(prices), date, r["break_id"], len(prices)))
            for p in prices:
                team_obs_fmt[(r["product"], r["wn_format"], team)].append(p / n_boxes)
            if date:
                recent.append({"break_id": r["break_id"], "product": r["product"],
                               "first_seen": date, "seller": r["seller"],
                               "team": team, "spots_sold": len(prices),
                               "avg_sold_eur": round(statistics.mean(prices), 2),
                               "title": (r["title"] or "")[:80]})

    with open(os.path.join(out_dir, "team_stats.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["product", "team", "n_breaks", "n_sold_spots", "eur_min", "eur_p25",
                    "eur_median", "eur_p75", "eur_max", "eur_avg", "last30_n", "last90_n",
                    "last_seen"])
        for (prod, team), obs in sorted(team_obs.items()):
            eurs = [o[0] for o in obs]
            dates = [o[1] for o in obs if o[1]]
            w.writerow([prod, team, len(obs), sum(o[3] for o in obs),
                        round(min(eurs), 1), pct(eurs, 25), pct(eurs, 50), pct(eurs, 75),
                        round(max(eurs), 1), round(statistics.mean(eurs), 1),
                        sum(1 for d in dates if d >= cutoff30),
                        sum(1 for d in dates if d >= cutoff90),
                        max(dates) if dates else ""])

    # ---- team_stats per format: per-box sold prices (the room's price per box) ----
    with open(os.path.join(out_dir, "team_stats_by_format.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["product", "format", "team", "n_breaks", "n_sold_spots",
                    "eur_box_min", "eur_box_p25", "eur_box_median", "eur_box_p75",
                    "eur_box_max", "eur_box_avg", "last30_n", "last90_n", "last_seen"])
        for (prod, fmt, team), eurs in sorted(team_obs_fmt.items()):
            dates = [o[1] for o in team_obs[(prod, team)] if o[1]]
            w.writerow([prod, fmt, team, len(eurs), len(eurs),
                        round(min(eurs), 1), pct(eurs, 25), pct(eurs, 50), pct(eurs, 75),
                        round(max(eurs), 1), round(statistics.mean(eurs), 1),
                        sum(1 for d in dates if d >= cutoff30),
                        sum(1 for d in dates if d >= cutoff90),
                        max(dates) if dates else ""])

    recent.sort(key=lambda x: x["first_seen"], reverse=True)
    with open(os.path.join(out_dir, "recent_team_breaks.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["break_id", "product", "first_seen", "seller",
                                           "team", "spots_sold", "avg_sold_eur", "title"])
        w.writeheader()
        for r in recent[:2000]:
            w.writerow(r)

    # ---- README -------------------------------------------------------------------
    n_priceable = len(priceable)
    products = sorted({p for p, _ in team_obs})
    with open(os.path.join(out_dir, "README.md"), "w") as fh:
        fh.write(f"""# summaries/ — generated aggregates over breaks.csv + spots/

Generated {now.isoformat(timespec='seconds')}Z by `tools/summaries.py` (deterministic, no LLM).
Regenerate after every watch run; do not hand-edit.

**Why this exists:** an agent pricing a break cannot read 21k rows, and sampling the raw
CSV sees a biased few. These files are ALL of the priceable data, folded to decision shape.

## The funnel (read this before quoting any count)

`by_product.csv` — per product × format × spot_type × transaction type. A Chrome row with
7,162 breaks does NOT mean 7,162 priceable team observations: completed ⊂ total,
sold-out ⊂ completed, and only PICK_YOUR + TEAM boards carry per-team prices.

| filter | rule (from the repo README) |
|---|---|
| status | per-unit statistics require `completed` AND sold-out (`sold == filled`) |
| format | `RANDOM` boards are lottery tickets — excluded from per-team figures |
| spot_type | `TEAM` only, in v1. `CUSTOM`/`DIVISION` counted in the funnel, not folded (needs a player→team map) |
| currency | EUR throughout; `sold` counts, never `filled` |

## team_stats.csv — the pricing table

One row per product × team over priceable completed sold-out boards: n_breaks, sold spots,
min/p25/median/p75/max/avg of the per-board team average, and 30/90-day recency counts.
**The median is the comp; the 30/90 counts say how fresh the comp is.**

## recent_team_breaks.csv — the individual comps

Newest first, capped at 2,000: break_id, product, date, seller, team, spots sold, per-board
team average, title. Use for "what did the last few Chiefs Chrome rests go for".

## Coverage as of this build

Priceable completed sold-out PICK_YOUR+TEAM boards: **{n_priceable}** across {len(products)}
products: {", ".join(products)}

Staleness: regenerate whenever breaks.csv moves (`python3 tools/summaries.py <repo>`).
""")
    print(f"summaries written: {n_priceable} priceable boards, "
          f"{len(team_obs)} product-team pairs, {len(recent)} recent rows")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
