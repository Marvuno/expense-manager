"""Sends the dashboard to your phone in Telegram after each Refresh.bat (--send). Telegram.bat connects it the first time.

It asks Telegram for messages only while connecting, so no port is opened on this PC. It only ever sends to the one person who connected it.
The bot's token and your Telegram ID are kept in .env in the front folder, which is never committed."""
import hmac
import json
import re
import secrets
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from uuid import uuid4

from . import load

API = "https://api.telegram.org"
TOKEN = re.compile(r"\d{6,}:[\w-]{30,}")


class TelegramError(Exception):
    """Telegram said no. Code 0 means it could not be reached."""

    def __init__(self, code, text, wait=0):
        super().__init__(text)
        self.code, self.wait = code, wait


def call(token, method, fields=None, file=None, timeout=30):
    """One request to Telegram. The address holds the token, so it is never printed or put in an error."""
    fields = {k: v if isinstance(v, str) else json.dumps(v) for k, v in (fields or {}).items()}
    edge = uuid4().hex
    body = b"".join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    if file:
        name, content = file
        body += (f'--{edge}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\n'
                 "Content-Type: text/html\r\n\r\n").encode() + content + b"\r\n"
    body += f"--{edge}--\r\n".encode()
    request = urllib.request.Request(f"{API}/bot{token}/{method}", body if fields or file else None,
                                     {"Content-Type": f"multipart/form-data; boundary={edge}"} if fields or file else {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        try:
            told = json.load(e)
        except (ValueError, OSError):
            told = {}
        raise TelegramError(e.code, told.get("description", "Telegram error"), told.get("parameters", {}).get("retry_after", 0)) from None
    except (OSError, ValueError, KeyError):
        raise TelegramError(0, "Telegram could not be reached") from None


def new_messages(token, offset, wait=50):
    """Private messages since the last look, and where to start next time."""
    found = call(token, "getUpdates", {"offset": offset, "timeout": wait, "allowed_updates": ["message"]}, timeout=wait + 15)
    if found:
        offset = found[-1]["update_id"] + 1
    return [u["message"] for u in found if u.get("message", {}).get("chat", {}).get("type") == "private"], offset


def data_date(root):
    con = sqlite3.connect(root / "data" / "clean" / "expense_manager.db")
    try:
        return date.fromisoformat(con.execute("SELECT as_of FROM build_info").fetchone()[0])
    finally:
        con.close()


def send_page(token, chat, root, as_of):
    page = (root.parent / "Dashboard.html").read_bytes()
    call(token, "sendDocument", {"chat_id": chat, "caption": f"Data Up to {as_of.day} {as_of:%b %Y}", "reply_markup": {"remove_keyboard": True}},
         (f"Dashboard {as_of}.html", page), timeout=180)
    print(f"Sent the dashboard, data up to {as_of}")


def send_after_refresh(root=load.ROOT):
    """Send the dashboard Refresh.bat has just made, then stop. Does nothing if Telegram was never connected.
    Returns False if it should have been sent but was not."""
    env = read_env(root.parent / ".env")
    if not (env.get("TELEGRAM_TOKEN") and env.get("TELEGRAM_CHAT_ID")) and not (root / "data" / "telegram.json").exists():
        return True
    try:
        token, owner, _ = settings(root)
        print("Sending the dashboard to Telegram...")
        for wait in (5, 15, 0):
            try:
                send_page(token, owner, root, data_date(root))
                return True
            except TelegramError as e:
                if not wait or 400 <= e.code < 500 and e.code != 429:
                    raise
                time.sleep(max(wait, min(e.wait, 60)))
    except TelegramError as e:
        why = "Telegram does not know this token. Check TELEGRAM_TOKEN in .env." if e.code in (401, 404) else e
    except (SystemExit, OSError, ValueError, KeyError, sqlite3.Error) as e:
        why = e
    print(f"The dashboard is updated on this PC, but it was not sent to Telegram.\n{why}")
    return False


def read_env(path):
    """KEY=value lines. Quotes around a value are fine."""
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    pairs = (x.split("=", 1) for x in lines if "=" in x and not x.lstrip().startswith("#"))
    return {k.strip(): v.strip().strip("\"'") for k, v in pairs}


def write_env(path, **values):
    """Change only these lines and keep the rest of the file as it is."""
    source = path if path.exists() else path.with_name(".env.example")
    lines = source.read_text(encoding="utf-8-sig").splitlines() if source.exists() else []
    for key, value in values.items():
        at = next((i for i, x in enumerate(lines) if x.split("=")[0].strip() == key), None)
        if at is None:
            lines.append(f"{key}={value}")
        else:
            lines[at] = f"{key}={value}"
    tmp = path.with_name(".env.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(path)


def settings(root):
    """The token and your Telegram ID (blank until connected), from .env in the front folder."""
    path, old = root.parent / ".env", root / "data" / "telegram.json"
    if old.exists():  # the first version kept them here
        if not read_env(path).get("TELEGRAM_TOKEN"):
            was = json.loads(old.read_text(encoding="utf-8-sig"))
            write_env(path, TELEGRAM_TOKEN=was["token"], TELEGRAM_CHAT_ID=was["owner"])
        old.unlink()
    if not path.exists():
        write_env(path, TELEGRAM_TOKEN="", TELEGRAM_CHAT_ID="")
    env = read_env(path)
    token, owner = env.get("TELEGRAM_TOKEN", ""), env.get("TELEGRAM_CHAT_ID", "")
    if not token:
        raise SystemExit("Open .env in the expense-manager folder, paste your bot's token after TELEGRAM_TOKEN= and save it.\n"
                         "To get a token, send /newbot to @BotFather in Telegram. Then run Telegram.bat again.")
    if not TOKEN.fullmatch(token):
        raise SystemExit("TELEGRAM_TOKEN in .env does not look right. It is a number, a colon, then a long code.")
    if owner and not owner.isdigit():
        raise SystemExit("TELEGRAM_CHAT_ID in .env should be a number. Leave it blank to connect again.")
    return token, int(owner or 0), path


def connect(token, path):
    """First run only: learn who the owner is from a code only they can see, and save it in .env."""
    while True:
        try:
            bot = call(token, "getMe")
            break
        except TelegramError as e:
            if e.code in (401, 404):
                raise SystemExit("Telegram does not know this token. Check TELEGRAM_TOKEN in .env.")
            print(f"{e}. Trying again...")
            time.sleep(5)
    offset, code, wrong = 0, "", 0
    while True:
        if not code or wrong >= 5:
            code, wrong = f"{secrets.randbelow(10 ** 8):08d}", 0
            print(f"\nOpen https://t.me/{bot['username']} on your phone, press Start, then send this code: {code}")
        try:
            messages, offset = new_messages(token, offset)
        except TelegramError as e:
            if e.code == 409:
                raise SystemExit("Another program already uses this bot. Make a new one in @BotFather and put its token in .env.")
            print(f"{e}. Trying again...")
            time.sleep(5)
            continue
        for m in messages:
            text = (m.get("text") or "").strip()
            if hmac.compare_digest(text.encode(), code.encode()):
                write_env(path, TELEGRAM_CHAT_ID=m["from"]["id"])
                return m["from"]["id"], offset
            wrong += text != "/start"


def main(root=load.ROOT):
    token, owner, path = settings(root)
    if not owner:
        owner, offset = connect(token, path)
        try:
            call(token, "getUpdates", {"offset": offset, "timeout": 0})  # marks the code as read
            call(token, "sendMessage", {"chat_id": owner, "text": "Connected. Each time you refresh, your dashboard is sent here."})
        except TelegramError as e:
            print(e)
    print("\nTelegram is connected. Refresh.bat sends your dashboard to your phone. You can close this window.")


if __name__ == "__main__":
    try:
        if "--send" in sys.argv[1:]:
            sys.exit(0 if send_after_refresh() else 1)
        main()
    except KeyboardInterrupt:
        pass
