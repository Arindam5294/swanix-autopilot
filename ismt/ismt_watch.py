#!/usr/bin/env python3
"""ISMT Watch: CFTRI pe ISMT (Flour Milling) 46th batch / 2026-27 ka notice aate hi Telegram pe 🚨 alert + pin."""
import json, os, re, sys, time, html, pathlib, urllib.request, urllib.parse

BASE = "https://www.cftri.res.in"
PAGES = [
    BASE + "/announcements?category=admission",
    BASE + "/announcements",
    "https://admissions.cftri.res.in/",
]
KEY = re.compile(r"ismt|flour\s*milling", re.I)
SEEN_FILE = pathlib.Path(__file__).with_name("seen.json")
# Pehle se maujood ISMT notices (inpe alert nahi aayega)
BASELINE = {
    "/sites/default/files/announcements/2026-01/ISMT_Selection_List_45th_Batch_2026.pdf",
    "/sites/default/files/announcements/2025-10/ISMT-Admission-Brochure-2025-26.pdf",
    "/announcements/admission-one-year-certificate-course-residential-flour-milling-technology-ismt-2025-26",
    "/sites/default/files/announcements/2025-01/44th-ISMT-BATCH.pdf",
    "/sites/default/files/announcements/2024-09/ISMT-Admission-Brochure-2024-25.pdf",
}

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "ignore")

def tg(method, **data):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print("No Telegram secrets"); return {}
    data["chat_id"] = chat
    body = urllib.parse.urlencode(data).encode()
    return json.loads(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/{method}", body, timeout=30).read())

def norm(h):
    h = html.unescape(h)
    for p in ("https://www.cftri.res.in", "https://cftri.res.in", "http://www.cftri.res.in"):
        if h.startswith(p): h = h[len(p):]
    return h

def main():
    seen = set(json.loads(SEEN_FILE.read_text())) if SEEN_FILE.exists() else set()
    seen |= BASELINE
    found, errors = {}, 0
    for page in PAGES:
        try:
            src = get(page)
        except Exception as e:
            print("fetch fail", page, e); errors += 1; continue
        for href, text in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', src, re.S):
            t = re.sub(r"<[^>]+>|\s+", " ", html.unescape(text)).strip()
            h = norm(href)
            if (KEY.search(t) or KEY.search(h)) and not h.startswith(("/announcements?", "/technology_development")):
                found.setdefault(h, t)
    if errors == len(PAGES):
        sys.exit("Saare pages fail hue")
    new = {h: t for h, t in found.items() if h not in seen}
    print("ISMT links:", len(found), "naye:", len(new))
    for h, t in new.items():
        url = h if h.startswith("http") else BASE + h
        tg("sendMessage", text="🚨")  # akela emoji Telegram pe bada dikhta hai
        r = tg("sendMessage", parse_mode="HTML", disable_web_page_preview="false", text=(
            "🔴🔴🔴🔴🔴🔴🔴🔴\n<b>🚨 ISMT NOTICE AA GAYA! 🚨</b>\n"
            "<b>FLOUR MILLING (CFTRI) – ABHI APPLY KARO</b>\n🔴🔴🔴🔴🔴🔴🔴🔴\n\n"
            f"{html.escape(t or 'New ISMT notice')}\n\n{url}\n\nForm: https://admissions.cftri.res.in/"))
        mid = r.get("result", {}).get("message_id")
        if mid:
            try: tg("pinChatMessage", message_id=mid)
            except Exception as e: print("pin fail", e)
        time.sleep(2)
    SEEN_FILE.write_text(json.dumps(sorted(seen | set(found)), indent=1))

if __name__ == "__main__":
    main()
