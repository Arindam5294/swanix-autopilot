"""Delivery: Telegram (reuses studio/tg.py), GitHub Release (gh CLI). The Actions artifact is uploaded by the workflow."""
import os, pathlib, sys

from util import ROOT, log, run, have


def telegram(video, caption):
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not (os.environ.get("TELEGRAM_BOT_TOKEN") and chat):
        log("telegram: secrets not set, skipping")
        return False
    sys.path.insert(0, str(ROOT / "studio"))
    try:
        import tg                                  # Studio's Telegram client (never prints the token)
        size = pathlib.Path(video).stat().st_size
        kind = "video" if size < 49 * 1024 * 1024 else "document"
        if size > 49 * 1024 * 1024:
            tg.send(chat, f"{caption}\n\nVideo is {size >> 20} MB (over Telegram's 50 MB bot limit): grab it from the Actions artifact.")
            return False
        tg.send_file(chat, kind, video, caption[:1000])
        log("telegram: sent")
        return True
    except Exception as e:
        log("telegram failed:", str(e)[:300])
        return False


def release(video, extra, title):
    if not have("gh"):
        log("release: gh CLI missing"); return None
    tag = f"motion-studio-{os.environ.get('GITHUB_RUN_ID', 'local')}"
    try:
        run(["gh", "release", "create", tag, video, *extra, "--title", f"Motion Studio: {title[:80]}",
             "--notes", "Rendered by the Motion Studio workflow.", "--prerelease"], timeout=600)
        log("release created:", tag)
        return tag
    except Exception as e:
        log("release failed:", str(e)[:300])
        return None
