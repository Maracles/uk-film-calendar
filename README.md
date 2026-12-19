# UK film release calendar

Calendar feeds built every hour from an Airtable base of upcoming UK film
releases, festival showings, streaming premieres, special screenings and
ticket on-sale alerts.

| Feed | File |
|---|---|
| 🎬 Nationwide releases | `docs/nationwide.ics` |
| 🎟️ Special screenings | `docs/special.ics` |
| 🏆 Festivals | `docs/festivals.ics` |
| 📺 Streaming premieres | `docs/streaming.ics` |
| ⏰ Ticket alerts (24 h before tickets go on sale) | `docs/ticket-alerts.ics` |

Subscribe using the GitHub Pages address of each file, e.g.
`https://<user>.github.io/<repo>/nationwide.ics`.

## How it works

- `generate_ics.py` reads the Airtable *Screenings* table (standard library
  only) and writes the five feeds into `docs/`.
- `.github/workflows/build-calendars.yml` runs it hourly and commits only
  when a feed actually changed. Run it by hand from the Actions tab.
- Needs one repository secret: `AIRTABLE_TOKEN`, a read-only Airtable
  personal access token for the base.

Local test without Airtable: `python3 generate_ics.py --snapshot test/snapshot.json`

## Daily TMDB check

`sync_tmdb.py` runs every morning (`.github/workflows/tmdb-sync.yml`). It looks
up every film in **Master Films** by its TMDB ID and:

- **renames** the film and its screenings when TMDB's title changes (e.g. a
  working title replaced by the real one)
- **moves a placeholder or Expected date** to TMDB's UK cinema date (still
  Expected: one source)
- **promotes** an FDA-only date to **Confirmed** when TMDB's UK date agrees
- **flags a CONFLICT** in Notes, without changing anything, when a Confirmed
  date disagrees with TMDB

It never deletes or adds films, ignores past releases, and logs every change in
the record's notes. It then rebuilds the feeds.

Secrets: `TMDB_TOKEN` (TMDB read access token) and `AIRTABLE_WRITE_TOKEN`
(Airtable token, `data.records:read` + `data.records:write`, this base only).
Run it by hand from **Actions → Daily TMDB check → Run workflow**; tick
*dry run* to see the changes without writing them.
