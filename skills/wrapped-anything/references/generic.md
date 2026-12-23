# A recap for any app (no adapter needed)

`--app generic` makes a Wrapped from any export that has a date on each record. It runs automatically when no known app is found. **Run `detect.py` first**: for an unknown export it prints a "Proposed mapping" so the user can confirm what will be counted.

## Files it reads

- CSV or TSV (comma, semicolon or tab; header row; UTF-8, UTF-16 or Windows-1252).
- JSON: the biggest list of records anywhere inside, even a few levels down (`[{"summarizedActivitiesExport": [...]}]`). Nested fields become `parent.child` columns (`user_profile.real_name`). A file holding one object is one record, so a folder of one-workout-per-file JSON works.
- JSON Lines (`.jsonl`, `.ndjson`) and JavaScript-wrapped JSON (`window.YTD.x = [...]`).

Files with the same columns are joined into one table (a folder of daily chat files). The table with the most dated rows is used; the notes name other tables, and `--file NAME` picks one (part of the path or a regex).

## How columns are guessed

1. **Date**: 60%+ of values parse as a date, ISO time or Unix time (seconds, milliseconds, or `1700000000.000200`). Names like date, time, start, created win; names like end lose.
2. **End**: a second date column named like end/stop/finish gives the time spent when there is no duration column.
3. **Duration**: numeric, `h:mm:ss` or `1234.5s`, named like duration, length, minutes, milliseconds. "ms"/"milli" means milliseconds, "minute" means minutes, and a median above about 14 hours per row is read as milliseconds (the note says so).
4. **Person**: a repeated column named like sender, from, user, real_name, display_name, participants, match. Shown as "Top people" and hidden by `--hide-names`.
5. **Name** (title): the most varied text column named like title, name, item, product, game, lesson. Never a message, text, body, comment or search column, an id, a link, or a date.
6. **Group**: a repeated text column named like type, category, activity, device, artist, genre, store, with at least two values.
7. **Amount**: numeric, named like amount, total, price, distance, pages, steps, calories, count, score.

Private columns (addresses, cards, emails, phone numbers, IPs, coordinates, tokens, device ids) are never used.

Override any guess with `--date-col`, `--title-col`, `--group-col`, `--duration-col`, `--amount-col` (case-insensitive). Make the cards read naturally with `--title "Kindle"` and `--unit "reading session"` ("331 reading sessions" instead of "331 entries"). Fix raw units with `--amount-divide 100000 --amount-label km` (Garmin distances are centimeters). Dates like 03/04/24 are month/day unless a day over 12 shows up first; force with `--date-order dmy`.

## Tested layouts

| App | Download | What the mapping finds |
|---|---|---|
| Kindle | Amazon "Request my data" > Kindle | `Kindle.Devices.ReadingSession.csv`: start_timestamp, total_reading_milliseconds, device_family, page flips |
| Garmin | Garmin account > Export your data | `DI-Connect-Fitness/*_summarizedActivities.json`: startTimeGmt, duration (ms), activityType, name, distance (cm) |
| Google Fit | Google Takeout > Fit | `Fit/All Sessions/*.json`, one session per file: startTime, duration ("1234.5s"), fitnessActivity |
| Slack | Workspace export (admins) | one folder per channel of daily JSON: ts, user_profile.real_name as people; message text ignored |

## Examples

```bash
python3 scripts/detect.py ~/Downloads/kindle.zip
python3 scripts/wrapped.py ~/Downloads/kindle.zip --app generic --title "Kindle" --unit "reading session"
python3 scripts/wrapped.py garmin.zip --app generic --title "Garmin" --unit workout --amount-divide 100000 --amount-label km
python3 scripts/wrapped.py slack-export.zip --app generic --title "Slack" --unit message --hide-names
python3 scripts/wrapped.py coffee-log.csv --app generic --title "Coffee"
```

## Ski

A ski or snowboard season from a Garmin watch, with cards for days, vertical, top speed, mountains, biggest day and longest run. Ask for it with `--app ski`: the same export holds every other sport, so it is never picked by itself.

### From Garmin's export

```bash
python3 scripts/wrapped.py garmin-export.zip --app ski --units mi --tz America/Denver
```

Give it the whole zip, or any of these files from it, together:

- `DI_CONNECT/DI-Connect-Fitness/*_summarizedActivities.json`: every ski day with vertical, top speed and resort. Small. Enough for a recap without run counts.
- `DI_CONNECT/DI-Connect-Uploaded-Files/UploadedFiles_*.zip`: the original recordings, which add the runs. Large.

**Too big to attach?** Claude's chat takes files up to 30 MB. On an iPhone: open the zip in the Files app (a tap unzips it), then attach the `summarizedActivities.json` file, plus any `UploadedFiles` zip that is under the limit.

Backcountry days show as "Backcountry", not the exact spot. Cross-country, indoor and water skiing are left out. Distance is left out on purpose, because watches add the lift rides to it.

### From a connector

Watches record one lap per run, so write **one row per lap** to `ski-runs.csv`:

```csv
start,place,descent_m,top_speed_mps
2026-01-10T17:09:09Z,Pine Peak,600,15.0
```

- `start`: the lap's start time. Best with the mountain's own UTC offset (`2026-02-11T09:04:16+01:00`), so a trip abroad shows the right hours. Keep the `Z` if you only have UTC; `--tz` then applies to every row.
- `place`: the resort from the activity name, without the word "Ski". For backcountry days write `Backcountry`, not the exact spot.
- `descent_m` and `top_speed_mps`: meters and meters per second, copied from the lap.
- `lift_s` (optional column): seconds on the lift in that lap, from the watch's `ski_lift_split` splits. Leave it empty when unknown, and always for backcountry days.
- Copy every lap: the first one, even a climb, is when you set out. Lift-only laps and climbs (under 50 m of descent) are left out by the script.

In the freddy connector, find ski days with `activity_activityType` (RESORT_SKIING, BACKCOUNTRY_SKIING, SNOWBOARDING and similar), then query `activityFile_messages` with `include_raw`, one call per ski day, and use `startTime`, `totalDescent` and `enhancedMaxSpeed` of each entry in `laps`. Other connectors name these differently.

### Which dates

The default is the latest calendar year. For one winter use `--from 2025-11-01 --to 2026-05-31`; for everything, `--all-time`.
