#!/usr/bin/env python3
"""
organize_downloads.py — Organize a folder by moving files into categorized subdirectories.

Usage:
    python organize_downloads.py [--dry-run] [path]

    --dry-run   Preview what would happen without moving anything.
    path        Directory to organize (default: ~/Downloads).
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

CATEGORIES = {
    "Images":        {"jpg", "jpeg", "png", "gif", "bmp", "svg", "webp", "ico", "tiff", "tif", "raw", "heic"},
    "Videos":        {"mp4", "mkv", "avi", "mov", "wmv", "flv", "webm", "m4v", "3gp"},
    "Audio":         {"mp3", "wav", "flac", "aac", "ogg", "m4a", "wma", "opus", "aiff"},
    "Documents":     {"pdf", "doc", "docx", "txt", "odt", "rtf", "md", "pages", "epub", "mobi"},
    "Spreadsheets":  {"xls", "xlsx", "csv", "ods", "numbers"},
    "Presentations": {"ppt", "pptx", "odp", "key"},
    "Archives":      {"zip", "tar", "gz", "bz2", "rar", "7z", "xz", "tgz", "z"},
    "Code":          {"py", "js", "ts", "html", "css", "sh", "json", "yaml", "yml", "xml",
                      "java", "c", "cpp", "h", "go", "rb", "php", "swift", "kt", "rs", "sql"},
    "Executables":   {"exe", "dmg", "pkg", "deb", "rpm", "msi", "appimage", "run", "bin"},
}

# Build a flat extension → category map for fast lookup
EXT_TO_CATEGORY = {}
for category, extensions in CATEGORIES.items():
    for ext in extensions:
        EXT_TO_CATEGORY[ext] = category


def get_category(file: Path) -> str:
    ext = file.suffix.lstrip(".").lower()
    return EXT_TO_CATEGORY.get(ext, "Other")


def unique_dest(dest: Path) -> Path:
    """Return dest unchanged if it doesn't exist, otherwise append _1, _2, …"""
    if not dest.exists():
        return dest
    stem = dest.stem
    suffix = dest.suffix
    parent = dest.parent
    counter = 1
    while True:
        candidate = parent / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def organize(target: Path, dry_run: bool) -> None:
    if not target.is_dir():
        print(f"Error: '{target}' is not a directory.", file=sys.stderr)
        sys.exit(1)

    files = [f for f in target.iterdir() if f.is_file()]

    if not files:
        print("No files found — nothing to do.")
        return

    moved = 0
    for file in sorted(files):
        category = get_category(file)
        dest_dir = target / category
        dest = unique_dest(dest_dir / file.name)

        if dry_run:
            print(f"[DRY-RUN] Would move: {file.name!s}  →  {category}/{dest.name}")
        else:
            dest_dir.mkdir(exist_ok=True)
            shutil.move(str(file), str(dest))
            print(f"Moved: {file.name!s}  →  {category}/{dest.name}")
        moved += 1

    label = "Would move" if dry_run else "Moved"
    print(f"\n{label} {moved} file{'s' if moved != 1 else ''}.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Organize files in a directory into categorized subdirectories."
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=str(Path.home() / "Downloads"),
        help="Directory to organize (default: ~/Downloads)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview actions without moving any files",
    )
    args = parser.parse_args()

    target = Path(args.path).expanduser().resolve()
    print(f"{'[DRY-RUN] ' if args.dry_run else ''}Organizing: {target}\n")
    organize(target, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
