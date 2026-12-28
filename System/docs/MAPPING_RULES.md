# Mapping Rules

For anyone, or any AI, changing this project. These are the owner's decisions, so do not change them without asking.
How to record entries is in `ENTRY_GUIDE.md`. This file explains how they are read.

## Principles

1. **Follow the app.** Use its categories and subcategories exactly as written. Do not rename, merge or invent any.
2. **Correct things in the app, not here.** The owner exports a CSV, edits it and imports it back. Importing updates the original record.
3. **Never guess when it is unclear.** Leave it unmapped.
4. **Keep typing to a minimum.** Do not add lists, dates or fields to maintain.
5. **Old mapping mistakes are accepted.** Do not go back and force them right.
6. The backup `.db` is only read, never changed.

## Money

| Term | Meaning |
|---|---|
| Earned | Everything under Income in the app, including Pensions, P&L, Reimbursement, Account Transfer, Revaluation and Rewards |
| Spent | Everything else, including payments with the Work status |
| Savings | Earned minus Spent. It equals the change in net worth |
| Net Worth Change | Savings divided by net worth at the start of the period. Blank if that was zero or less |

- A refund is a negative expense. It lowers its own category and is shown in brackets, such as (345). Brackets mean refunds only; other negatives use a minus sign.
- Left out of totals: records dated in the future, memo accounts in `config/accounts.csv`, and rows excluded or marked `rollover` in `config/overrides.csv`.
- `build.py` stops if the clean total does not match the app's balance. Keep that check.

## Travel

1. **What counts as travel:** the owner does not treat a one-day trip as travel. Those stay in normal categories with no tag. Past records do not always follow this, and that is fine.
2. **The tag decides the trip:** `#Guilin2026` in the description. All records with the same tag are one trip, even if there were two visits that year. A tag also beats an older correction in `config/overrides.csv`.
3. **The year in the tag is the year of the trip,** not of the payment. `#Guangzhou2027` paid in December 2026 belongs to 2027. Without a year, the payment's year is used.
4. **One tag can cover several places:** `#TokyoBusan2024` is one trip with two dots on the map. Its cost is never split by place.
5. **Untagged Travel payments,** in this order (`clean.py`):
   - inside the known dates of a past trip in `config/trips.csv`: joins that trip
   - in a run of travel payments, with gaps of up to 2 days, that holds exactly one trip: joins that trip
   - two trips in the same run: stays unmapped
   - flights and trains (Main Transport): never joined through a run, because they are often for another trip
   - anything else: stays unmapped
6. **No trip dates or durations on the dashboard,** not even estimates. No average cost per trip. The owner removed them, and also decided against reading dates from Notion.
   - Lists are grouped by year, so the year is not repeated after the name. With All years, it is added in charts and tables only when the same name appears in two years.
   - Two trips to the same places in one year are one entry.
7. **Exchange (`#Exchange2023`):** spending inside Denmark, including the dormitory, is living expense. Only travel outside Denmark is part of the trip. The cost of each city was not kept, so the map shows every place with one total. Copenhagen is on the map because the owner lived there.

A tag can also be used on a payment outside the Travel category. It then counts in that trip, but keeps its own category in Spent.

## Map

`places.py` splits a tag at its capital letters and looks for each place in this order: `config/places.csv` (the owner's own), `map/regions.csv`, `map/cities.csv` (largest first).
A name can have several lines in `config/places.csv`, as `Exchange` does. Trips with no known place are listed under the map.

## Dashboard Preferences

- One offline HTML file built from `template.html`. No internet needed.
- The same file is used on a phone, where nothing may scroll sideways except the year bar. Under 760 px, Monthly Statement shows only the totals by month, and Trip Statement is hidden because each trip already shows its categories.
- Titles and labels in Title Case. Plain sentences for notes.
- No comparison with last year on Overview or in category details. Year by year history belongs on the Net Worth page.
- Show shares in percent. No savings rate; use Net Worth Change.
- Tabs: Overview, Travels, Net Worth, Records. "To Check" is a small link that hides when empty.

## What the Config Files Still Do

| File | Use |
|---|---|
| `category_map.csv` | Groups records for the clean database and the checks, and marks which income rows are investment results or paybacks. It does not name anything on the dashboard |
| `overrides.csv` | Corrections to single records. Skipped if the amount in the app has changed |
| `trips.csv` | Past trips. Their dates only help to place untagged payments and are not shown. New trips are not added here |
| `places.csv` | Extra places for the map |

## Before You Finish a Change

Run `python -m unittest discover tests` inside `System`, then check that Earned minus Spent still equals the net worth change for every year.
Update this file when a rule changes. Keep real amounts and names of people out of it.
