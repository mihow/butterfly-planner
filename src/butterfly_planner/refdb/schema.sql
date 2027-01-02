-- Reference database schema. Built by refdb/build.py; see docs/reference-database.md.
-- Every fact table has a source_id, so any row can be traced to where it came from.

CREATE TABLE sources (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    kind          TEXT NOT NULL,
    publisher     TEXT NOT NULL,
    url           TEXT NOT NULL,
    summary       TEXT NOT NULL,
    topics        TEXT NOT NULL,   -- JSON array
    regions       TEXT NOT NULL,   -- JSON array
    status        TEXT NOT NULL,
    script_access TEXT NOT NULL,
    license       TEXT,            -- NULL = not stated or not checked
    citation      TEXT,
    used_in       TEXT,
    checked_on    TEXT,            -- ISO date the URL was last opened
    notes         TEXT
);

CREATE TABLE places (
    id        TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    state     TEXT NOT NULL,
    lat       REAL,
    lon       REAL,
    access    TEXT,
    notes     TEXT,
    source_id TEXT NOT NULL REFERENCES sources(id)
);

CREATE TABLE events (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    kind       TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date   TEXT,
    status     TEXT NOT NULL,
    place_id   TEXT REFERENCES places(id),
    url        TEXT NOT NULL,
    notes      TEXT,
    source_id  TEXT NOT NULL REFERENCES sources(id)
);

CREATE TABLE butterfly_counts (
    place_id    TEXT NOT NULL REFERENCES places(id),
    count_date  TEXT NOT NULL,
    species     INTEGER NOT NULL,
    individuals INTEGER NOT NULL,
    observers   INTEGER,
    url         TEXT NOT NULL,
    notes       TEXT,
    source_id   TEXT NOT NULL REFERENCES sources(id),
    PRIMARY KEY (place_id, count_date)
);

-- Empty until `refdb build --with-specimens` downloads the OSAC dataset.
CREATE TABLE specimens (
    catalog_number  TEXT PRIMARY KEY,
    family          TEXT NOT NULL,
    species         TEXT NOT NULL,   -- genus + species epithet
    scientific_name TEXT NOT NULL,   -- with subspecies where given
    state           TEXT NOT NULL,
    county          TEXT,
    locality        TEXT,
    lat             REAL,
    lon             REAL,
    elevation_m     REAL,
    year            INTEGER,
    month           INTEGER,
    day             INTEGER,
    source_id       TEXT NOT NULL REFERENCES sources(id)
);
CREATE INDEX specimens_species_month ON specimens (species, month);
CREATE INDEX specimens_locality ON specimens (locality);

CREATE VIEW specimen_months AS
SELECT species, state, month, COUNT(*) AS specimens
FROM specimens
WHERE month IS NOT NULL
GROUP BY species, state, month;
