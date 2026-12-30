"""The bot against a stand-in for Telegram on this computer. Nothing is sent online."""
import contextlib
import io
import json
import tempfile
import threading
import unittest
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from expense_manager import telegram_bot as bot

TOKEN = "123456789:" + "A" * 35


def msg(n, text, who=7, kind="private"):
    return {"update_id": n, "message": {"text": text, "from": {"id": who}, "chat": {"id": who, "type": kind}}}


class Telegram(unittest.TestCase):
    def setUp(self):
        self.calls, self.replies = [], []
        test = self

        class Handler(BaseHTTPRequestHandler):
            def handle_command(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                method = self.path.split("/")[-1]
                test.calls.append((method, body))
                code, out = 200, {"ok": True, "result": {"username": "my_bot"}}
                if method == "getUpdates":
                    code, out = test.replies.pop(0) if test.replies else (401, {"description": "Unauthorized"})
                    out = out() if callable(out) else out
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_POST = handle_command

            def log_message(self, *_):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "System"
        (self.root / "data").mkdir(parents=True)
        (self.root.parent / "Dashboard.html").write_text("<p>帳目</p>", encoding="utf-8")
        self.env = self.root.parent / ".env"
        self.screen = io.StringIO()
        for p in (mock.patch.object(bot, "API", f"http://127.0.0.1:{self.server.server_port}"), mock.patch.object(bot.time, "sleep"),
                  mock.patch.dict("os.environ", {"no_proxy": "127.0.0.1"}), contextlib.redirect_stdout(self.screen)):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def saved(self):
        self.env.write_text(f"TELEGRAM_TOKEN={TOKEN}\nTELEGRAM_CHAT_ID=7\n")

    def run_bot(self, *batches):
        self.replies = [b if isinstance(b, tuple) else (200, b if callable(b) else {"result": b}) for b in batches]
        said = ""
        try:
            bot.main(self.root)
        except SystemExit as e:
            said = str(e)
        self.assertNotIn(TOKEN, self.screen.getvalue() + said)
        return said

    def sent(self, method):
        return [b.decode() for m, b in self.calls if m == method]

    def send(self, as_of=date(2026, 12, 28)):
        with mock.patch.object(bot, "data_date", return_value=as_of):
            ok = bot.send_after_refresh(self.root)
        self.assertNotIn(TOKEN, self.screen.getvalue())
        return ok

    def test_refresh_sends_it_once_without_listening(self):
        self.saved()
        self.assertTrue(self.send())
        self.assertEqual([m for m, _ in self.calls], ["sendDocument"])
        (page,) = self.sent("sendDocument")
        for part in ('filename="Dashboard 2026-12-28.html"', "Data Up to 28 Dec 2026", "<p>帳目</p>", '"remove_keyboard": true'):
            self.assertIn(part, page)

    def test_refresh_stays_quiet_without_telegram(self):
        self.assertTrue(self.send())
        self.env.write_text(f"TELEGRAM_TOKEN={TOKEN}\nTELEGRAM_CHAT_ID=\n")
        self.assertTrue(self.send())
        self.assertFalse(self.calls or self.screen.getvalue())

    def test_refresh_tries_again_then_says_it_was_not_sent(self):
        self.saved()
        with mock.patch.object(bot, "call", side_effect=[bot.TelegramError(0, "lost"), None]) as call:
            self.assertTrue(self.send())
        self.assertEqual(call.call_count, 2)
        with mock.patch.object(bot, "call", side_effect=bot.TelegramError(0, "Telegram could not be reached")) as call:
            self.assertFalse(self.send())
        self.assertEqual(call.call_count, 3)
        with mock.patch.object(bot, "call", side_effect=bot.TelegramError(401, "Unauthorized")) as call:
            self.assertFalse(self.send())
        self.assertEqual(call.call_count, 1)
        self.assertIn("updated on this PC, but it was not sent", self.screen.getvalue())

    def test_two_programs_on_one_bot_is_explained(self):
        self.env.write_text(f"TELEGRAM_TOKEN={TOKEN}\n")
        self.assertIn("Another program", self.run_bot((409, {})))

    def test_already_connected_just_says_so(self):
        self.saved()
        self.assertEqual(self.run_bot(), "")
        self.assertFalse(self.calls)
        self.assertIn("connected", self.screen.getvalue())

    def test_only_the_code_on_the_pc_connects(self):
        self.env.write_text(f"# mine\nTELEGRAM_TOKEN = \"{TOKEN}\"\nTELEGRAM_CHAT_ID=\n", encoding="utf-8-sig")
        def right_code():
            return {"result": [msg(2, self.screen.getvalue().split("send this code: ")[1][:8], who=7)]}
        self.run_bot([msg(1, "00", who=8)], (502, {}), [msg(3, "hi", kind="group")], right_code, [])
        self.assertIn("Connected", self.sent("sendMessage")[0])
        self.assertEqual(self.env.read_text(), f'# mine\nTELEGRAM_TOKEN = "{TOKEN}"\nTELEGRAM_CHAT_ID=7\n')

    def test_a_missing_env_is_made_and_explained(self):
        self.assertIn("TELEGRAM_TOKEN=", self.run_bot())
        self.assertEqual(bot.read_env(self.env), {"TELEGRAM_TOKEN": "", "TELEGRAM_CHAT_ID": ""})
        self.assertFalse(self.calls)

    def test_settings_from_the_first_version_move_to_env(self):
        old = self.root / "data" / "telegram.json"
        old.write_text(json.dumps({"token": TOKEN, "owner": 7}))
        self.run_bot()
        self.assertEqual(bot.read_env(self.env), {"TELEGRAM_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": "7"})
        self.assertFalse(old.exists())


if __name__ == "__main__":
    unittest.main()
