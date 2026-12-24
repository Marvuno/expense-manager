"""Apply the rules. Input: raw app rows. Output: one clean dict per row."""
import hashlib, re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

FX = re.compile(r"(?<!\S)([\d.,]+)\s*([A-Z]{3})\s*=\s*([\d.,]+)\s*([A-Z]{3})(?!\S)")
# Used only when the app kept a foreign amount but lost the currency code.
FX_GUESS = {"JPY": (0.045, 0.060), "VND": (0.00027, 0.00034), "USD": (7.7, 8.1)}
FRACTIONS = (1, 1 / 2, 1 / 3, 2 / 3, 1 / 4, 3 / 4)


# Short codes typed in the app's description: #Trip, @Person, *Months
CODE_TRIP, CODE_PERSON, CODE_MONTHS = re.compile(r"(?:^|(?<=\s))#(\w[\w-]*)"), re.compile(r"(?:^|(?<=\s))@(\w[\w-]*)"), re.compile(r"(?:^|(?<=\s))\*(\d{1,2})(?=\s|$)")
ON_THE_GROUND = {"Trip Food", "Trip Groceries", "Self-Driving", "Local Transport", "Trip Activities", "Trip Shopping"}


def slug(x):
    return re.sub(r"[\W_]+", "", x.lower())


def read_codes(text):
    """'Hotel #Osaka @Ray *3' -> ('Hotel', 'Osaka', 'Ray', 3)"""
    trip, people, months = CODE_TRIP.search(text), CODE_PERSON.findall(text), CODE_MONTHS.search(text)
    for c in (CODE_TRIP, CODE_PERSON, CODE_MONTHS):
        text = c.sub("", text)
    n = int(months[1]) if months else 0
    return " ".join(text.split()), trip[1] if trip else "", ", ".join(people), n if n > 1 else ""


def num(x):
    return float(str(x).replace(",", ""))


def original_money(row, amount, currency):
    """Return (original amount, currency, fx note basis)."""
    m = FX.search(row["description"])
    if m:
        return num(m[1]), m[2], "description"
    ref = row["reference_number"]
    if ref and amount:
        try:
            rate = amount / num(ref)
        except (ValueError, ZeroDivisionError):
            return amount, currency, ""
        for ccy, (lo, hi) in FX_GUESS.items():
            if lo <= rate <= hi:
                return num(ref), ccy, "guessed from rate"
    return amount, currency, ""


