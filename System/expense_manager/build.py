"""Build data/clean/expense_manager.db from the newest backup."""
import sqlite3, sys
from collections import Counter
from datetime import date, datetime

from . import dashboard, load
from .checks import review
from .clean import clean_rows

COLS = """raw_id INTEGER PRIMARY KEY, date TEXT, time TEXT, account TEXT, flow TEXT, "group" TEXT, category TEXT, nature TEXT,
scope TEXT, description TEXT, person TEXT, app_status TEXT, payment_method TEXT, signed_hkd REAL, orig_amount REAL, orig_currency TEXT, fx_basis TEXT,
is_refund INTEGER, trip_id TEXT, trip_basis TEXT, allocation TEXT, spread_start TEXT, spread_months TEXT, rule_status TEXT,
note TEXT, in_totals INTEGER, status TEXT, raw_category TEXT, raw_subcategory TEXT, raw_amount REAL, raw_hash TEXT"""
NAMES = [c.strip().split()[0].strip('"') for c in COLS.replace("\n", " ").split(",")]

VIEWS = """
CREATE VIEW v_spending AS
  SELECT *, substr(date,1,7) AS month, substr(date,1,4) AS year, -signed_hkd AS spend_hkd FROM transactions
  WHERE in_totals=1 AND scope='personal' AND flow IN ('expense','repayment');
CREATE VIEW v_monthly AS
  SELECT substr(date,1,7) AS month,
    round(sum(CASE WHEN flow='income' AND category<>'Pension' THEN signed_hkd ELSE 0 END),2) AS cash_income,
    round(sum(CASE WHEN category='Pension' THEN signed_hkd ELSE 0 END),2) AS mpf,
    round(-sum(CASE WHEN flow IN ('expense','repayment') AND scope='personal' THEN signed_hkd ELSE 0 END),2) AS personal_spending,
    round(-sum(CASE WHEN flow IN ('expense','repayment') AND scope='work' THEN signed_hkd ELSE 0 END),2) AS work_claims_net,
    round(sum(CASE WHEN flow='investment' THEN signed_hkd ELSE 0 END),2) AS investment_pl,
    round(sum(CASE WHEN flow IN ('opening','adjustment','transfer') THEN signed_hkd ELSE 0 END),2) AS balance_entries,
    round(sum(signed_hkd),2) AS net_change
  FROM transactions WHERE in_totals=1 GROUP BY 1;
CREATE VIEW v_net_worth AS
  SELECT month, net_change, round(sum(net_change) OVER (ORDER BY month),2) AS book_net_worth FROM v_monthly;
CREATE VIEW v_trips AS
  SELECT t.trip_id, t.trip_name, t.start_date, t.end_date,
    round(-sum(CASE WHEN x.in_totals=1 THEN x.signed_hkd ELSE 0 END),2) AS cost_hkd,
    round(-sum(CASE WHEN x.in_totals=0 THEN x.signed_hkd ELSE 0 END),2) AS memo_detail_hkd, count(x.raw_id) AS items
  FROM trips t LEFT JOIN transactions x ON x.trip_id=t.trip_id AND x.flow IN ('expense','repayment') GROUP BY 1;
"""


def month_add(ym, n):
    y, m = map(int, ym.split("-"))
    k = y * 12 + m - 1 + n
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def smoothed(rows):
    """Monthly spending with prepaid items spread over the months they cover."""
    out = Counter()
    for r in rows:
        if r["in_totals"] and r["scope"] == "personal" and r["flow"] in ("expense", "repayment"):
            n = int(r["spread_months"] or 1)
            start = r["spread_start"] or r["date"][:7]
            for i in range(n):
                out[(month_add(start, i), r["group"], r["category"])] += -r["signed_hkd"] / n
    return [(m, g, c, round(v, 2)) for (m, g, c), v in sorted(out.items())]


def reconcile(raw, rows, cfg):
    """The clean book must equal the app's own balance, less only the rows left out on purpose."""
    primary = {a for a, v in cfg["accounts"].items() if v["role"] == "primary"}
    app = sum(float(r["amount"]) * (1 if r["category"] == "Income" else -1) for r in raw if r["account"] in primary)
    left_out = sum(r["signed_hkd"] for r in rows if r["account"] in primary and not r["in_totals"])
    clean = sum(r["signed_hkd"] for r in rows if r["in_totals"])
    return round(app, 2), round(left_out, 2), round(clean, 2), abs(app - left_out - clean) < 1.0


