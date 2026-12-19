#!/usr/bin/env python3
"""Daily TMDB check: keep Airtable titles and UK release dates up to date.

For every film in "Master Films" that has a TMDB ID, look the film up on TMDB
(the ID never changes, even when the title does) and:

  * Title  - if TMDB's title differs (e.g. a working title is replaced by the
             real one), rename the film and its screenings and log the change.
  * Dates  - compare TMDB's UK (GB) cinema release date with the film's
             upcoming "🎬 Nationwide release" screening, following the
             two-source rule:
               - same date, previously FDA-only  -> promote to Confirmed
               - placeholder / Expected date     -> move to TMDB's date, Expected
               - Confirmed date that TMDB now disputes -> leave it, add a
                 CONFLICT note for a human (or Claude) to check

It never deletes anything and never creates films. Every change is logged in
the record's notes with the date and "TMDB sync".

Env vars:  TMDB_TOKEN (TMDB v4 read token), AIRTABLE_WRITE_TOKEN
           (Airtable token with data.records:read + data.records:write on this
           base only). Use --dry-run to print the planned changes and write
           nothing; --films/--screenings read local JSON snapshots instead of
           Airtable (implies --dry-run).

Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

BASE_ID = "appxzar1LStw682TD"
FILMS_TABLE = "Master Films"
SCREENINGS_TABLE = "Screenings"
NATIONWIDE = "🎬 Nationwide release"
EXACT_DAY = "Exact day"
TODAY = dt.date.today()
EXPORT: dict[str, dict] = {}  # TMDB release data per film, for the cloud research task
STAMP = f"[{TODAY.isoformat()} TMDB sync]"


# --------------------------------------------------------------------------- APIs

def http(method: str, url: str, token: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:  # rate limited: back off and retry
                time.sleep(2 ** attempt * 5)
                continue
            raise


def airtable_all(table: str, token: str) -> list[dict]:
    records, offset = [], None
    while True:
        params = {"pageSize": "100", **({"offset": offset} if offset else {})}
        page = http("GET", f"https://api.airtable.com/v0/{BASE_ID}/{urllib.parse.quote(table)}?"
                    + urllib.parse.urlencode(params), token)
        records += page["records"]
        offset = page.get("offset")
        if not offset:
            return records


def airtable_update(table: str, token: str, updates: dict[str, dict]) -> None:
    items = [{"id": rid, "fields": f} for rid, f in updates.items()]
    for i in range(0, len(items), 10):  # API limit: 10 records per request
        http("PATCH", f"https://api.airtable.com/v0/{BASE_ID}/{urllib.parse.quote(table)}",
             token, {"records": items[i:i + 10], "typecast": True})
        time.sleep(0.25)  # stay under 5 requests/second


def tmdb_movie(tmdb_id: int, token: str) -> dict | None:
    try:
        return http("GET", f"https://api.themoviedb.org/3/movie/{tmdb_id}"
                    "?append_to_response=release_dates", token)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def gb_cinema_date(movie: dict) -> dt.date | None:
    """Earliest GB theatrical (type 3) date, else limited (type 2)."""
    for country in movie.get("release_dates", {}).get("results", []):
        if country["iso_3166_1"] != "GB":
            continue
        for wanted in (3, 2):
            days = sorted(r["release_date"][:10] for r in country["release_dates"]
                          if r["type"] == wanted)
            if days:
                return dt.date.fromisoformat(days[0])
    return None


# --------------------------------------------------------------------------- helpers

def name_of(value) -> str:
    return value.get("name", "") if isinstance(value, dict) else (value or "")


def plain_title(title: str) -> str:
    return re.sub(r"\s*\(working title\)\s*", " ", title, flags=re.I).strip()


def norm(title: str) -> str:
    t = unicodedata.normalize("NFKD", plain_title(title)).encode("ascii", "ignore").decode()
    t = t.casefold().replace("&", "and")
    return re.sub(r"[^0-9a-z]+", "", t)


def add_note(existing: str | None, line: str) -> str:
    return (existing.rstrip() + "\n" if existing else "") + f"{STAMP} {line}"


def rename(text: str | None, old: str, new: str) -> str | None:
    if not text:
        return text
    # "Old (working title, Director)" or "Old (working title)" -> "New"
    text = re.sub(re.escape(old) + r"\s*\(working title[^)]*\)", new, text, flags=re.I)
    return text.replace(old, new)


def fmt(day: dt.date) -> str:
    return f"{day.day} {day:%b %Y}"


# --------------------------------------------------------------------------- sync

def plan(films: list[dict], screenings: list[dict], tmdb_token: str):
    film_up: dict[str, dict] = {}
    scr_up: dict[str, dict] = {}
    log: list[str] = []

    by_film: dict[str, list[dict]] = {}
    for s in screenings:
        for fid in s["fields"].get("Film", []):
            by_film.setdefault(fid, []).append(s)

    def scr_field(s: dict, key: str):  # latest planned value, else current
        return scr_up.get(s["id"], {}).get(key, s["fields"].get(key))

    for film in films:
        f = film["fields"]
        tmdb_id = f.get("TMDB ID")
        if not tmdb_id:
            continue
        title = f.get("Title", "")
        movie = tmdb_movie(int(tmdb_id), tmdb_token)
        time.sleep(0.05)
        if movie is None:
            log.append(f"⚠️ {title}: TMDB ID {tmdb_id} not found")
            continue
        EXPORT[str(tmdb_id)] = {
            "airtable_title": title, "tmdb_title": movie.get("title"),
            "release_dates": {c["iso_3166_1"]: [
                {"date": r["release_date"][:10], "type": {1: "premiere", 2: "limited", 3: "theatrical",
                 4: "digital", 5: "physical", 6: "tv"}.get(r["type"], r["type"]), "note": r.get("note", "")}
                for r in c["release_dates"]]
                for c in movie.get("release_dates", {}).get("results", []) if c["iso_3166_1"] in ("GB", "US")},
        }
        fu = film_up.setdefault(film["id"], {})
        fu["Last checked"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

        # ---- title
        new_title = movie.get("title") or ""
        # never replace a name with a placeholder like "Untitled Daniels Event Film"
        if new_title and not new_title.lower().startswith("untitled") and norm(new_title) != norm(title):
            old = plain_title(title)
            fu["Title"] = new_title
            fu["Claude notes"] = add_note(f.get("Claude notes"), f"Title changed on TMDB: '{title}' → '{new_title}'.")
            log.append(f"✏️ Title: {title} → {new_title}")
            for s in by_film.get(film["id"], []):
                su = scr_up.setdefault(s["id"], {})
                for key in ("Screening", "Event details"):
                    val = rename(scr_field(s, key), old, new_title)
                    if val != s["fields"].get(key):
                        su[key] = val
            title = new_title

        # ---- UK cinema date
        gb = gb_cinema_date(movie)
        if not gb:
            continue
        upcoming = [s for s in by_film.get(film["id"], [])
                    if name_of(s["fields"].get("Type")) == NATIONWIDE
                    and name_of(s["fields"].get("Status")) != "Cancelled"
                    and s["fields"].get("Date") and s["fields"]["Date"] >= TODAY.isoformat()]
        if len(upcoming) != 1:
            if not upcoming and gb >= TODAY:
                log.append(f"ℹ️ {title}: TMDB has UK date {fmt(gb)} but there is no upcoming nationwide screening – not added")
            elif len(upcoming) > 1:
                log.append(f"ℹ️ {title}: several upcoming nationwide screenings – skipped")
            continue
        s = upcoming[0]
        sf = s["fields"]
        current = dt.date.fromisoformat(sf["Date"])
        status = name_of(sf.get("Status"))
        source = sf.get("Source") or ""
        su = scr_up.setdefault(s["id"], {})

        if gb == current:
            if status != "Confirmed" and source and "TMDB" not in source:
                su["Status"] = "Confirmed"
                su["Source"] = source + " + TMDB GB"
                su["Notes"] = add_note(sf.get("Notes"), f"TMDB GB now agrees ({fmt(gb)}) – Confirmed.")
                fu["Status"] = "Date confirmed"
                log.append(f"✅ {title}: {fmt(gb)} now Confirmed (TMDB agrees with {source})")
        elif status == "Confirmed":
            if f"TMDB GB says {fmt(gb)}" not in (sf.get("Notes") or ""):
                su["Notes"] = add_note(sf.get("Notes"), f"CONFLICT: TMDB GB says {fmt(gb)}, calendar has {fmt(current)}. Date left unchanged – needs checking.")
                log.append(f"⚠️ {title}: CONFLICT – calendar {fmt(current)} (Confirmed), TMDB GB {fmt(gb)}; left unchanged")
        elif gb >= TODAY:
            su["Date"] = gb.isoformat()
            su["Date precision"] = EXACT_DAY
            su["Status"] = "Expected"
            su["Source"] = "TMDB GB"
            su["Notes"] = add_note(sf.get("Notes"), f"Date moved {fmt(current)} → {fmt(gb)} from TMDB GB (single source, so Expected).")
            name = scr_field(s, "Screening") or ""
            su["Screening"] = re.sub(r"\s*\(date TBC\)", "", name)
            details = scr_field(s, "Event details") or ""
            kept = [l for l in details.split("\n") if not l.startswith("PLACEHOLDER DATE")]
            su["Event details"] = "\n".join(kept).rstrip() + f"\nUK date {fmt(gb)} from TMDB – expected (one source)."
            log.append(f"📅 {title}: {fmt(current)} → {fmt(gb)} (Expected, TMDB only)")

    scr_up = {k: v for k, v in scr_up.items() if v}
    return film_up, scr_up, log


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--films", help="Master Films snapshot JSON (implies --dry-run)")
    ap.add_argument("--screenings", help="Screenings snapshot JSON (implies --dry-run)")
    ap.add_argument("--export", help="also write each film's GB/US TMDB release dates to this JSON file")
    args = ap.parse_args()

    tmdb_token = os.environ.get("TMDB_TOKEN") or sys.exit("Set TMDB_TOKEN")
    if args.films and args.screenings:
        films = json.loads(Path(args.films).read_text())["records"]
        screenings = json.loads(Path(args.screenings).read_text())["records"]
        args.dry_run, at_token = True, None
    else:
        at_token = os.environ.get("AIRTABLE_WRITE_TOKEN") or sys.exit("Set AIRTABLE_WRITE_TOKEN")
        films = airtable_all(FILMS_TABLE, at_token)
        screenings = airtable_all(SCREENINGS_TABLE, at_token)

    film_up, scr_up, log = plan(films, screenings, tmdb_token)
    if args.export:
        Path(args.export).parent.mkdir(parents=True, exist_ok=True)
        Path(args.export).write_text(json.dumps(
            {"checked": TODAY.isoformat(), "films": dict(sorted(EXPORT.items()))},
            ensure_ascii=False, indent=1) + "\n")
    print(f"Checked {len(film_up)} films on TMDB; {len(scr_up)} screenings to update.")
    print("\n".join(log) if log else "No title or date changes.")
    if args.dry_run:
        print(json.dumps({"films": film_up, "screenings": scr_up}, ensure_ascii=False, indent=1))
        return
    airtable_update(FILMS_TABLE, at_token, film_up)
    if scr_up:
        airtable_update(SCREENINGS_TABLE, at_token, scr_up)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write("## TMDB sync\n\n" + ("\n".join(f"- {l}" for l in log) or "No changes.") + "\n")


if __name__ == "__main__":
    main()