def clean_rows(raw, cfg, as_of):
    out = []
    for r in raw:
        r = {k: (v.strip() if isinstance(v, str) else v if v is not None else "") for k, v in r.items()}
        acc = cfg["accounts"].get(r["account"]) or {
            "role": "unknown", "currency": "HKD", "rate_to_hkd": "1", "timezone": cfg["settings"]["timezone"], "trip_id": ""}
        rule = cfg["categories"].get((r["category"].lower(), r["subcategory"].lower())) or {
            "flow": "income" if r["category"] == "Income" else "expense",
            "group": "Uncategorised", "category": "Uncategorised", "nature": ""}
        when = datetime.fromtimestamp(r["expensed"] / 1000, timezone.utc).astimezone(ZoneInfo(acc["timezone"]))
        amount = num(r["amount"])
        hkd = amount * float(acc["rate_to_hkd"])
        orig, ccy, fx_basis = original_money(r, amount, acc["currency"])
        fx = FX.search(r["description"])
        desc = r["description"].replace(fx[0], "").strip() if fx else r["description"]
        desc, tag, person, months = read_codes(desc)
        t = {
            "raw_id": r["_id"], "date": when.date().isoformat(), "time": when.strftime("%H:%M"),
            "account": r["account"], "flow": rule["flow"], "group": rule["group"], "category": rule["category"],
            "nature": rule["nature"], "scope": "work" if r["status"] == "Work" else "personal",
            "description": desc, "person": person, "app_status": r["status"], "_tag": tag,
            "payment_method": r["payment_method"],
            "signed_hkd": round(hkd if r["category"] == "Income" else -hkd, 2),
            "orig_amount": orig, "orig_currency": ccy, "fx_basis": fx_basis,
            "is_refund": int(rule["flow"] == "expense" and amount < 0),
            "trip_id": acc["trip_id"], "trip_basis": "ledger" if acc["trip_id"] else "",
            "allocation": "", "spread_start": when.strftime("%Y-%m") if months else "", "spread_months": months, "rule_status": "", "note": "",
            "in_totals": int(acc["role"] == "primary"), "status": "actual",
            "raw_category": r["category"], "raw_subcategory": r["subcategory"], "raw_amount": amount,
            "raw_hash": hashlib.sha1(repr([r[k] for k in ("account", "amount", "category", "subcategory",
                        "description", "expensed", "status")]).encode()).hexdigest()[:12],
            "_income_side": r["category"] == "Income",
        }
        o = cfg["overrides"].get(r["_id"])
        if o:
            if o["expect_amount"] and abs(abs(num(o["expect_amount"])) - abs(amount)) > 0.005:
                t["rule_status"] = "MISMATCH"  # the app row changed, so the correction is not applied
            else:
                for col, key in (("set_date", "date"), ("set_flow", "flow"), ("set_group", "group"),
                                 ("set_category", "category"), ("set_scope", "scope"),
                                 ("spread_start", "spread_start"), ("spread_months", "spread_months")):
                    if o[col]:
                        t[key] = o[col]
                if o["set_trip"]:
                    t["trip_id"], t["trip_basis"] = "" if o["set_trip"] == "none" else o["set_trip"], "override"
                if t["flow"] == "repayment" and o["set_group"]:
                    t["allocation"] = "override"
                if o["exclude"] or t["flow"] == "rollover":
                    t["in_totals"] = 0
                t["rule_status"], t["note"] = o["status"], o["note"]
        if t["date"] > as_of:
            t["status"], t["in_totals"] = "future", 0
        # Reimbursement is only used for the firm, so it counts as a work claim even if the status is forgotten.
        if t["flow"] == "repayment" and r["subcategory"].lower().startswith("reimbursement") and t["date"] >= "2025-01-01":
            t["scope"] = "work"
        if t["flow"] == "repayment" and t["scope"] == "work":
            t["group"], t["category"], t["allocation"] = "Work Claims", "Claims Paid Back", "work"
        out.append(t)
    assign_trips(out, cfg)
    allocate_repayments(out, cfg)
    return out


def tagged_trips(rows, cfg):
    """Link rows marked #Trip. A new name makes a new trip; its dates come from the spending around it."""
    known = {}
    for t in cfg["trips"].values():
        known.setdefault(slug(t["trip_id"]), t["trip_id"])
        known.setdefault(slug(t["trip_name"]), t["trip_id"])
    made = {}
    for r in rows:
        if r["_tag"] and r["trip_basis"] != "override":
            key = slug(r["_tag"])
            if key not in known:
                known[key] = made[key] = "tag-" + key
                cfg["trips"][made[key]] = {"trip_id": made[key], "trip_name": re.sub(r"(?<=\D)20\d\d$", "", r["_tag"]).replace("_", " ").strip(), "start_date": "",
                                           "end_date": "", "currency": "", "name_source": "tag"}
            r["trip_id"], r["trip_basis"] = known[key], "tag"
    ground = sorted({r["date"] for r in rows if r["in_totals"] and r["category"] in ON_THE_GROUND and not r["trip_id"]})
    for tid in made.values():
        days = sorted({r["date"] for r in rows if r["trip_id"] == tid and r["category"] in ON_THE_GROUND})
        if not days:
            continue  # only bookings so far
        lo, hi = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
        for d in map(date.fromisoformat, ground):
            if 0 <= (d - hi).days <= 2:
                hi = d
        for d in map(date.fromisoformat, reversed(ground)):
            if 0 <= (lo - d).days <= 2:
                lo = d
        cfg["trips"][tid].update(start_date=lo.isoformat(), end_date=hi.isoformat())


COUNTRY = {"JPY": "Japan", "KRW": "South Korea", "TWD": "Taiwan", "CNY": "Mainland China", "MOP": "Macau", "THB": "Thailand",
           "VND": "Vietnam", "MYR": "Malaysia", "SGD": "Singapore", "AUD": "Australia", "NZD": "New Zealand", "GBP": "UK",
           "EUR": "Europe", "USD": "US", "PHP": "Philippines", "IDR": "Indonesia", "DKK": "Denmark", "CHF": "Switzerland"}


