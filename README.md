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
