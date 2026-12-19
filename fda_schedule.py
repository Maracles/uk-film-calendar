#!/usr/bin/env python3
"""Read the Film Distributors' Association UK release schedule (data from Comscore).

Prints JSON: one entry per film with its UK release date, distributor,
director and number of locations, for the months asked for.

  python fda_schedule.py 2027-01 2027-02          # specific months
  python fda_schedule.py --ahead 12               # this month + next 11
  python fda_schedule.py --ahead 12 --find "slayground" "panic carefully"

--find keeps only films whose title contains one of the words given
(case-insensitive, punctuation ignored). Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import time
import urllib.request

URL = ("https://filmdistributorsassociation.com/release-schedule/"
       "past-present-and-future-releases/?showYear={y}&showMonth={m}")
DATE_RE = re.compile(r'<div class="release-date-row">\s*<p>\s*\w+day (\d{1,2} \w+ \d{4})\s*</p>')
ROW_RE = re.compile(r'<div class="film-summary-row">(.*?)(?=<div class="film-summary-row">|'
                    r'<div class="release-date-row">|$)', re.S)


def text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def field(row: str, label: str) -> str:
    m = re.search(rf"<strong>{label}:\s*</strong>(.*?)</div>", row, re.S)
    return text(m.group(1)) if m else ""


def month(year: int, mon: int) -> list[dict]:
    req = urllib.request.Request(URL.format(y=year, m=dt.date(year, mon, 1).strftime("%B")),
                                 headers={"User-Agent": "Mozilla/5.0 (uk-film-calendar)"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        page = resp.read().decode("utf-8", "replace")
    films = []
    # split the page at date headings; each chunk's films belong to that date
    parts = DATE_RE.split(page)
    for i in range(1, len(parts) - 1, 2):
        day = dt.datetime.strptime(parts[i], "%d %B %Y").date()
        for row in ROW_RE.findall(parts[i + 1]):
            title = re.search(r'<h4 class="film-title">(.*?)</h4>', row, re.S)
            if not title:
                continue
            dist = re.search(r'<div class="distributor">(.*?)</div>\s*<div class="people">', row, re.S)
            dist_txt = ""
            if dist:
                alt = re.search(r'alt="([^"]*)"', dist.group(1))
                dist_txt = text(dist.group(1)) or (alt.group(1).replace(" Logo", "") if alt else "")
            films.append({"date": day.isoformat(), "title": text(title.group(1)),
                          "distributor": dist_txt, "director": field(row, "Director"),
                          "locations": field(row, "Locations")})
    return films


def norm(s: str) -> str:
    return re.sub(r"[^0-9a-z]+", " ", s.casefold().replace("&", "and")).strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("months", nargs="*", help="YYYY-MM")
    ap.add_argument("--ahead", type=int, help="this month plus the next N-1 months")
    ap.add_argument("--find", nargs="*", default=[], help="title words to keep")
    args = ap.parse_args()

    wanted = [tuple(map(int, m.split("-"))) for m in args.months]
    if args.ahead:
        y, m = dt.date.today().year, dt.date.today().month
        for _ in range(args.ahead):
            wanted.append((y, m))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    if not wanted:
        ap.error("give months or --ahead")

    out = []
    for y, m in wanted:
        out += month(y, m)
        time.sleep(1)  # be polite
    if args.find:
        keys = [norm(f) for f in args.find]
        out = [f for f in out if any(k in norm(f["title"]) for k in keys)]
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
