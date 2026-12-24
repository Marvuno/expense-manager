"""What Refresh.bat runs: find the newest backup in Google Drive, then rebuild Dashboard.html."""
import json
from pathlib import Path

from . import build, load


def backup_folder(settings, path, ask=input):
    """Use the saved folder. If it is not there, look in Google Drive, then ask. The answer is saved."""
    saved = settings.get("backup_folder") or "auto"
    if saved != "auto" and Path(saved).is_dir():
        return
    print("Looking for your backups in Google Drive...")
    found = load.find_backup_folder()
    while found is None:
        typed = ask("Not found. Is Google Drive running?\nPaste the folder that holds your .db backups, then press Enter:\n> ").strip().strip('"')
        if not typed:
            raise SystemExit("Stopped. Nothing was changed.")
        if Path(typed).is_dir() and any(Path(typed).glob(settings["backup_pattern"])):
            found = Path(typed)
        else:
            print("There is no .db file in that folder.")
    settings["backup_folder"] = found.as_posix()
    path.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")


def main(root=load.ROOT, ask=input):
    path = root / "config" / "settings.json"
    backup_folder(json.loads(path.read_text(encoding="utf-8-sig")), path, ask)
    build.main(root)


if __name__ == "__main__":
    main()