def find_trips(rows, cfg):
    """No input needed: travel spending on nearby days is a trip. The currency names the country when it can."""
    listed = [t for t in cfg["trips"].values() if t["start_date"]]
    ground = sorted((r for r in rows if r["in_totals"] and r["category"] in ON_THE_GROUND and not r["trip_id"]
                     and not any(t["start_date"] <= r["date"] <= t["end_date"] for t in listed)), key=lambda r: r["date"])
    groups = []
    for r in ground:
        if groups and (date.fromisoformat(r["date"]) - date.fromisoformat(groups[-1][-1]["date"])).days <= 2:
            groups[-1].append(r)
        else:
            groups.append([r])
    for g in groups:
        if len(g) < 4:
            continue
        lo, hi = g[0]["date"], g[-1]["date"]
        money = [r["orig_currency"] for r in g if r["orig_currency"] in COUNTRY]
        place = COUNTRY[max(set(money), key=money.count)] if money else "Trip"
        month = date.fromisoformat(lo).strftime("%b %Y")
        cfg["trips"]["auto-" + lo] = {"trip_id": "auto-" + lo, "trip_name": f"{place} {month}", "start_date": lo, "end_date": hi,
                                      "currency": money[0] if money else "", "name_source": "auto" if money else "place unknown"}


def spread_family(rows, cfg):
    """A large family contribution is a prepayment. Early in the year it covers that year; later, the months left."""
    for r in rows:
        if (r["category"] == "Family Contribution" and -r["signed_hkd"] >= cfg["settings"]["prepaid_family_above_hkd"]
                and not r["spread_months"] and not r["rule_status"]):
            y, m = int(r["date"][:4]), int(r["date"][5:7])
            start = (y, 1) if m <= 2 else (y + 1, 1) if m == 12 else (y, m + 1)
            r["spread_start"], r["spread_months"] = f"{start[0]}-{start[1]:02d}", 13 - start[1]


def assign_trips(rows, cfg):
    tagged_trips(rows, cfg)
    find_trips(rows, cfg)
    spread_family(rows, cfg)
    trips = [t for t in cfg["trips"].values() if t["start_date"]]
    ahead = cfg["settings"]["trip_booking_lookahead_days"]
    for r in rows:
        if r["trip_id"] or r["trip_basis"] or r["group"] != "Travel" or r["flow"] != "expense":
            continue
        for t in trips:
            if t["start_date"] <= r["date"] <= t["end_date"]:
                r["trip_id"], r["trip_basis"] = t["trip_id"], "dates"
                break
        else:  # paid before a trip: suggest the next one
            limit = (date.fromisoformat(r["date"]) + timedelta(days=ahead)).isoformat()
            nxt = [t for t in trips if r["date"] < t["start_date"] <= limit]
            if nxt and r["signed_hkd"] < 0:
                r["trip_id"], r["trip_basis"] = min(nxt, key=lambda t: t["start_date"])["trip_id"], "suggested"


def allocate_repayments(rows, cfg):
    """Friends' paybacks sat in Income. Net each against the expense it repays, only when the match is clear."""
    days = cfg["settings"]["repayment_match_days"]
    spend = [r for r in rows if r["flow"] == "expense" and r["signed_hkd"] < 0 and r["in_totals"] and r["scope"] == "personal"]
    for r in rows:
        if r["flow"] != "repayment" or r["allocation"] or not r["in_totals"] or r["group"] != "Unmatched Paybacks":
            continue
        d1 = date.fromisoformat(r["date"])
        hits = []
        for e in spend:
            gap = (d1 - date.fromisoformat(e["date"])).days
            if 0 <= gap <= days and any(abs(r["signed_hkd"] + e["signed_hkd"] * f) <= 0.02 for f in FRACTIONS):
                hits.append(e)
        if len(hits) == 1:
            r["group"], r["category"], r["nature"] = hits[0]["group"], hits[0]["category"], hits[0]["nature"]
            r["allocation"] = f"matched to {hits[0]['raw_id']}"
        else:
            r["allocation"] = "unallocated"
