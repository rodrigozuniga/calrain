# calrain

California rain, reservoirs and snowpack, compared with normal.

**Website:** https://rodrigozuniga.github.io/calrain/

- `index.html` is the whole page. It draws everything from the files in `data/`.
- `scripts/` gets the latest numbers:
  - `rain_update.py`: rain (Golden Gate Weather Services, NOAA ACIS) and the daily reservoir report (CDEC)
  - `snow_update.py`: snowpack (USDA NRCS)
  - `res_update.py`: reservoir charts (CDEC)
- `.github/workflows/refresh.yml` runs those scripts every day at 5:17 am, 7:37 pm and 8:08 pm Pacific, saves the new data here and updates the website.

To refresh right now: **Actions > Refresh calrain > Run workflow**.

Photos are from Wikimedia Commons. Each one's author and license show on the page and in `data/*_photos.json`.
