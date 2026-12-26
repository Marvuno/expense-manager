# Expense Manager

Turns the backups of an Android expense app into one offline dashboard: income and spending by category, travel on a world map, and net worth over time.

## What You Need

- An Android phone with **Expense Manager** by **Bishinews** ([Google Play](https://play.google.com/store/apps/details?id=com.expensemanager)). Other apps with the same name will not work
- A Google account with Google Drive
- A Windows computer with [Google Drive for desktop](https://www.google.com/drive/download/) and [Python 3.9 or later](https://www.python.org/downloads/). Tick "Add Python to PATH" when you install it

## Set It Up

**On your phone**

1. Install Expense Manager and record your income and expenses.
2. In the app, open the menu, then **Settings**, then the sync option for **Google Drive**, and connect your account. The app then backs up by itself whenever your data changes. Menu names can differ slightly between versions.

**On your computer**

3. Install Google Drive for desktop and sign in with the same Google account.
4. Check that a backup is there: a file ending in `.db` with a date in its name, such as `2026-12-24.db`.
5. Download this project: **Code**, then **Download ZIP**, and unzip it.
6. **If you are not the owner of this project, do "Make It Yours" below first.**
7. Double-click `Refresh.bat`. The first time, it looks for your backup folder and remembers it. If it cannot find it, it asks you to paste the folder.

`Dashboard.html` opens when it is done.

## Make It Yours

The files in `System/config` hold the owner's settings. Change these before your first run:

| File | What to Do |
|---|---|
| `accounts.csv` | Replace the rows with your own account, spelled exactly as in the app: `My Account,primary,HKD,1,Asia/Hong_Kong,,` An account that is not listed is **not counted** |
| `overrides.csv` | Delete every row except the first. They correct the owner's own records |
| `trips.csv` | Delete every row except the first |
| `places.csv` | Delete every row except the first |

Amounts are shown in HK$. For another currency, replace `HK$` in `System/template.html`. Categories that are not in `category_map.csv` still show under their own names.

## Use It

| File | What It Does |
|---|---|
| `Dashboard.html` | Your dashboard. Open it any time, even offline |
| `Refresh.bat` | Reads the newest backup in your Google Drive, updates the dashboard and opens it |
| `System` | Everything that runs behind the scenes |

To see a trip on the map, add a tag such as `#Tokyo2027` to one payment. See `System/docs/ENTRY_GUIDE.md`.

## If Something Goes Wrong

| Message | What to Do |
|---|---|
| Python is not installed | Install Python, tick "Add Python to PATH", then run `Refresh.bat` again |
| Backup folder not found | Open Google Drive for desktop and wait for it to sync, or paste the folder |
| Damaged or still syncing | Wait a minute and try again |
| Everything shows 0 | Your account name in `accounts.csv` does not match the app |

The old dashboard stays as it was if a refresh fails.

## Your Privacy

- Everything runs on your computer. Your records are never sent online, and your backups are only read, never changed.
- `Dashboard.html` holds all your records. Do not share or upload it.
- `System/config` can hold real amounts and notes. Keep your own copy of this project private.

## Inside System

| Path | What It Is |
|---|---|
| `config/settings.json` | Backup folder and a few limits |
| `config/category_map.csv` | How app categories are read |
| `config/trips.csv` | Names of past trips. New trips come from your tags |
| `config/places.csv` | Your own places for the map, if one is missing |
| `map/` | World map and city list, used offline |
| `config/overrides.csv` | Corrections to single records, by record number |
| `config/accounts.csv` | Which app accounts count in totals |
| `data/clean/` | The clean database, and the same records as a CSV |
| `data/manual/balances.csv` | Optional bank and broker balances |
| `review/` | Records to check, and what changed since last time |
| `template.html` | The dashboard design |
| `expense_manager/`, `tests/` | The code and its tests |
| `docs/ENTRY_GUIDE.md` | How to record, and the tags for trips |
| `docs/MAPPING_RULES.md` | How records are read, for anyone or any AI changing the code |

## Credits

City locations: GeoNames (CC BY 4.0). World map: Natural Earth. Font: IBM Plex Sans Condensed (SIL Open Font License). This project is not made by or linked to Bishinews.
