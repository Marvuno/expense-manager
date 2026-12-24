"""Run with: python -m unittest discover tests"""
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from expense_manager import build, load
from expense_manager.clean import clean_rows


def row(i, when, amount, cat, sub, desc="", status="Regular", account="Main", ref=""):
    ms = int(datetime.fromisoformat(when).replace(tzinfo=ZoneInfo("Asia/Hong_Kong")).timestamp() * 1000)
    return {"_id": i, "account": account, "amount": str(amount), "category": cat, "subcategory": sub, "payment_method": "",
            "description": desc, "expensed": ms, "status": status, "reference_number": ref}


class Rules(unittest.TestCase):
    def setUp(self):
        self.cfg = load.load_config()
        self.cfg["overrides"] = {}

    def run_rows(self, *rows):
        return {r["raw_id"]: r for r in clean_rows(list(rows), self.cfg, "2026-12-20")}

    def test_payback_nets_against_the_meal(self):
        t = self.run_rows(row(1, "2024-05-21T12:00", 272, "Food", "Restaurant"), row(2, "2024-05-21T13:00", 136, "Income", "Returns"))
        self.assertEqual((t[2]["category"], t[2]["allocation"]), ("Restaurant", "matched to 1"))
        self.assertEqual(t[1]["signed_hkd"] + t[2]["signed_hkd"], -136)

    def test_unclear_payback_is_not_guessed(self):
        t = self.run_rows(row(1, "2024-05-21T12:00", 100, "Food", "Restaurant"), row(2, "2024-05-21T12:30", 100, "Life", "Clothes"),
                          row(3, "2024-05-21T13:00", 50, "Income", "Returns"))
        self.assertEqual(t[3]["allocation"], "unallocated")

    def test_future_and_memo_rows_stay_out_of_totals(self):
        t = self.run_rows(row(1, "2027-01-01T08:00", 30000, "Income", "Bonus"),
                          row(2, "2024-05-22T10:00", 1000, "Food", "Restaurant", account="Tokyo Solo Trip"))
        self.assertEqual((t[1]["status"], t[1]["in_totals"], t[2]["in_totals"]), ("future", 0, 0))
        self.assertEqual(t[2]["signed_hkd"], -50)

    def test_foreign_amount_is_kept(self):
        t = self.run_rows(row(1, "2025-04-02T10:00", 106.56, "Travel", "Food", "2000 JPY = 106.56 HKD", ref="2000"),
                          row(2, "2025-03-29T10:00", 213.04, "Travel", "Food", ref="4000"))
        self.assertEqual((t[1]["orig_amount"], t[1]["orig_currency"], t[1]["description"]), (2000, "JPY", ""))
        self.assertEqual((t[2]["orig_currency"], t[2]["fx_basis"]), ("JPY", "guessed from rate"))

    def test_correction_is_skipped_when_the_app_row_changed(self):
        blank = dict.fromkeys(["set_date", "set_flow", "set_group", "set_scope", "set_trip", "spread_start", "spread_months", "exclude", "note"], "")
        self.cfg["overrides"] = {1: {**blank, "expect_amount": "10", "set_category": "X", "status": "confirmed"}}
        t = self.run_rows(row(1, "2025-04-02T10:00", 99, "Food", "Restaurant"))
        self.assertEqual((t[1]["category"], t[1]["rule_status"]), ("Restaurant", "MISMATCH"))

    def test_prepaid_cost_is_spread(self):
        t = self.run_rows(row(1, "2026-02-04T10:00", 1200, "Life", "Household Expense"))[1]
        t["spread_start"], t["spread_months"] = "2025-12", "3"
        self.assertEqual([(m, v) for m, _, _, v in build.smoothed([t])], [("2025-12", 400), ("2026-01", 400), ("2026-02", 400)])

    def test_short_codes(self):
        t = self.run_rows(row(1, "2026-08-01T10:00", 3000, "Travel", "Main Transport", "HK Express #Osaka @Ray"),
                          row(2, "2026-11-03T10:00", 80, "Travel", "Food", "#osaka"), row(3, "2026-11-05T10:00", 90, "Travel", "Food"),
                          row(4, "2026-11-20T10:00", 70, "Travel", "Food"), row(5, "2026-01-02T10:00", 1200, "Life", "Subscription", "Gym *12"))
        self.assertEqual((t[1]["description"], t[1]["person"], t[1]["trip_id"]), ("HK Express", "Ray", "tag-osaka"))
        self.assertEqual((t[3]["trip_id"], t[4]["trip_id"]), ("tag-osaka", ""))
        self.assertEqual((t[5]["description"], t[5]["spread_start"], t[5]["spread_months"]), ("Gym", "2026-01", 12))

    def test_tag_joins_a_trip_already_listed(self):
        t = self.run_rows(row(1, "2026-06-01T10:00", 500, "Travel", "Hotel", "2000 JPY = 500 HKD #Guilin"))
        self.assertEqual((t[1]["trip_id"], t[1]["orig_amount"], t[1]["description"]), ("guilin-2026", 2000, ""))

    def test_trip_is_found_without_any_input(self):
        t = self.run_rows(*[row(i, f"2027-02-0{i}T10:00", 50, "Travel", "Food", "1000 JPY = 50 HKD") for i in range(1, 5)])
        self.assertEqual(t[1]["trip_id"], "")  # future rows wait
        t = {r["raw_id"]: r for r in clean_rows([row(i, f"2027-02-0{i}T10:00", 50, "Travel", "Food", "1000 JPY = 50 HKD") for i in range(1, 5)], self.cfg, "2027-03-01")}
        self.assertEqual(self.cfg["trips"][t[4]["trip_id"]]["trip_name"], "Japan Feb 2027")

    def test_family_prepayment_is_spread_by_itself(self):
        t = self.run_rows(row(1, "2026-02-04T10:00", 43200, "Life", "Household Expense"), row(2, "2026-03-04T10:00", 3000, "Life", "Household Expense"))
        self.assertEqual((t[1]["spread_start"], t[1]["spread_months"], t[2]["spread_months"]), ("2026-01", 12, ""))

    def test_backup_folder_is_found(self):
        import sqlite3, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "Apps" / "Expense").mkdir(parents=True)
            self.assertIsNone(load.find_backup_folder([Path(d)]))
            for name in ("2026-12-19.db", "2026-12-20.db"):
                con = sqlite3.connect(Path(d) / "Apps" / "Expense" / name)
                con.execute("create table expense_report (_id, expensed)")
                con.commit()
                con.close()
            self.assertEqual(load.find_backup_folder([Path(d)]), Path(d) / "Apps" / "Expense")
            newest = load.newest_backup({"backup_folder": str(Path(d) / "Apps" / "Expense"), "backup_pattern": "*.db"})
            self.assertEqual((newest.name, load.read_backup(newest)), ("2026-12-20.db", []))

    def test_trip_none_stops_the_guess(self):
        blank = dict.fromkeys(["set_date", "set_flow", "set_group", "set_category", "set_scope", "spread_start", "spread_months", "exclude", "note", "expect_amount"], "")
        rows = (row(1, "2025-03-23T10:00", 2306, "Travel", "Main Transport"),)
        self.assertEqual(self.run_rows(*rows)[1]["trip_id"], "fukuoka-2025")
        self.cfg["overrides"] = {1: {**blank, "set_trip": "none", "status": "rule"}}
        self.assertEqual(self.run_rows(*rows)[1]["trip_id"], "")

    def test_category_capitals_do_not_matter(self):
        self.assertEqual(self.run_rows(row(1, "2019-07-24T10:00", -800, "Productivity", "Tutorial (school)"))[1]["category"], "School")

    def test_reimbursement_is_a_work_claim(self):
        t = self.run_rows(row(1, "2026-11-30T10:00", 597.64, "Income", "Reimbursement"), row(2, "2018-05-01T10:00", 50, "Income", "Reimbursement"))
        self.assertEqual((t[1]["flow"], t[1]["scope"], t[2]["scope"]), ("repayment", "work", "personal"))

    def test_renamed_categories_match_the_old_ones(self):
        pairs = [("Income", "Pensions", "Income", "MPF"), ("Life", "Card Top-up", "Life", "Octopus"),
                 ("Life", "Household Expense", "Home", "Family Contribution"), ("Financials", "Relinquished Portion", "Financials", "Money Given")]
        for a, b, c, d in pairs:
            t = self.run_rows(row(1, "2026-03-04T10:00", 100, a, b), row(2, "2026-03-04T10:00", 100, c, d))
            self.assertEqual([t[1][k] for k in ("flow", "group", "category", "signed_hkd")], [t[2][k] for k in ("flow", "group", "category", "signed_hkd")])

    def test_cooking_and_driving_count_as_the_trip(self):
        rows = [row(i, f"2026-11-0{i}T10:00", 100, "Travel", s) for i, s in enumerate(("Self-Driving", "Groceries", "Driving", "Food"), 1)]
        t = self.run_rows(*rows)
        self.assertEqual([t[i]["category"] for i in (1, 2)], ["Self-Driving", "Trip Groceries"])
        self.assertTrue(t[1]["trip_id"] and len({x["trip_id"] for x in t.values()}) == 1)

    def test_imported_copy_without_a_time_is_flagged(self):
        from expense_manager.checks import review
        rows = [row(1, "2026-12-20T19:11", 20, "Entertainment", "Sports"), row(2, "2026-12-20T00:00", 20, "Entertainment", "Sports")]
        out = list(self.run_rows(*rows).values())
        self.assertEqual([x[2] for x in review(out, self.cfg) if x[1] == "Possible Duplicate"], [2])

    def test_confirmed_record_is_not_flagged_as_duplicate(self):
        from expense_manager.checks import review
        out = list(self.run_rows(row(1, "2026-12-20T19:11", 20, "Food", "Restaurant"), row(2, "2026-12-20T19:11", 20, "Food", "Restaurant")).values())
        out[1]["rule_status"] = "confirmed"
        self.assertFalse([x for x in review(out, self.cfg) if x[1] == "Possible Duplicate"])

    def test_newest_folder_wins(self):
        import sqlite3, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            for name in ("Old/2026-01-01.db", "New/2026-12-24.db"):
                p = Path(d) / name
                p.parent.mkdir()
                con = sqlite3.connect(p)
                con.execute("create table expense_report (x)")
                con.commit()
                con.close()
            self.assertEqual(load.find_backup_folder([Path(d)]), Path(d) / "New")

    def test_one_tag_names_the_whole_trip(self):
        rows = [row(9000 + i, f"2028-05-0{i}T10:00", 100, "Travel", "Food", "#Okinawa2028" if i == 2 else "") for i in range(1, 6)]
        t = {
            r["raw_id"]: r for r in clean_rows(rows + [row(9100, "2028-04-01T10:00", 3000, "Travel", "Main Transport")], self.cfg, "2028-06-01")}
        self.assertEqual({self.cfg["trips"][r["trip_id"]]["trip_name"] for r in t.values()}, {"Okinawa"})

    def test_excel_dates(self):
        self.assertEqual([load.fix_date(x) for x in ("29/3/2025", "Jul-25", "2025-07")], ["2025-03-29", "2025-07", "2025-07"])


if __name__ == "__main__":
    unittest.main()
