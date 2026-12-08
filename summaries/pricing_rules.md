# Pricing rules — when a fair price is calculable

Generated 2026-12-08T06:30:03+00:00Z by `tools/fair_price.py`. The unit is
**EUR per team per BOX** (a team spot's price divided by the boxes behind its board).
Source boards: completed, sold-out, PICK_YOUR, TEAM, product named. RANDOM never
contributes. EUR throughout.

## The calculability ladder

| label | condition | what the agent may do |
|---|---|---|
| `yes` | ≥ 5 boards for product+kind+team within 90 days | quote the per-box median as the fair price; p25-p75 as the range |
| `thin` | 2-4 boards total | show the median as a RANGE, say how thin it is; never a single number |
| `no` | 0-1 boards | no fair price exists - show the raw observations or nothing |

## Mixers

`fair(mixer) = sum over products of (boxes_of_that_product x fair_per_box(product, kind, team))`
using each product's row in `pricing_table.csv`. **A mixer is calculable only when every
component is calculable** - one `no` component blocks the whole mixer (say so, and name
the blocking row). Example: "2x Chrome Hobby + 1x Flagship Jumbo, Chiefs" =
2 x fair(Chrome, Hobby, Chiefs) + 1 x fair(Flagship, Jumbo, Chiefs).

## Cases

`fair(case) = fair_per_box x boxes_per_case` with the domain's own counts:
- half jumbo case = 4 boxes (Jumbo)
- full hobby case = 12 boxes (Hobby)
- half hobby case = 6 boxes (Hobby)
- full jumbo case = 8 boxes (Jumbo)

A case may price below its per-box sum (buyers get a volume discount). Where case-level
observations exist the measured discount belongs here; v1 does not apply one - measure first.

## Coverage of this build

Boards with a parsed box count: 252 of 440 priceable
(57%). Observations: 7347 over
1560 product+kind+team rows; CALCULABLE (`yes`): 398. Products covered:
Chrome, Cosmic Chrome, Donruss, Finest, Flagship, Heritage, Holiday, Inception, Midnight, Mixed, Prizm, Resurgence, Select, Signature Class

## Honesty rules

- Never average across box kinds silently: Hobby, Jumbo, Mega, Blaster are different
  products price-wise. The table is per kind; `mixed` rows are separate.
- Recency: the 90-day window is the default; older boards enter only when the
  window is too thin (and the row says so).
- A `no` row is a finding, not a failure: it says the market has not priced this
  combination yet. Do not invent.
