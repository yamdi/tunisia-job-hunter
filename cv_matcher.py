"""
cv_matcher.py
Compares a job offer against the candidate's CV using the Google Gemini API (free tier).
Returns a score 0-100 and a short explanation.
"""

import os
import json
import re
import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TunisiaJobHunter/1.0; personal use)"
}


def fetch_job_details(url: str, fallback: str = "", max_chars: int = 3500) -> str:
    """
    If the feed gave us a .md detail link, fetch its plain text so Gemini sees
    the full offer description. Otherwise return the fallback snippet.
    """
    if not url:
        return fallback

    # Only fetch markdown/text detail pages provided by the feeds (avoids heavy HTML pages)
    if url.lower().endswith((".md", ".txt")):
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            r.raise_for_status()
            text = r.text.strip()
            if text:
                # Basic markdown cleanup
                text = re.sub(r"!\[.*?\]\(.*?\)", "", text)
                text = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", text)
                text = re.sub(r"[#*_`>]+", " ", text)
                text = re.sub(r"\s+", " ", text).strip()
                return text[:max_chars]
        except Exception as e:
            print(f"[cv_matcher] detail fetch failed for {url}: {e}")

    return (fallback or "")[:max_chars]


def score_job(cv_text: str, job_title: str, job_info: str):
    """
    Returns (score: int, reason: str) or (None, error_message) on failure.
    """
    if not GEMINI_API_KEY:
        return None, "GEMINI_API_KEY is not set"

    prompt = f"""You are a strict but fair career matching assistant.
Compare the candidate's CV against the job offer below.

Rules:
- Respect the candidate's TARGET ROLES and LOCATION stated at the top of the CV.
- Focus on skills, experience, education, tools, languages, and seniority fit.
- Give a high score (80-100) only if the job is genuinely well aligned with the CV.
- Give 60-79 if partially aligned / worth considering.
- Give below 60 if poor fit or wrong field/location.
- Write the reason in one short sentence (English or French).

Return ONLY a JSON object with exactly this shape:
{{"score": <integer 0-100>, "reason": "<short sentence>"}}

CANDIDATE CV:
{cv_text[:4500]}

JOB TITLE:
{job_title}

JOB DETAILS:
{job_info[:3500]}
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    try:
        r = requests.post(
            f"{GEMINI_URL}?key={GEMINI_API_KEY}",
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw_text)
        score = int(parsed.get("score", 0))
        reason = str(parsed.get("reason", "")).strip()
        return score, reason
    except Exception as e:
        print(f"[cv_matcher] scoring failed for '{job_title}': {e}")
        return None, str(e)


if __name__ == "__main__":
    # Quick local test (requires GEMINI_API_KEY env var and cv.txt)
    if os.path.exists("cv.txt") and GEMINI_API_KEY:
        cv = open("cv.txt", encoding="utf-8").read()
        s, why = score_job(
            cv,
            "Développeur Full Stack React / Node.js",
            "Poste basé à Tunis. React, Node.js, SQL. CDI. 2 ans d'expérience.",
        )
        print("Test score:", s, "|", why)
    else:
        print("Set GEMINI_API_KEY and ensure cv.txt exists to test locally.")
