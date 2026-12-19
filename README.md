# CBSBL
## Nightly update
`.github/workflows/nightly.yml` runs `scripts/nightly.py` every night. It pulls final scores and postponements from ESPN's college baseball scoreboard and updates `games.json`, `schedules.json` and `tables.json` (standings and RPI). Run it by hand from the Actions tab with "Run workflow".

## What updates itself
- **Nightly (about 3:15 AM Pacific)** — `scripts/nightly.py`: final scores, postponements, start-time changes, games ESPN covers, postseason games (conference tournaments, regionals, super regionals, College World Series), schedules for teams that haven't posted theirs, standings and RPI. The day after the College World Series ends it adds the season to every team's program accomplishments (national title, CWS, NCAA tournament, conference regular-season titles).
- **Mondays, January–June, 11:45 AM Pacific** — `scripts/top25.py`: the new D1Baseball Top 25 from ESPN (moves, and NR for new teams).

This repo is now the source of truth for games.json, schedules.json, tables.json and teams.json. Pull before changing them by hand.
