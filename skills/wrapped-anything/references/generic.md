# A recap from any CSV or JSON

`--app generic` treats each row as one entry with a date. It runs automatically when no known app is found.

## Accepted files

- CSV or TSV (comma, semicolon or tab; header row required; UTF-8, UTF-16 or Windows-1252).
- JSON that is a list of objects, or an object holding such a list (the longest list is used). Nested values are ignored.

## How columns are guessed

1. **Date**: a column where 60%+ of the first 200 values parse as a date or Unix time (seconds or milliseconds); names like date, time, timestamp, created, played, watched win ties.
2. **Name** (title): the most varied text column, preferring names like title, name, track, item, book, product.
3. **Group**: a repeated text column named like artist, author, channel, category, type, genre, brand, store, place.
4. **Duration**: a mostly numeric or `h:mm:ss` column named like duration, length, minutes, seconds, ms_played. Names with "ms" or "milli" are milliseconds; names with "minute" are minutes; else seconds.
5. **Amount**: a mostly numeric column named like amount, total, price, distance, pages, steps, calories, quantity.

The script prints which column it used for what. Override with `--date-col`, `--title-col`, `--group-col`, `--duration-col`, `--amount-col` (names match case-insensitively), and name the recap with `--title "Coffee"`.

Dates like 03/04/24 are read as month/day unless some value in the file has a day over 12 in first place; force with `--date-order dmy`. Dates without a time get no time-of-day card.

## What you get

Total entries (or total time when there is a duration column), the amount total, top names and top groups, when you log things, by month, longest streak, biggest day, and the time-based personality lines.

## Examples

```bash
python3 scripts/wrapped.py coffee-log.csv --app generic --title "Coffee"
python3 scripts/wrapped.py orders.csv --app generic --date-col "Order Date" --title-col "Product Name" --amount-col "Total" --title "Orders"
python3 scripts/wrapped.py my-runs.json --app generic --group-col type --duration-col seconds --all-time
```
