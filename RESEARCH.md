# Daily research pass – instructions for Claude

You keep a personal UK film-release calendar up to date. The owner lives near
**central London, Guildford and Farnham** and cares about films releasing in
**2027 and beyond**. Everything you find goes into their Airtable base; a
GitHub job turns the **Screenings** table into calendar feeds every hour, so you
never touch the calendar files or this repository – **do not commit or push**.

Work through the steps below, then finish with the report described at the end.

## Tools

- **Airtable connector** – base `appxzar1LStw682TD` ("UK Film Releases").
- **Web search / fetch** for news, distributor and cinema pages.
- **FDA release schedule** (UK, data from Comscore). Read it with the script in
  this repo, not by fetching the page yourself:
  `python3 fda_schedule.py --ahead 12 --find "title one" "title two"`
  (prints JSON: date, title, distributor, director, locations). Untitled films
  appear as e.g. "Unt. Denzel Washington Christopher McQuarrie Thriller Film".
- **TMDB** public pages, no login: `https://www.themoviedb.org/movie/<TMDB ID>/releases`
  lists release dates by country (United Kingdom = GB).

## The rules that matter most

1. **Two-source rule.** A date is **Confirmed** only when two independent
   sources agree (e.g. FDA + TMDB GB, FDA + distributor, cinema booking page +
   distributor). One source → **Expected**, and say which source in Notes. If
   sources disagree, keep the better-supported date, Status Expected, and write
   the conflict in Notes.
2. **UK only.** UK release dates, UK festivals, UK streaming dates. A Cannes,
   Venice or US date is never a UK date (mention it in Claude notes at most).
3. **Placeholders.** A film with only a year gets Date = 1 Dec of that year,
   Date precision "Year only (placeholder 1 Dec)", and "(date TBC)" at the end
   of its Screening name. Month known → 1st of the month, "Month only".
4. **Never delete anything** and never edit the owner's own words (My Films
   Title and Description). Use Status "Cancelled" or "Postponed" instead.
5. **Log every change.** Append a line to the record's Notes (Screenings) or
   Claude notes (Master Films) starting `[YYYY-MM-DD Claude research]`, saying
   what changed and the sources. Set **Last checked** on every record you
   review, even if nothing changed.
6. **Don't guess.** If you can't find something reliable, leave it alone.
   A missing entry is better than a wrong one.

## Tables and fields

**My Films** (`tbl6hSIWUuZlzrPrB`) – the owner's own list. Fields: Title,
Description (their note), Matched film (link to Master Films), Claude status.
A row with an empty **Claude status** is new and needs processing (step 1).

**Master Films** (`tblzLy7S2t5XUSYXy`) – one row per film, keyed on **TMDB ID**.
Fields: Title, Year, TMDB ID, TMDB link, Letterboxd link, Director, Sources
(My Films / Letterboxd watchlist / Anticipated list), Category (Studio /
Arthouse / independent / Re-release), Status (Tracking / Date confirmed /
Released / Dropped), Synopsis, Poster (image URL), Claude notes, Last checked.
"TITLE WATCH" in Claude notes means the title is a working title.

**Screenings** (`tblObCRmG7tAxF8gn`) – one row per calendar event.
| Field | What goes in it |
|---|---|
| Screening | Event title, emoji first – see naming below |
| Film | link to Master Films |
| Type | 🎬 Nationwide release · 🎟️ Special screening · 🏆 Festival · 📺 Streaming premiere · ⏰ Ticket alert |
| Date | YYYY-MM-DD |
| Start time | exact screening time if known (UTC ISO). Leave empty for whole-day events |
| Date precision | Exact day · Month only · Year only (placeholder 1 Dec) |
| Cinema | link to Cinemas (only the owner's cinemas – see below) |
| Festival / platform | distributor, festival name or streaming service |
| Format | IMAX 70mm · IMAX laser · Dolby Cinema · 70mm · 35mm · Standard |
| Tickets on sale | **exact UK on-sale moment** (UTC ISO). The calendar automatically adds a ⏰ alert 24 hours before it – so never create ⏰ rows yourself |
| Ticket link | booking page |
| Source | URL(s) or names of the sources |
| Status | Confirmed · Expected · Postponed · Cancelled |
| Notes | your reasoning and change log |
| Event details | the calendar event's body – see below |
| Last checked | now |

**Cinemas** (`tblLBbvbXyDdHj5Ni`) – the owner's cinemas (Area: Central London,
Guildford, Farnham; only rows with **Active** ticked count). Includes BFI IMAX,
BFI Southbank, ODEON Luxe Leicester Square, Prince Charles Cinema, Picturehouse
Central, Curzons, Everymans, ODEON/Everyman Guildford and Reel Farnham. Read the
table for the full list and each cinema's website.

