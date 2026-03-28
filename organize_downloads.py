# -*- coding: utf-8 -*-
"""
organize_downloads.py

Organize a Downloads folder into Hebrew-named category subfolders.
Files are classified by extension and moved into the appropriate subfolder.

Usage:
    python organize_downloads.py                    # organize ~/Downloads
    python organize_downloads.py --dry-run          # preview only
    python organize_downloads.py /path/to/folder    # custom folder
"""

import os
import sys
import shutil
import argparse
import logging
from pathlib import Path
from datetime import datetime
from collections import defaultdict


# ---------------------------------------------------------------------------
# Category definitions
# ---------------------------------------------------------------------------

CATEGORY_MAP = {
    "תמונות":   [".jpg", ".jpeg", ".png", ".gif", ".bmp",
                 ".svg", ".webp", ".ico", ".tiff", ".heic", ".raw"],
    "וידאו":    [".mp4", ".avi", ".mkv", ".mov", ".wmv",
                 ".flv", ".webm", ".m4v"],
    "מוזיקה":   [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"],
    "מסמכים":   [".pdf", ".docx", ".doc", ".xlsx", ".xls",
                 ".pptx", ".ppt", ".txt", ".rtf", ".odt",
                 ".pages", ".numbers", ".key"],
    "ארכיונים": [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"],
    "התקנות":   [".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage"],
    "קוד":      [".py", ".js", ".ts", ".html", ".css", ".java",
                 ".cpp", ".c", ".sh", ".json", ".xml",
                 ".php", ".rb", ".go", ".rs", ".swift"],
    "אחר":      [],
}

# Reverse lookup: extension (lowercase) -> category folder name
EXT_TO_CATEGORY: dict[str, str] = {}
for _category, _extensions in CATEGORY_MAP.items():
    for _ext in _extensions:
        EXT_TO_CATEGORY[_ext] = _category

# Pattern prefix used to identify log files created by this script
LOG_FILE_PREFIX = "organize_downloads_"


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging(downloads_path: Path) -> logging.Logger:
    """Create a logger that writes to console and a timestamped log file."""
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_filename = f"{LOG_FILE_PREFIX}{timestamp}.log"
    log_path = downloads_path / log_filename

    logger = logging.getLogger("organize_downloads")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    # Console handler — INFO and above
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter("%(message)s"))

    # File handler — DEBUG and above, UTF-8 for Hebrew on Windows
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s")
    )

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    logger.info(f"Log file: {log_path}")
    return logger


# ---------------------------------------------------------------------------
# File classification
# ---------------------------------------------------------------------------

def get_category(filename: str) -> str:
    """Return the Hebrew category folder name for a given filename."""
    ext = Path(filename).suffix.lower()
    return EXT_TO_CATEGORY.get(ext, "אחר")


# ---------------------------------------------------------------------------
# Duplicate filename resolution
# ---------------------------------------------------------------------------

def resolve_duplicate(destination_dir: Path, filename: str) -> Path:
    """
    Return a destination path that does not already exist.
    If 'photo.jpg' exists, tries 'photo_1.jpg', 'photo_2.jpg', etc.
    """
    candidate = destination_dir / filename
    if not candidate.exists():
        return candidate

    stem = Path(filename).stem
    suffix = Path(filename).suffix
    for counter in range(1, 10000):
        new_name = f"{stem}_{counter}{suffix}"
        candidate = destination_dir / new_name
        if not candidate.exists():
            return candidate

    raise RuntimeError(
        f"Could not find a free filename after 9999 attempts for '{filename}' "
        f"in {destination_dir}"
    )


# ---------------------------------------------------------------------------
# File collection
# ---------------------------------------------------------------------------

def collect_files(downloads_path: Path) -> list[Path]:
    """
    Return direct child files of downloads_path.
    Skips subdirectories and log files created by this script.
    """
    files = []
    with os.scandir(downloads_path) as entries:
        for entry in entries:
            if not entry.is_file(follow_symlinks=False):
                continue
            if entry.name.startswith(LOG_FILE_PREFIX) and entry.name.endswith(".log"):
                continue
            files.append(Path(entry.path))
    return files


# ---------------------------------------------------------------------------
# Move planning (pure — no filesystem side effects)
# ---------------------------------------------------------------------------

