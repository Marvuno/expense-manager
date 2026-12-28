# Expense Manager

Read `System/docs/MAPPING_RULES.md` before changing how records are mapped or shown. It holds the owner's decisions.

- Code: `System/expense_manager/` | Dashboard design: `System/template.html` | Tests: `System/tests/`
- `telegram_bot.py` (run by `Telegram.bat`) sends the dashboard to the owner's phone. It uses long polling and no extra packages. The token and owner ID are in `.env`. Never print or commit them
- Run the tests inside `System`: `python -m unittest discover tests`
- `Dashboard.html`, `System/data/` and `System/review/` are generated and hold private data. Never commit them.
