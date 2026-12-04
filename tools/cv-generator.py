#!/usr/bin/env python3
"""Print the CVs to PDF.

Every CV lives in cv/<role>/ as a hand-written HTML file; it is the source of
truth and this script never touches it. It only prints each
cv/<role>/Giacomo_Guaresi_CV_<NAME>.html to the PDF with the same name next to
it, with headless Chrome, and reports the page count so a CV that has spilled
past two pages does not go unnoticed.

Only cv/full-stack/*.pdf is published by the Pages workflow; the other roles
stay in the repo.

Usage:
    python3 tools/cv-generator.py                       # every CV
    python3 tools/cv-generator.py --role hardware       # one role
    python3 tools/cv-generator.py --role full-stack,manutentore
"""

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CV_DIR = os.path.join(ROOT, "cv")
MAX_PAGES = 2

CHROME_NAMES = ("google-chrome", "google-chrome-stable", "chromium",
                "chromium-browser", "microsoft-edge")
CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)


def find_chrome():
    for name in CHROME_NAMES:
        path = shutil.which(name)
        if path:
            return path
    for path in CHROME_PATHS:
        if os.path.exists(path):
            return path
    return None


def to_pdf(chrome, html_path, pdf_path):
    subprocess.run([
        chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
        "--no-pdf-header-footer", "--virtual-time-budget=4000",
        f"--print-to-pdf={pdf_path}", "file://" + html_path,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def page_count(pdf_path):
    with open(pdf_path, "rb") as handle:
        return len(re.findall(rb"/Type\s*/Page[^s]", handle.read()))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--role", default="", help="comma separated folders in cv/ (default: all)")
    args = parser.parse_args()

    roles = sorted(d for d in os.listdir(CV_DIR) if os.path.isdir(os.path.join(CV_DIR, d)))
    wanted = [r.strip() for r in args.role.split(",") if r.strip()] or roles
    for role in wanted:
        if role not in roles:
            sys.exit(f"unknown role {role!r}; available: {', '.join(roles)}")

    chrome = find_chrome()
    if not chrome:
        sys.exit("No Chrome/Chromium found: open the cv/*/*.html files and print them to PDF by hand.")

    too_long = False
    for role in wanted:
        for html_path in sorted(glob.glob(os.path.join(CV_DIR, role, "*.html"))):
            pdf_path = os.path.splitext(html_path)[0] + ".pdf"
            to_pdf(chrome, html_path, pdf_path)

            pages = page_count(pdf_path)
            too_long = too_long or pages > MAX_PAGES
            print(f"wrote {os.path.relpath(pdf_path, ROOT)} "
                  f"({os.path.getsize(pdf_path) / 1024:.0f} KB, {pages} page{'s' if pages != 1 else ''})"
                  f"{'   <- over ' + str(MAX_PAGES) + ' pages' if pages > MAX_PAGES else ''}")

    if too_long:
        sys.exit(1)


if __name__ == "__main__":
    main()
