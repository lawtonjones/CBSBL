# CBSBL
## Nightly update
`.github/workflows/nightly.yml` runs `scripts/nightly.py` every night. It pulls final scores and postponements from ESPN's college baseball scoreboard and updates `games.json`, `schedules.json` and `tables.json` (standings and RPI). Run it by hand from the Actions tab with "Run workflow".