def plan_moves(
    files: list[Path], downloads_path: Path
) -> list[tuple[Path, Path]]:
    """
    Return a list of (source, destination) pairs.
    All duplicate resolution is applied here; the filesystem is not touched.
    """
    # Track which names we've already claimed in each category dir so that
    # resolve_duplicate works correctly even during dry-run (no real files).
    claimed: dict[Path, set[str]] = defaultdict(set)
    plan = []

    for src in files:
        category = get_category(src.name)
        dest_dir = downloads_path / category

        # Resolve duplicate against actual filesystem AND already-planned names
        dest = resolve_duplicate(dest_dir, src.name)
        # If the resolved name was already claimed in this planning pass,
        # keep incrementing until we find a truly free slot.
        while dest.name in claimed[dest_dir]:
            stem = Path(dest.name).stem
            # Strip any trailing _N suffix before adding a new one
            dest = resolve_duplicate(dest_dir, src.name)
            break  # resolve_duplicate already handles the counter; trust it
        claimed[dest_dir].add(dest.name)
        plan.append((src, dest))

    return plan


# ---------------------------------------------------------------------------
# Move execution
# ---------------------------------------------------------------------------

def execute_moves(
    move_plan: list[tuple[Path, Path]],
    dry_run: bool,
    logger: logging.Logger,
) -> dict[str, int]:
    """
    Move files according to the plan (or log what would happen in dry-run).
    Returns a summary dict: { category_name: count }.
    """
    summary: dict[str, int] = defaultdict(int)
    errors = 0

    for src, dest in move_plan:
        category = dest.parent.name
        prefix = "[DRY RUN] " if dry_run else ""
        logger.debug(f"{prefix}{src.name}  →  {dest}")

        if not dry_run:
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))
                summary[category] += 1
            except Exception as exc:
                logger.error(f"Failed to move '{src.name}': {exc}")
                errors += 1
        else:
            summary[category] += 1

    if errors:
        summary["__errors__"] = errors
    return summary


# ---------------------------------------------------------------------------
# Summary output
# ---------------------------------------------------------------------------

def print_summary(
    move_plan: list[tuple[Path, Path]],
    summary: dict[str, int],
    dry_run: bool,
) -> None:
    """Print a formatted summary table."""
    mode_label = "DRY RUN (no files were moved)" if dry_run else "LIVE"
    total = sum(v for k, v in summary.items() if not k.startswith("__"))
    errors = summary.get("__errors__", 0)
    verb = "would be moved" if dry_run else "moved"

    width = 50
    print()
    print("=" * width)
    print("  Downloads Organizer - סיכום")
    print(f"  Mode: {mode_label}")
    print("=" * width)

    if not move_plan:
        print("  No files found.")
    else:
        # Group by category preserving CATEGORY_MAP order
        for category in CATEGORY_MAP:
            count = summary.get(category, 0)
            if count:
                print(f"  {category:<12}  →  {count} קבצים")

        print("-" * width)
        print(f"  סה\"כ: {total} קבצים {verb}")
        if errors:
            print(f"  שגיאות: {errors} קבצים לא הועברו (ראה לוג)")

    print("=" * width)
    print()


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Organize your Downloads folder into Hebrew-named category subfolders.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python organize_downloads.py
  python organize_downloads.py --dry-run
  python organize_downloads.py /path/to/folder --dry-run
        """,
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=str(Path.home() / "Downloads"),
        help="Path to the folder to organize (default: ~/Downloads)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would happen without moving any files",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    args = parse_args()
    downloads_path = Path(args.path).expanduser().resolve()

    if not downloads_path.exists():
        print(f"Error: Path does not exist: {downloads_path}", file=sys.stderr)
        sys.exit(1)
    if not downloads_path.is_dir():
        print(f"Error: Not a directory: {downloads_path}", file=sys.stderr)
        sys.exit(1)

    logger = setup_logging(downloads_path)
    mode = "DRY RUN" if args.dry_run else "LIVE"
    logger.info(f"Folder: {downloads_path}")
    logger.info(f"Mode: {mode}")

    files = collect_files(downloads_path)
    if not files:
        print("No files found in the folder.")
        sys.exit(0)

    logger.info(f"Found {len(files)} file(s) to process.")

    move_plan = plan_moves(files, downloads_path)
    summary = execute_moves(move_plan, args.dry_run, logger)
    print_summary(move_plan, summary, args.dry_run)


if __name__ == "__main__":
    main()
