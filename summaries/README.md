# summaries/ — generated aggregates over breaks.csv + spots/

Generated 2026-12-06T17:55:45+00:00Z by `tools/summaries.py` (deterministic, no LLM).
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

Priceable completed sold-out PICK_YOUR+TEAM boards: **401** across 20
products: Bowman, Chrome, Cosmic Chrome, Donruss, Donruss Optic, Finest, Flagship, Heritage, Holiday, Inception, Midnight, Mixed, Mixed (Topps), Mosaic, Phoenix, Prizm, Resurgence, Score, Select, Signature Class

Staleness: regenerate whenever breaks.csv moves (`python3 tools/summaries.py <repo>`).
