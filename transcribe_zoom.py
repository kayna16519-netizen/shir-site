#!/usr/bin/env python3
"""
transcribe_zoom.py - תמלול וסיכום הקלטות זום בעברית

שימוש:
    python transcribe_zoom.py <קובץ_הקלטה.mp4>

פלט:
    <שם_קובץ>_summary.txt — מכיל סיכום מובנה ותמלול מלא
"""

import os
import sys
import math
import tempfile
import subprocess
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

SUPPORTED_EXTENSIONS = {".mp4", ".m4a", ".wav", ".mp3", ".webm"}
WHISPER_MAX_BYTES = 24 * 1024 * 1024  # 24MB (safety margin under 25MB limit)
CHUNK_DURATION_SEC = 10 * 60  # 10 minutes per chunk


def check_ffmpeg():
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


def extract_audio(video_path: Path, output_path: Path):
    """מחלץ את רצועת השמע מקובץ MP4 ל-WAV."""
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(output_path),
        ],
        capture_output=True,
        check=True,
    )


def split_audio(audio_path: Path, chunk_dir: Path) -> list[Path]:
    """מחלק קובץ שמע לחתיכות קטנות אם גדול מ-25MB."""
    file_size = audio_path.stat().st_size
    if file_size <= WHISPER_MAX_BYTES:
        return [audio_path]

    # חישוב מספר החתיכות הנדרשות
    num_chunks = math.ceil(file_size / WHISPER_MAX_BYTES)
    chunk_paths = []

    for i in range(num_chunks):
        start = i * CHUNK_DURATION_SEC
        chunk_path = chunk_dir / f"chunk_{i:03d}.wav"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(audio_path),
                "-ss", str(start),
                "-t", str(CHUNK_DURATION_SEC),
                "-acodec", "pcm_s16le",
                "-ar", "16000",
                "-ac", "1",
                str(chunk_path),
            ],
            capture_output=True,
            check=True,
        )
        if chunk_path.stat().st_size > 0:
            chunk_paths.append(chunk_path)

    return chunk_paths


def transcribe_chunks(chunk_paths: list[Path], openai_client) -> str:
    """מתמלל את כל החתיכות ומחבר לתמלול אחד."""
    parts = []
    total = len(chunk_paths)
    for idx, chunk in enumerate(chunk_paths, 1):
        print(f"  מתמלל חלק {idx}/{total}...")
        with open(chunk, "rb") as f:
            result = openai_client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                language="he",
            )
        parts.append(result.text)
    return "\n".join(parts)


def summarize(transcript: str, anthropic_client) -> str:
    """מסכם את התמלול בעברית באמצעות Claude."""
    prompt = f"""אתה עוזר מנהלתי מקצועי. קיבלת תמלול של פגישת זום בעברית.
צור סיכום מובנה הכולל את הסעיפים הבאים (אם יש מידע רלוונטי):

1. **נושא הפגישה** — מהו הנושא המרכזי שנדון?
2. **משתתפים** — מי השתתף (אם הוזכר)?
3. **נקודות עיקריות** — מה עלה בדיון?
4. **החלטות שהתקבלו** — אילו החלטות התקבלו?
5. **משימות ואחריות** — מי עושה מה ועד מתי?

כתוב את הסיכום בעברית ברורה ותמציתית. אם נושא מסוים לא הוזכר, ניתן לדלג עליו.

תמלול הפגישה:
{transcript}"""

    message = anthropic_client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text


def write_output(output_path: Path, summary: str, transcript: str, source_file: str):
    """כותב את הפלט לקובץ טקסט."""
    divider = "=" * 60
    content = f"""{divider}
סיכום פגישה: {source_file}
{divider}

{summary}

{divider}
תמלול מלא
{divider}

{transcript}
"""
    output_path.write_text(content, encoding="utf-8")


def main():
    if len(sys.argv) < 2:
        print("שימוש: python transcribe_zoom.py <קובץ_הקלטה>")
        print("פורמטים נתמכים:", ", ".join(SUPPORTED_EXTENSIONS))
        sys.exit(1)

    input_path = Path(sys.argv[1])

    # בדיקות בסיסיות
    if not input_path.exists():
        print(f"שגיאה: הקובץ '{input_path}' לא נמצא.")
        sys.exit(1)

    if input_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        print(f"שגיאה: פורמט '{input_path.suffix}' אינו נתמך.")
        print("פורמטים נתמכים:", ", ".join(SUPPORTED_EXTENSIONS))
        sys.exit(1)

    # בדיקת מפתחות API
    openai_key = os.getenv("OPENAI_API_KEY")
    anthropic_key = os.getenv("ANTHROPIC_API_KEY")

    if not openai_key:
        print("שגיאה: מפתח OPENAI_API_KEY חסר.")
        print("צרי קובץ .env על פי .env.example והוסיפי את המפתחות שלך.")
        sys.exit(1)

    if not anthropic_key:
        print("שגיאה: מפתח ANTHROPIC_API_KEY חסר.")
        print("צרי קובץ .env על פי .env.example והוסיפי את המפתחות שלך.")
        sys.exit(1)

    # ייבוא ספריות
    try:
        import openai
        import anthropic
    except ImportError as e:
        print(f"שגיאה: ספרייה חסרה — {e}")
        print("הרצי: pip install -r requirements.txt")
        sys.exit(1)

    openai_client = openai.OpenAI(api_key=openai_key)
    anthropic_client = anthropic.Anthropic(api_key=anthropic_key)

    output_path = input_path.parent / (input_path.stem + "_summary.txt")

    print(f"\n📁 קובץ קלט: {input_path.name}")
    print(f"📄 קובץ פלט: {output_path.name}\n")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        audio_path = input_path

        # חילוץ שמע מ-MP4 אם צריך
        if input_path.suffix.lower() == ".mp4":
            if not check_ffmpeg():
                print("שגיאה: ffmpeg לא מותקן.")
                print("התקני ffmpeg: https://ffmpeg.org/download.html")
                sys.exit(1)
            print("🎵 מחלץ שמע מהוידאו...")
            audio_path = tmp / "audio.wav"
            extract_audio(input_path, audio_path)

        # חלוקה לחתיכות אם קובץ גדול
        print("✂️  מכין קבצים לתמלול...")
        chunks = split_audio(audio_path, tmp)

        # תמלול
        print(f"🎤 מתמלל ({len(chunks)} חלקים)...")
        transcript = transcribe_chunks(chunks, openai_client)

        if not transcript.strip():
            print("אזהרה: התמלול יצא ריק. בדקי שהקובץ מכיל שמע.")
            sys.exit(1)

        # סיכום
        print("✍️  מסכם בעזרת Claude...")
        summary = summarize(transcript, anthropic_client)

        # שמירה
        write_output(output_path, summary, transcript, input_path.name)

    print(f"\n✅ הושלם! הקובץ נשמר: {output_path}")


if __name__ == "__main__":
    main()
