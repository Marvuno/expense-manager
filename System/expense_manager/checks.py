"""Build the review queue: things a person should look at. Nothing here changes data."""
from collections import defaultdict

ORDER = {"high": 0, "medium": 1, "low": 2}


def review(rows, cfg):
    q = []
    big = cfg["settings"]["large_transaction_hkd"]

    def add(p, issue, r, hint):
        if issue == "Possible Duplicate" and r["rule_status"] == "confirmed":
            return  # you said this one is real
        q.append((p, issue, r["raw_id"], r["date"], r["account"], r["raw_amount"], r["raw_category"],
                  r["raw_subcategory"], r["description"], hint))

    groups = defaultdict(list)
    for r in rows:
        groups[(r["account"], r["date"], r["time"], r["raw_amount"], r["raw_category"], r["raw_subcategory"], r["description"])].append(r)
        if r["account"] not in cfg["accounts"]:
            add("high", "New Account", r, "This account is new. Add it to config/accounts.csv so it counts.")
        if r["group"] == "Uncategorised":
            add("high", "New Category", r, "This category is new. Add it to config/category_map.csv.")
        if r["rule_status"] == "MISMATCH":
            add("high", "Correction No Longer Fits", r, "You changed this in the app, so the old correction was skipped. Please update config/overrides.csv.")
        if r["rule_status"] == "assumed":
            add("medium", "We Made an Assumption", r, r["note"] + ". Does that sound right?")
        if r["status"] == "future":
            add("medium", "Dated in the Future", r, "This will count once the date arrives.")
        # Small old paybacks cannot be traced any more, so only large ones are listed.
        if r["flow"] == "repayment" and r["allocation"] == "unallocated" and abs(r["signed_hkd"]) >= big:
            add("medium", "Large Payback, Reason Unknown", r, "Do you remember what this was for? If not, leave it.")
        if r["flow"] == "transfer" and not any(
                s is not r and s["flow"] == "transfer" and s["account"] == r["account"] and s["date"] == r["date"]
                and abs(s["signed_hkd"] + r["signed_hkd"]) < 0.01 for s in rows):
            add("medium", "Transfer With No Match", r, "The two sides of this transfer do not match, so your net worth moved for no clear reason.")
        if r["trip_basis"] == "suggested":
            add("low", "Best Guess at a Trip", r, f"Paid before a trip, so it was linked to {cfg['trips'][r['trip_id']]['trip_name']}.")
        if r["group"] == "Travel" and not r["trip_id"] and r["in_totals"]:
            add("low", "Not Linked to a Trip", r, "Which trip was this for? You can link it in config/overrides.csv.")
        if r["flow"] == "expense" and r["in_totals"] and abs(r["signed_hkd"]) >= big and not r["description"] and not r["rule_status"]:
            add("medium", "Large Payment, No Description", r, "Do you remember what this was? A short description would help.")
        if r["flow"] == "income" and r["signed_hkd"] < 0:
            add("medium", "Negative Income", r, "This looks like money you gave away. Should it be an expense?")
        if r["fx_basis"] == "guessed from rate":
            add("low", "Best Guess at a Currency", r, f"The app did not save the currency. It looks like {r['orig_amount']:g} {r['orig_currency']}.")
    for g in groups.values():
        if len(g) > 1 and g[0]["time"] != "00:00":
            for r in g[1:]:
                add("medium", "Possible Duplicate", r, f"Same time, amount and category as #{g[0]['raw_id']}. Did you enter it twice?")
        elif len(g) > 1:
            for r in g[1:]:
                add("low", "Possible Duplicate", r, f"Same day, amount and category as #{g[0]['raw_id']}. Did you enter it twice?")
    # A record restored by CSV import has no time, so also compare it with timed records on the same day.
    days = defaultdict(list)
    for r in rows:
        days[(r["account"], r["date"], r["raw_amount"], r["raw_category"], r["raw_subcategory"], r["description"])].append(r)
    for g in days.values():
        blank, timed = [r for r in g if r["time"] == "00:00"], [r for r in g if r["time"] != "00:00"]
        if blank and timed:
            for r in blank:
                add("medium", "Possible Duplicate", r, f"Same day, amount and category as #{timed[0]['raw_id']}. Did you enter it twice?")
    q.sort(key=lambda x: (ORDER[x[0]], x[1], x[3]))
    return q
