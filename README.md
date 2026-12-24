# Expense Manager

| File | What It Does |
|---|---|
| `Dashboard.html` | Your dashboard. Open it any time, even offline |
| `Refresh.bat` | Reads the newest `.db` in your Google Drive, updates the dashboard and opens it |
| `System` | Everything that runs behind the scenes. You do not need to open it |

You need Python 3.9 or later, and Google Drive for desktop. The first time, `Refresh.bat` finds your backup folder and remembers it. Your backups are only read, never changed.

If anything goes wrong, the old dashboard stays as it was.

## Inside System

| Path | What It Is |
|---|---|
| `config/settings.json` | Backup folder and a few limits |
| `config/category_map.csv` | How app categories are grouped |
| `config/trips.csv` | Trip names and dates. New trips are found automatically |
| `config/overrides.csv` | Corrections to single records, by record number |
| `config/accounts.csv` | Which app accounts count in totals |
| `data/clean/` | The clean database, and the same records as a CSV |
| `data/manual/balances.csv` | Optional bank and broker balances |
| `review/` | Records to check, and what changed since last time |
| `template.html` | The dashboard design |
| `expense_manager/`, `tests/` | The code and its tests |
| `docs/ENTRY_GUIDE.md` | Optional codes for descriptions |
