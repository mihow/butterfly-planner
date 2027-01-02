# Reference database

A small SQLite database of the facts this project collects from publications,
clubs and museum collections, with the source of every row.

The rows are kept as text in `src/butterfly_planner/refdb/tables/`, so changes are
reviewed like code. The SQLite file is built from them and is not committed.

```bash
butterfly-planner refdb build                    # data/derived/reference.sqlite
butterfly-planner refdb build --with-specimens   # also download the OSU specimen records
butterfly-planner refdb docs                     # regenerate docs/sources.md
```

## Tables

| Table | One row is | Kept in |
|---|---|---|
| `sources` | A publication, dataset, API, website or group | `tables/sources.toml` |
| `places` | A place named by a source | `tables/places.toml` |
| `events` | A dated walk, count, talk or festival | `tables/events.toml` |
| `butterfly_counts` | The totals from one organised count day | `tables/counts.toml` |
| `specimens` | A museum specimen from Oregon or Washington | Downloaded on request |

`specimen_months` is a view that counts specimens by species, state and month.
Columns are described in `schema.sql`, and allowed values in `models.py`.

## Rules for adding rows

- Every row names its `source_id`. Add the source first.
- Give coordinates only when the source publishes them.
- Add an event only once its date is published. Do not infer next year's date.
- Record facts and cite them. Do not copy text from copyrighted works.
- Check a site's `robots.txt` and license before reading it with a script, and
  record the answer in `script_access` and `license`.

## Specimen records

The Oregon State Arthropod Collection data covers skippers, whites and swallowtails
only. The article page gives its license as CC BY 4.0, but the data file says
CC BY-NC-SA 3.0. The stricter one is treated as binding, so the records stay in the
local `data/` directory.

Collectors did not sample evenly. The counts show when a species was collected, not
how common it was.

```sql
-- When were Clodius Parnassians collected in Oregon?
SELECT month, specimens FROM specimen_months
WHERE species = 'Parnassius clodius' AND state = 'OR' ORDER BY month;

-- What was collected around Camp Sherman?
SELECT species, COUNT(*) AS n, MIN(month), MAX(month) FROM specimens
WHERE locality LIKE '%Camp Sherman%' GROUP BY species ORDER BY n DESC;
```

## A caution about emergence thresholds

`.claude/docs/adding-data-sources.md` gives example emergence thresholds (Monarch 600,
Swallowtail 400, Painted Lady 350 degree days). They have no source. Do not load them
into this database.
