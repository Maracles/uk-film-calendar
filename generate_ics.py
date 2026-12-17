#!/usr/bin/env python3
"""Build the UK film release calendar feeds from the Airtable "Screenings" table.

Writes one .ics file per screening type into docs/ (served by GitHub Pages):
  nationwide.ics, special.ics, festivals.ics, streaming.ics, ticket-alerts.ics

Ticket alerts come from two places:
  * any screening with a "Tickets on sale" time -> a timed event 24 hours before
    the sale, with a built-in reminder
  * rows whose Type is "⏰ Ticket alert" (added by hand), timed at "Start time",
    or 09:00 UK time on "Date" if no time is set

Data source:
  * live:  AIRTABLE_TOKEN env var (read-only personal access token)
  * local: --snapshot path/to/screenings.json (same shape as the Airtable API)

Standard library only, so it runs anywhere with Python 3.9+.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_ID = "appxzar1LStw682TD"
SCREENINGS_TABLE = "Screenings"
CINEMAS_TABLE = "Cinemas"
UK = ZoneInfo("Europe/London")
UTC = dt.timezone.utc
UID_DOMAIN = "uk-film-calendar"

FEEDS = {
    "🎬 Nationwide release": ("nationwide", "🎬 UK Film – Nationwide releases"),
    "🎟️ Special screening": ("special", "🎟️ UK Film – Special screenings"),
    "🏆 Festival": ("festivals", "🏆 UK Film – Festivals"),
    "📺 Streaming premiere": ("streaming", "📺 UK Film – Streaming premieres"),
    "⏰ Ticket alert": ("ticket-alerts", "⏰ UK Film – Ticket alerts"),
}
ALERT_TYPE = "⏰ Ticket alert"


# --------------------------------------------------------------------------- data

def airtable_get(table: str, token: str) -> list[dict]:
    """Return all records of a table as {"id": ..., "fields": {name: value}}."""
    records, offset = [], None
    while True:
        params = {"pageSize": "100"}
        if offset:
            params["offset"] = offset
        url = (f"https://api.airtable.com/v0/{BASE_ID}/{urllib.parse.quote(table)}?"
               + urllib.parse.urlencode(params))
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            page = json.load(resp)
        records += page["records"]
        offset = page.get("offset")
        if not offset:
            return records


def load_records(snapshot: str | None) -> list[dict]:
    if snapshot:
        return json.loads(Path(snapshot).read_text())["records"]
    token = os.environ.get("AIRTABLE_TOKEN")
    if not token:
        sys.exit("Set AIRTABLE_TOKEN or pass --snapshot")
    cinemas = {r["id"]: r["fields"].get("Cinema", "") for r in airtable_get(CINEMAS_TABLE, token)}
    records = airtable_get(SCREENINGS_TABLE, token)
    for r in records:  # replace linked cinema IDs with names
        r["fields"]["Cinema"] = [cinemas.get(c, c) for c in r["fields"].get("Cinema", [])]
    return records


# --------------------------------------------------------------------------- iCal helpers

def esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def fold(line: str) -> str:
    """Fold to 75 octets per RFC 5545 without splitting UTF-8 characters."""
    out, cur = [], b""
    for ch in line:
        b = ch.encode()
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode())
            cur = b""
        cur += b
    out.append(cur.decode())
    return "\r\n ".join(out)


def utc_stamp(t: dt.datetime) -> str:
    return t.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def parse_dt(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def event(uid: str, summary: str, description: str, *, day: dt.date | None = None,
          start: dt.datetime | None = None, minutes: int = 30, url: str | None = None,
          alarm: bool = False, cancelled: bool = False, stamp: dt.datetime) -> list[str]:
    # DTSTAMP uses the record's creation time so unchanged data gives identical files
    lines = ["BEGIN:VEVENT", f"UID:{uid}@{UID_DOMAIN}", f"DTSTAMP:{utc_stamp(stamp)}"]
    if start is not None:
        lines += [f"DTSTART:{utc_stamp(start)}",
                  f"DTEND:{utc_stamp(start + dt.timedelta(minutes=minutes))}"]
    else:
        lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + dt.timedelta(days=1):%Y%m%d}",
                  "TRANSP:TRANSPARENT"]
    lines += [f"SUMMARY:{esc(summary)}", f"DESCRIPTION:{esc(description)}"]
    if url:
        lines.append(f"URL:{url}")
    if cancelled:
        lines.append("STATUS:CANCELLED")
    if alarm:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(summary)}",
                  "TRIGGER:PT0M", "END:VALARM"]
    lines.append("END:VEVENT")
    return lines


def calendar(name: str, events: list[list[str]]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//uk-film-calendar//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"NAME:{esc(name)}",
             f"X-WR-CALNAME:{esc(name)}", "X-WR-TIMEZONE:Europe/London",
             "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for e in events:
        lines += e
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


# --------------------------------------------------------------------------- build

def name_of(value) -> str:
    """Single selects come back as a string (API) or {"name": ...} (connector)."""
    return value.get("name", "") if isinstance(value, dict) else (value or "")


def describe(f: dict) -> str:
    parts = [f.get("Event details", "").strip()]
    facts = []
    if f.get("Cinema"):
        facts.append("Where: " + ", ".join(name_of(c) for c in f["Cinema"]))
    if f.get("Festival / platform"):
        facts.append("Via: " + f["Festival / platform"])
    if f.get("Format"):
        facts.append("Format: " + ", ".join(name_of(x) for x in f["Format"]))
    status, precision = name_of(f.get("Status")), name_of(f.get("Date precision"))
    if status:
        facts.append("Status: " + status + (f" ({precision})" if precision else ""))
    if f.get("Tickets on sale"):
        sale = parse_dt(f["Tickets on sale"]).astimezone(UK)
        facts.append(f"Tickets on sale: {sale:%a %d %b %Y, %H:%M}")
    if f.get("Ticket link"):
        facts.append("Tickets: " + f["Ticket link"])
    if f.get("Source"):
        facts.append("Source: " + f["Source"])
    if facts:
        parts.append("\n".join(facts))
    return "\n\n".join(p for p in parts if p)


def strip_emoji_prefix(title: str) -> str:
    return title.split(" ", 1)[1] if title[:1] and not title[0].isalnum() else title


def build(records: list[dict]) -> dict[str, str]:
    buckets: dict[str, list[list[str]]] = {slug: [] for slug, _ in FEEDS.values()}
    for r in records:
        f = r.get("fields", {})
        stamp = parse_dt(r.get("createdTime", "2026-01-01T00:00:00Z"))
        title, kind = f.get("Screening"), name_of(f.get("Type"))
        if not title or kind not in FEEDS:
            continue  # blank or unclassified row
        slug = FEEDS[kind][0]
        cancelled = name_of(f.get("Status")) == "Cancelled"
        desc = describe(f)
        url = f.get("Ticket link") or f.get("Source")

        if kind == ALERT_TYPE:  # hand-made alert
            if f.get("Start time"):
                start = parse_dt(f["Start time"])
            elif f.get("Date"):
                day = dt.date.fromisoformat(f["Date"])
                start = dt.datetime.combine(day, dt.time(9, 0), UK).astimezone(UTC)
            else:
                continue
            buckets[slug].append(event(r["id"], title, desc, start=start, url=url,
                                       alarm=True, cancelled=cancelled, stamp=stamp))
        elif f.get("Start time") or f.get("Date"):
            if f.get("Start time"):
                ev = event(r["id"], title, desc, start=parse_dt(f["Start time"]),
                           minutes=150, url=url, cancelled=cancelled, stamp=stamp)
            else:
                ev = event(r["id"], title, desc, day=dt.date.fromisoformat(f["Date"]),
                           url=url, cancelled=cancelled, stamp=stamp)
            buckets[slug].append(ev)

        if f.get("Tickets on sale") and kind != ALERT_TYPE:  # automatic 24h alert
            sale = parse_dt(f["Tickets on sale"])
            sale_uk = sale.astimezone(UK)
            summary = f"⏰ Tickets on sale tomorrow {sale_uk:%H:%M} – {strip_emoji_prefix(title)}"
            buckets["ticket-alerts"].append(event(
                r["id"] + "-onsale", summary, desc, start=sale - dt.timedelta(hours=24),
                url=url, alarm=True, cancelled=cancelled, stamp=stamp))

    return {slug: calendar(name, buckets[slug]) for slug, name in FEEDS.values()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--snapshot", help="read records from a JSON file instead of Airtable")
    ap.add_argument("--out", default="docs", help="output folder (default: docs)")
    args = ap.parse_args()

    feeds = build(load_records(args.snapshot))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for slug, text in feeds.items():
        (out / f"{slug}.ics").write_text(text, encoding="utf-8", newline="")
        print(f"{slug}.ics: {text.count('BEGIN:VEVENT')} events")


if __name__ == "__main__":
    main()