def main(root=load.ROOT):
    cfg = load.load_config(root)
    src = load.newest_backup(cfg["settings"])
    raw = load.read_backup(src)
    key = load.backup_key(src)[0]
    as_of = f"{key[:4]}-{key[4:6]}-{key[6:]}" if key else date.today().isoformat()
    rows = clean_rows(raw, cfg, as_of)
    app, left_out, clean, ok = reconcile(raw, rows, cfg)
    if len(rows) != len(raw) or not ok:
        raise SystemExit(f"STOPPED: totals do not tie out (app {app}, left out {left_out}, clean {clean}). Old output kept.")

    # A fresh download has none of these yet
    for folder in ("data/clean", "data/manual", "review"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    balances = root / "data" / "manual" / "balances.csv"
    if not balances.exists():
        load.write_csv(balances, ["date", "place", "type", "balance_hkd", "note"], [])
    out = root / "data" / "clean" / "expense_manager.db"
    old = {}
    if out.exists():
        con = sqlite3.connect(out)
        old = dict(con.execute("SELECT raw_id, raw_hash FROM transactions"))
        last = con.execute("SELECT as_of FROM build_info").fetchone()[0]
        con.close()
        if last > as_of:
            raise SystemExit(f"The newest backup found ({as_of}) is older than the one already used ({last}). Old output kept.")
    new = {r["raw_id"]: r for r in rows}
    changes = [("added", i) for i in new if old and i not in old] + [("removed", i) for i in old if i not in new] + \
              [("edited", i) for i in new if i in old and old[i] != new[i]["raw_hash"]]

    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.execute(f"CREATE TABLE transactions ({COLS})")
    con.executemany(f"INSERT INTO transactions VALUES ({','.join('?' * len(NAMES))})", [[r[n] for n in NAMES] for r in rows])
    con.execute("CREATE INDEX ix_date ON transactions(date)")
    con.execute("CREATE TABLE trips (trip_id TEXT PRIMARY KEY, trip_name TEXT, start_date TEXT, end_date TEXT, currency TEXT, name_source TEXT)")
    con.executemany("INSERT INTO trips VALUES (?,?,?,?,?,?)", [list(t.values()) for t in cfg["trips"].values()])
    con.execute("CREATE TABLE monthly_smoothed (month TEXT, \"group\" TEXT, category TEXT, spend_hkd REAL)")
    con.executemany("INSERT INTO monthly_smoothed VALUES (?,?,?,?)", smoothed(rows))
    con.execute("CREATE TABLE balances (date TEXT, place TEXT, type TEXT, balance_hkd REAL, note TEXT)")
    con.executemany("INSERT INTO balances VALUES (?,?,?,?,?)",
                    [list(b.values()) for b in load.read_dated(balances, "date") if b["date"]])
    con.execute("CREATE TABLE build_info (source_file TEXT, as_of TEXT, built_at TEXT, rows INTEGER, app_balance REAL, left_out REAL, clean_balance REAL)")
    con.execute("INSERT INTO build_info VALUES (?,?,?,?,?,?,?)",
                (src.name, as_of, datetime.now().isoformat(timespec="seconds"), len(rows), app, left_out, clean))
    con.executescript(VIEWS)
    con.commit()
    con.close()
    tmp.replace(out)

    load.write_csv(root / "data" / "clean" / "transactions.csv", NAMES, [[r[n] for n in NAMES] for r in rows])
    q = review(rows, cfg)
    load.write_csv(root / "review" / "review_queue.csv", ["priority", "issue", "raw_id", "date", "account", "amount",
                   "app_category", "app_subcategory", "description", "what_to_do"], q)
    load.write_csv(root / "review" / "changes_since_last_build.csv", ["change", "raw_id", "date", "amount", "category"],
                   [(c, i, *((new[i]["date"], new[i]["raw_amount"], new[i]["category"]) if i in new else ("", "", ""))) for c, i in changes])

    dashboard.write(root)
    print(f"Backup Used    {src}")
    print(f"Records        {len(rows):,}")
    if old:
        print("What Changed   " + (", ".join(f"{n} {k}" for k, n in Counter(c for c, _ in changes).items()) or "Nothing since last time"))
    print(f"Net Worth      HK${clean:,.2f}")
    print("Dashboard      Updated")


if __name__ == "__main__":
    sys.exit(main())
