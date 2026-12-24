"""Read the app backup (read-only) and the config files."""
import csv, json, os, re, shutil, sqlite3, tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def fix_date(x):
    """Excel rewrites dates when it saves a CSV. Turn the usual forms back into yyyy-mm-dd or yyyy-mm."""
    if not x or re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", x):
        return x
    for fmt, out in (("%d/%m/%Y", "%Y-%m-%d"), ("%Y/%m/%d", "%Y-%m-%d"), ("%d-%b-%y", "%Y-%m-%d"),
                     ("%b-%y", "%Y-%m"), ("%y-%b", "%Y-%m"), ("%Y/%m", "%Y-%m")):
        try:
            return datetime.strptime(x, fmt).strftime(out)
        except ValueError:
            pass
    raise SystemExit(f"Cannot read the date '{x}'. Use yyyy-mm-dd.")


def read_dated(path, *cols):
    rows = read_csv(path)
    for r in rows:
        for c in cols:
            r[c] = fix_date(r[c])
    return rows


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def load_config(root=ROOT):
    c = root / "config"
    return {
        "settings": json.loads((c / "settings.json").read_text(encoding="utf-8-sig")),
        "accounts": {r["account"]: r for r in read_csv(c / "accounts.csv")},
        "categories": {(r["raw_category"].lower(), r["raw_subcategory"].lower()): r for r in read_csv(c / "category_map.csv")},
        "trips": {r["trip_id"]: r for r in read_dated(c / "trips.csv", "start_date", "end_date")},
        "overrides": {int(r["raw_id"]): r for r in read_dated(c / "overrides.csv", "set_date", "spread_start") if r["raw_id"]},
    }


def backup_key(p):
    """Sort by the date in the file name; fall back to modified time."""
    m = re.search(r"(\d{4})[-_.]?(\d{2})[-_.]?(\d{2})", p.name)
    return ("".join(m.groups()) if m else "", p.stat().st_mtime)


DATED = re.compile(r"\d{4}-\d{2}-\d{2}.*\.db$")
MY_DRIVE = ("My Drive", "我的雲端硬碟", "我的云端硬盘")


def drive_roots():
    """Where Google Drive for desktop usually puts its files."""
    home = Path.home()
    spots = [home / "Google Drive", home / "My Drive", home / "GoogleDrive"]
    spots += [Path(f"{d}:/") / n for d in "GHIJKLMNOPQRSTUVWXYZDEF" for n in MY_DRIVE]
    for s in spots:
        try:
            if s.is_dir():
                yield s
        except OSError:
            pass


def is_expense_backup(path):
    try:
        con = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
        try:
            return bool(con.execute("select 1 from sqlite_master where name='expense_report'").fetchone())
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return False


def find_backup_folder(roots=None, depth=4):
    """Look in Google Drive for the folder that holds this app's newest dated backup."""
    best = ("", None)
    for root in roots if roots is not None else drive_roots():
        for here, dirs, files in os.walk(root):
            if len(Path(here).relative_to(root).parts) >= depth:
                dirs[:] = []
            dated = sorted(f for f in files if DATED.search(f))
            if dated and dated[-1] > best[0] and is_expense_backup(Path(here) / dated[-1]):
                best = (dated[-1], Path(here))
    return best[1]


def newest_backup(settings):
    """Return the newest backup in the mounted Google Drive folder. Nothing is copied into the project."""
    folder = settings.get("backup_folder") or "auto"
    src = None if folder == "auto" else Path(folder)
    if src is None or not src.is_dir():
        src = find_backup_folder()  # also covers a changed drive letter
    if src is None:
        raise SystemExit("Backup folder not found. Is Google Drive running? If it is, set backup_folder in System/config/settings.json.")
    files = [f for f in src.glob(settings["backup_pattern"]) if f.is_file()]
    if not files:
        raise SystemExit(f"No .db backup in {src}.")
    return max(files, key=backup_key)


def read_backup(path):
    """Read a temporary copy, so the file in Google Drive is never locked or changed."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "backup.db"
        shutil.copyfile(path, copy)
        con = sqlite3.connect(copy)
        try:
            if con.execute("pragma integrity_check").fetchone()[0] != "ok":
                raise SystemExit(f"{path} is damaged or still syncing. Old output kept.")
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute("select * from expense_report order by expensed, _id")]
        except sqlite3.DatabaseError as e:
            raise SystemExit(f"Cannot read {path}: {e}. Old output kept.")
        finally:
            con.close()