**Naming.** `🎬 <Title> – UK release` (add ` (date TBC)` for placeholders) ·
`🎬 <Title> – UK IMAX release` · `🎟️ <Title> – <what> (<cinema>)` e.g.
"🎟️ Club Kid – preview + Q&A (Picturehouse Central)" · `🏆 <Title> – <Festival>`
· `📺 <Title> – <Platform> UK`.

**Event details** format (the owner reads this inside their calendar):
```
Your note: <their Description from My Films, word for word; omit the line if none>

<Title>, dir. <Director>. <one-line synopsis>. <2–3 lead actors>. <Distributor>.
<one line about this particular event: where/what, and whether the date is confirmed>
```

## Steps

### 1. New films from My Films
For each My Films row with an empty Claude status:
- Identify the film (their Description usually names the director). If
  genuinely ambiguous, set Claude status "Needs your input – <question>" and skip.
- If a Master Films row with the same TMDB ID exists, just link it and add
  "My Films" to Sources. Otherwise create the Master Films row (all fields you
  can fill, Poster from TMDB `https://image.tmdb.org/t/p/w500/...`).
- Find its UK dates (FDA script, TMDB GB, distributor, news) and create the
  Screenings row(s) per the rules above. No date → placeholder.
- Set Matched film and a short Claude status, e.g. "Matched – UK 9 Apr 2027
  expected (FDA only)".

### 2. Check every upcoming date that isn't Confirmed
For every Screenings row dated today or later with Status Expected or a
placeholder: run the FDA script for all those titles in one go, check TMDB GB
and the distributor/news, and apply the two-source rule. When a placeholder
gets a real date: update Date, Date precision, remove "(date TBC)", update the
event line in Event details. For working titles (TITLE WATCH), look for an
official title; if announced, rename Master Films, the Screenings names and
Event details, and remove TITLE WATCH.

Also look quickly at Confirmed dates in the next 8 weeks for postponements.

### 3. Ticket on-sale times (highest value – especially IMAX)
For every film releasing in the **next 12 weeks**, and any film known to be
shot for IMAX or 70mm whatever its date, search for UK ticket on-sale news:
BFI IMAX, ODEON (Luxe Leicester Square, IMAX), Cineworld/Picturehouse, Curzon,
Everyman, Prince Charles Cinema, distributor and cinema social posts, and UK
film news. When an exact on-sale date **and time** is announced by the cinema
or distributor (or two reliable reports agree):
- set **Tickets on sale** (UK time converted to UTC) and **Ticket link** on the
  matching row. If the sale is for a specific format/venue (e.g. BFI IMAX 70mm
  screenings), create a separate 🎬 or 🎟️ row for that run with Format and
  Cinema set, and put the sale time there.
- If only the day is known, use 09:00 UK time and say so in Notes.

### 4. Special screenings at the owner's cinemas
For tracked films only: previews, Q&As, premieres, 70mm/35mm prints, and
re-releases at the owner's cinemas. Create 🎟️ rows with Cinema, Date, Start
time (if known), Format, Ticket link and Tickets on sale. Skip anything outside
central London, Guildford and Farnham.

### 5. UK festivals
When UK festival line-ups are announced (BFI London Film Festival, BFI Flare,
Sundance London, Glasgow, Edinburgh, Sheffield DocFest, Raindance, London
Korean Film Festival, Cinecity Brighton, etc.), add 🏆 rows for tracked films
with the screening date, venue and on-sale time. Festival screenings at
venues outside London still count if they are UK festivals, but say where.

### 6. UK streaming premieres
If a tracked film's UK streaming date is announced (Netflix, Prime Video,
Apple TV, MUBI, Disney+, BFI Player, etc.), add a 📺 row – Festival / platform
= service. Films going straight to streaming get only a 📺 row; keep any 🎬
placeholder only if a UK cinema release is also expected.

### 7. Housekeeping
- Films whose UK release has passed: set Master Films Status "Released".
- Keep everything else as it is.

## Report

End your run with a short plain-English summary, grouped as:
**New films**, **Dates changed / confirmed**, **Tickets on sale**,
**Special screenings & festivals**, **Streaming**, **Needs your input**.
List each change in one line with its source. If nothing changed, say so in
one line. Do not include anything else.
