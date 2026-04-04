#!/usr/bin/env python3
"""
summarize_emails.py
-------------------
מסכם את כל המיילים שהתקבלו היום מ-Gmail,
תוך שימוש ב-Claude API לסיכום כל מייל בעברית.

שימוש:
  export ANTHROPIC_API_KEY="sk-ant-..."
  python3 summarize_emails.py

הפעלה ראשונה תפתח דפדפן לאישור גישה ל-Gmail.
"""

import os
import sys
import base64
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
import anthropic

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
CREDENTIALS_FILE = os.path.join(os.path.dirname(__file__), "credentials.json")
TOKEN_FILE = os.path.join(os.path.dirname(__file__), "token.json")
CLAUDE_MODEL = "claude-sonnet-4-6"
MAX_BODY_CHARS = 2000
MAX_RESULTS = 50


# ---------------------------------------------------------------------------
# Gmail authentication
# ---------------------------------------------------------------------------

def get_gmail_service():
    """Authenticate with Gmail API and return a service object."""
    if not os.path.exists(CREDENTIALS_FILE):
        print("שגיאה: הקובץ credentials.json לא נמצא.")
        print()
        print("כדי ליצור אותו:")
        print("  1. פתח את https://console.cloud.google.com")
        print("  2. הפעל את Gmail API")
        print("  3. צור פרטי OAuth 2.0 מסוג 'Desktop app'")
        print("  4. הורד את הקובץ ושמור אותו בתיקייה זו בשם credentials.json")
        sys.exit(1)

    creds = None

    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "w") as token_file:
            token_file.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


# ---------------------------------------------------------------------------
# Query builder
# ---------------------------------------------------------------------------

def get_today_query():
    """Build a Gmail search query that returns only today's emails."""
    today = datetime.now()
    tomorrow = today + timedelta(days=1)
    after = today.strftime("%Y/%m/%d")
    before = tomorrow.strftime("%Y/%m/%d")
    return f"after:{after} before:{before}"


# ---------------------------------------------------------------------------
# Email fetching
# ---------------------------------------------------------------------------

def fetch_today_emails(service):
    """Fetch all emails received today. Returns a list of full message dicts."""
    query = get_today_query()
    result = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=MAX_RESULTS)
        .execute()
    )

    messages = result.get("messages", [])
    if not messages:
        return []

    full_messages = []
    for msg in messages:
        full = (
            service.users()
            .messages()
            .get(userId="me", id=msg["id"], format="full")
            .execute()
        )
        full_messages.append(full)

    return full_messages


# ---------------------------------------------------------------------------
# Email parsing
# ---------------------------------------------------------------------------

class _HTMLStripper(HTMLParser):
    """Minimal HTML stripper using the built-in parser (no extra deps)."""

    def __init__(self):
        super().__init__()
        self._parts = []

    def handle_data(self, data):
        self._parts.append(data)

    def get_text(self):
        text = " ".join(self._parts)
        return re.sub(r"\s+", " ", text).strip()


def _strip_html(html: str) -> str:
    stripper = _HTMLStripper()
    stripper.feed(html)
    return stripper.get_text()


def _extract_body(payload: dict) -> str:
    """Recursively extract the best available text body from a MIME payload."""
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data", "")

    if mime_type == "text/plain" and body_data:
        return base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")

    if mime_type == "text/html" and body_data:
        html = base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")
        return _strip_html(html)

    # Recurse into multipart parts (prefer plain over html)
    parts = payload.get("parts", [])
    plain_result = ""
    html_result = ""
    for part in parts:
        result = _extract_body(part)
        if part.get("mimeType") == "text/plain" and result:
            plain_result = result
        elif not html_result and result:
            html_result = result

    return plain_result or html_result


def extract_email_parts(message: dict) -> dict:
    """Extract sender, subject, and body from a full Gmail message dict."""
    headers = message.get("payload", {}).get("headers", [])
    sender = "(ללא שולח)"
    subject = "(ללא נושא)"

    for header in headers:
        name = header.get("name", "").lower()
        if name == "from":
            sender = header.get("value", sender)
        elif name == "subject":
            subject = header.get("value", subject)

    body = _extract_body(message.get("payload", {}))
    body = body[:MAX_BODY_CHARS]

    return {"sender": sender, "subject": subject, "body": body}


# ---------------------------------------------------------------------------
# Claude summarization
# ---------------------------------------------------------------------------

def summarize_with_claude(client: anthropic.Anthropic, subject: str, body: str, sender: str) -> str:
    """Return a one-sentence Hebrew summary of the email."""
    system_prompt = (
        "אתה עוזר שמסכם מיילים בעברית. "
        "קרא את תוכן המייל ותן סיכום קצר של משפט אחד בעברית. "
        "הסיכום צריך להיות ברור, תמציתי, ולהסביר מה רוצה השולח או מה עיקר המסר. "
        "אל תוסיף הקדמה או סיום - רק את משפט הסיכום עצמו."
    )

    user_message = f"נושא: {subject}\nשולח: {sender}\n\nתוכן המייל:\n{body}"

    try:
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=150,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        return response.content[0].text.strip()
    except Exception:
        return "(שגיאה בסיכום)"


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def print_summary(results: list):
    """Print all email summaries to the terminal."""
    date_str = datetime.now().strftime("%d/%m/%Y")
    print(f"\n📬 סיכום מיילים - {date_str}\n")
    print("-" * 50)

    for item in results:
        print(f"\n{item['index']}. מאת:  {item['sender']}")
        print(f"   נושא:  {item['subject']}")
        print(f"   סיכום: {item['summary']}")

    print()
    print("-" * 50)
    count = len(results)
    if count == 1:
        print(f"נמצא מייל אחד להיום.")
    else:
        print(f"נמצאו {count} מיילים להיום.")
    print()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    sys.stdout.reconfigure(encoding="utf-8")

    # Validate Claude API key
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("שגיאה: לא נמצא ANTHROPIC_API_KEY בסביבה.")
        print("הגדר אותו עם:  export ANTHROPIC_API_KEY='sk-ant-...'")
        sys.exit(1)

    print("מתחבר ל-Gmail...")
    service = get_gmail_service()

    print("מחפש מיילים מהיום...")
    messages = fetch_today_emails(service)

    if not messages:
        date_str = datetime.now().strftime("%d/%m/%Y")
        print(f"\nאין מיילים חדשים להיום ({date_str}).\n")
        return

    claude = anthropic.Anthropic(api_key=api_key)
    results = []

    for i, msg in enumerate(messages, 1):
        parts = extract_email_parts(msg)
        print(f"  מסכם מייל {i}/{len(messages)}: {parts['subject'][:50]}...", end="\r")
        summary = summarize_with_claude(claude, parts["subject"], parts["body"], parts["sender"])
        results.append({**parts, "summary": summary, "index": i})

    # Clear the progress line
    print(" " * 80, end="\r")

    print_summary(results)


if __name__ == "__main__":
    main()
