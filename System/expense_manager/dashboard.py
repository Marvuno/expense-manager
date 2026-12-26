"""Write Dashboard.html in the front folder: one offline file with the data inside."""
import json
import sqlite3

from . import load, places

FIELDS = ["raw_id", "date", "account", "flow", "group", "category", "nature", "scope", "description", "person", "app_status", "signed_hkd",
          "orig_amount", "orig_currency", "trip_id", "trip_basis", "allocation", "spread_start", "spread_months",
          "in_totals", "status", "raw_category", "raw_subcategory", "rule_status"]


def write(root=load.ROOT):
    con = sqlite3.connect(root / "data" / "clean" / "expense_manager.db")
    con.row_factory = sqlite3.Row
    cols = ",".join(f'"{f}"' for f in FIELDS)
    info = dict(con.execute("SELECT * FROM build_info").fetchone())
    data = {
        "fields": FIELDS,
        "rows": [list(r) for r in con.execute(f"SELECT {cols} FROM transactions ORDER BY date DESC, time DESC, raw_id DESC")],
        "trips": [{"trip_id": r["trip_id"], "trip_name": r["trip_name"], "places": places.find(r["trip_name"], root)[0]} for r in con.execute("SELECT * FROM trips")],
        "balances": [dict(r) for r in con.execute("SELECT date, balance_hkd FROM balances")],
        "info": info,
        "review": load.read_csv(root / "review" / "review_queue.csv"),
    }
    con.close()
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = (root / "template.html").read_text(encoding="utf-8").replace("__DATA__", blob).replace("__WORLD__", (root / "map" / "world.json").read_text(encoding="utf-8"))
    out = root.parent / "Dashboard.html"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(page, encoding="utf-8")
    tmp.replace(out)
    return out
