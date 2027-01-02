# Butterfly and moth emergence map

An animated, interactive map of when adult butterflies and moths fly in Oregon,
Washington and northern California (south to about Redding). Built from
[spatial-project-template](https://github.com/mihow/spatial-project-template): an
offline pipeline writes small files to `data/processed/site/`, and a standard-library
build turns them and `site_src/` into a static site with no external requests.

## What it shows

- **Sightings:** every adult record as a dot that appears on its date and fades over 14 days.
- **On the wing:** 25 km hexagons, each compared with its own busiest time of year.
- **First flight:** the date by which 10 % of a hexagon's yearly records had occurred.
- Butterflies, moths, both, or any one species; click a place for what flies there.
- Activity by elevation band, and how much later each species starts on high ground.

## Run it

```bash
make install-dev         # needs uv
make build-site serve    # from the committed data, http://127.0.0.1:8000/
make ci                  # lint, format check, types, tests
make e2e                 # browser tests (make install-browsers once)
make etl                 # rebuild the data; about 35 minutes the first time
```

`make etl` keeps its downloads in `data/raw/` (not in git). To refresh the records,
delete `data/raw/inaturalist/` first. The iNaturalist fetch makes about 1,400 requests
at one every 1.5 seconds, under their limit of one a second, and resumes if interrupted.

## Limits

- Records follow observers: cities and popular trails are over-represented.
- All years are laid over one calendar, so an early or late spring is averaged out.
- Species that overwinter as adults show waking dates, not emergence.
- Research-grade records only, so moths that are hard to identify from a photo are missing.
- Records with hidden coordinates (mostly rare species) are left out.

The area, filters and grid are in `project.toml`; sources, licences and methods are in
`sources.toml` and on the site's Sources page. Code is GPL-3.0, as in the template.
