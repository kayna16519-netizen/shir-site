# shir-site

## organize_downloads.py

סקריפט Python לארגון תיקיית ההורדות לפי קטגוריות.

A Python script to organize your Downloads folder into Hebrew-named category subfolders.

### Requirements

- Python 3.7+ (no external packages needed — standard library only)

### Usage

**Preview first (recommended — no files moved):**
```bash
python organize_downloads.py --dry-run
```

**Organize the default ~/Downloads folder:**
```bash
python organize_downloads.py
```

**Organize a custom folder:**
```bash
python organize_downloads.py /path/to/folder --dry-run
python organize_downloads.py /path/to/folder
```

### Categories Created

| תיקייה      | סוגי קבצים                                         |
|-------------|-----------------------------------------------------|
| תמונות       | jpg, jpeg, png, gif, bmp, svg, webp, ico, tiff, heic |
| וידאו        | mp4, avi, mkv, mov, wmv, flv, webm, m4v             |
| מוזיקה       | mp3, wav, flac, aac, ogg, m4a, wma                  |
| מסמכים       | pdf, docx, doc, xlsx, xls, pptx, ppt, txt, rtf, odt |
| ארכיונים     | zip, rar, 7z, tar, gz, bz2, xz                      |
| התקנות       | exe, msi, dmg, pkg, deb, rpm, appimage              |
| קוד          | py, js, ts, html, css, java, cpp, c, sh, json, xml  |
| אחר          | כל שאר הקבצים                                       |

### Features

- `--dry-run` flag to preview changes before moving anything
- Handles duplicate filenames automatically (`file_1.jpg`, `file_2.jpg`, ...)
- Skips files already in subfolders
- Creates a timestamped log file inside the organized folder
- Works on macOS, Windows, and Linux
