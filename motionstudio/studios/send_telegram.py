#!/usr/bin/env python3
"""Send every finished file of a Swanix Motion Studios / Game Studio job to Telegram.

    python3 motionstudio/studios/send_telegram.py --tool cinema --dir motionstudio/out/cinema

Videos (.mp4) go as video, pictures as photo, games/zips/scripts as documents. Anything over Telegram's 50 MB bot
limit is announced with the run link instead (the artifact always has it). On a failed job it sends the run link.
Needs TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID (repo secrets); without them it only prints."""
import argparse, glob, os, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio"))
LIMIT = 49 * 1024 * 1024
KIND = {".mp4": "video", ".mov": "video", ".webm": "document", ".gif": "document", ".jpg": "photo", ".jpeg": "photo",
        ".png": "photo", ".html": "document", ".zip": "document", ".md": "document", ".srt": "document"}
SKIP = ("seg_", "visual", "f_", "raw")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tool", default="motion")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--max", type=int, default=8)
    a = ap.parse_args()
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    run = os.environ.get("RUN_URL", "")
    title = (os.environ.get("MS_TITLE") or "").strip()
    status = os.environ.get("JOB_STATUS", "success")
    if not (chat and os.environ.get("TELEGRAM_BOT_TOKEN")):
        print("telegram secrets not set; skipping"); return
    import tg
    head = f"🎬 Swanix {a.tool}" + (f": {title[:120]}" if title else "")
    if status != "success":
        tg.send(chat, f"⚠️ {head}\nThe run did not finish ({status}). Logs: {run}")
        return
    d = pathlib.Path(a.dir)
    files = [pathlib.Path(p) for p in sorted(glob.glob(str(d / "**" / "*"), recursive=True))]
    files = [f for f in files if f.is_file() and f.suffix.lower() in KIND and not f.name.startswith(SKIP)]
    # the main film first, then the rest
    files.sort(key=lambda f: (f.suffix.lower() not in (".mp4", ".mov", ".html"), -f.stat().st_size))
    if not files:
        tg.send(chat, f"{head}\nFinished, but no file was found in {a.dir}. Artifacts: {run}")
        return
    sent = 0
    for f in files[: a.max]:
        kind = KIND[f.suffix.lower()]
        cap = f"{head}\n{f.name}" if sent == 0 else f.name
        if f.stat().st_size > LIMIT:
            tg.send(chat, f"{head}\n{f.name} is {f.stat().st_size >> 20} MB (over Telegram's 50 MB bot limit). Download it from the run's artifacts: {run}")
            continue
        try:
            tg.send_file(chat, kind, str(f), cap[:1000])
        except Exception as e:                       # e.g. photo too large -> retry as document
            try:
                tg.send_file(chat, "document", str(f), cap[:1000])
            except Exception as e2:
                print("telegram failed for", f.name, str(e2)[:200]); continue
        sent += 1
    print(f"telegram: sent {sent} file(s)")


if __name__ == "__main__":
    main()
