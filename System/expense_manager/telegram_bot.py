"""What Telegram.bat runs: send the dashboard to your phone when you ask for it in Telegram.

It asks Telegram for new messages, so no port is opened on this PC. It only answers the one person who connected it.
The bot's token and your Telegram ID are kept in .env in the front folder, which is never committed."""
import hmac
import json
import re
import secrets
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import date
from uuid import uuid4

from . import load, refresh

API = "https://api.telegram.org"
BUTTON = "Get Dashboard"
KEYBOARD = {"keyboard": [[{"text": BUTTON}]], "resize_keyboard": True, "is_persistent": True}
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


def say(token, chat, text):
    call(token, "sendMessage", {"chat_id": chat, "text": text, "reply_markup": KEYBOARD})


def new_messages(token, offset, wait=50):
    """Private messages since the last look, and where to start next time."""
    found = call(token, "getUpdates", {"offset": offset, "timeout": wait, "allowed_updates": ["message"]}, timeout=wait + 15)
    if found:
        offset = found[-1]["update_id"] + 1
    return [u["message"] for u in found if u.get("message", {}).get("chat", {}).get("type") == "private"], offset


def rebuild(root):
    """Same as Refresh.bat, but there is nobody at the PC to answer a question."""
    def nobody(_):
        raise SystemExit("Your backup folder was not found. Is Google Drive running on your PC?")
    refresh.main(root, nobody)
    con = sqlite3.connect(root / "data" / "clean" / "expense_manager.db")
    try:
        return date.fromisoformat(con.execute("SELECT as_of FROM build_info").fetchone()[0])
    finally:
        con.close()


def send_dashboard(token, chat, root):
    try:
        call(token, "sendChatAction", {"chat_id": chat, "action": "upload_document"})
        as_of = rebuild(root)
    except SystemExit as e:
        return say(token, chat, f"The dashboard was not updated.\n{e}")
    except TelegramError:
        raise
    except Exception as e:
        print(f"Refresh failed: {type(e).__name__}: {e}")
        return say(token, chat, "The dashboard was not updated. Run Refresh.bat on your PC to see why.")
    page = (root.parent / "Dashboard.html").read_bytes()
    call(token, "sendDocument", {"chat_id": chat, "caption": f"Data Up to {as_of.day} {as_of:%b %Y}", "reply_markup": KEYBOARD},
         (f"Dashboard {as_of}.html", page), timeout=180)
    print(f"Sent the dashboard, data up to {as_of}")


def answer(token, owner, messages, root):
    """Several taps while the PC was off or busy still get one dashboard."""
    mine = [(m.get("text") or "").strip() for m in messages if m.get("from", {}).get("id") == owner]
    if any(x == BUTTON or x.split("@")[0] == "/dashboard" for x in mine):
        send_dashboard(token, owner, root)
    elif mine:
        say(token, owner, f"Press {BUTTON} to get your latest dashboard.")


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
    offset = 0
    if not owner:
        owner, offset = connect(token, path)
        try:
            say(token, owner, f"Connected. Press {BUTTON} whenever you want your latest dashboard.")
        except TelegramError as e:
            print(e)
    print("\nTelegram is on. Keep this window open. Close it to stop.")
    clashes = pause = 0
    while True:
        try:
            messages, offset = new_messages(token, offset)
            clashes = 0
            if messages:
                answer(token, owner, messages, root)
            pause = 0
        except TelegramError as e:
            if e.code in (401, 404):
                raise SystemExit("Telegram does not know this token. Check TELEGRAM_TOKEN in .env.")
            clashes = clashes + 1 if e.code == 409 else 0
            if clashes >= 5:
                raise SystemExit("Another program is using this bot, or Telegram.bat is already open.")
            if not pause:
                print(f"{e}. Trying again...")
            pause = min(60, pause * 2 or 5)
            time.sleep(max(pause, e.wait))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
