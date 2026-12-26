"""
notifier.py
Sends formatted job alerts to Telegram using the Bot API.
Requires env vars:
  TELEGRAM_BOT_TOKEN  -> token from @BotFather
  TELEGRAM_CHAT_ID    -> your personal chat id
"""

import os
import html
import requests

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_LEN = 4000  # Telegram limit is 4096; keep a safety margin


def _split_message(text: str, limit: int = MAX_LEN):
    """Split a long message into chunks on newline boundaries."""
    if len(text) <= limit:
        return [text]
    chunks = []
    current = ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > limit:
            chunks.append(current.rstrip())
            current = line
        else:
            current += ("\n" if current else "") + line
    if current:
        chunks.append(current.rstrip())
    return chunks


def send_telegram(message: str) -> bool:
    """
    Send a Telegram message (HTML parse mode).
    Returns True if at least one chunk was delivered, False otherwise.
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[notifier] Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")
        return False

    url = TELEGRAM_API.format(token=TELEGRAM_BOT_TOKEN)
    ok = False

    for chunk in _split_message(message):
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        try:
            r = requests.post(url, json=payload, timeout=30)
            if r.status_code == 200:
                ok = True
            else:
                print(f"[notifier] Telegram error {r.status_code}: {r.text[:200]}")
        except Exception as e:
            print(f"[notifier] send failed: {e}")

    return ok


def format_job_alert(job: dict, score: int, reason: str) -> str:
    """
    Build a clean, readable HTML alert for one job.
    'job' is the dict produced by feed_parser.py.
    """
    title = html.escape(job.get("title", "Sans titre"))
    company = html.escape(job.get("company", "") or "")
    city = html.escape(job.get("city", "") or "")
    contract = html.escape(job.get("contract", "") or "")
    work_mode = html.escape(job.get("work_mode", "") or "")
    source = html.escape(job.get("source", ""))
    url = job.get("url", "")
    why = html.escape(reason or "")

    meta_bits = [b for b in [company, city, contract, work_mode] if b]
    meta_line = " · ".join(meta_bits)

    lines = [
        f"🎯 <b>{title}</b>",
        f"Score : <b>{score}/100</b>",
    ]
    if meta_line:
        lines.append(f"📍 {meta_line}")
    if why:
        lines.append(f"💡 {why}")
    lines.append(f"🔗 {html.escape(url)}")
    lines.append(f"<i>Source : {source}</i>")

    return "\n".join(lines)


if __name__ == "__main__":
    # Quick manual test
    test_msg = "✅ <b>Test</b> — notifier.py fonctionne correctement."
    print("Sent:", send_telegram(test_msg))
