-- Subset of the OMOP Common Data Model v5.4.
-- Column names and order follow the official v5.4 DDL; columns this project does not fill are left out.

DROP TABLE IF EXISTS measurement;
DROP TABLE IF EXISTS condition_occurrence;
DROP TABLE IF EXISTS visit_occurrence;
DROP TABLE IF EXISTS observation_period;
DROP TABLE IF EXISTS person;
DROP TABLE IF EXISTS source_to_concept_map;
DROP TABLE IF EXISTS etl_reject;
DROP TABLE IF EXISTS dq_result;

CREATE TABLE person (
    person_id                   INTEGER PRIMARY KEY,
    gender_concept_id           INTEGER NOT NULL,
    year_of_birth               INTEGER NOT NULL,
    month_of_birth              INTEGER,
    day_of_birth                INTEGER,
    birth_datetime              TEXT,
    race_concept_id             INTEGER NOT NULL,
    ethnicity_concept_id        INTEGER NOT NULL,
    person_source_value         TEXT,
    gender_source_value         TEXT,
    gender_source_concept_id    INTEGER
);

CREATE TABLE observation_period (
    observation_period_id           INTEGER PRIMARY KEY,
    person_id                       INTEGER NOT NULL REFERENCES person (person_id),
    observation_period_start_date   TEXT NOT NULL,
    observation_period_end_date     TEXT NOT NULL,
    period_type_concept_id          INTEGER NOT NULL
);

CREATE TABLE visit_occurrence (
    visit_occurrence_id     INTEGER PRIMARY KEY,
    person_id               INTEGER NOT NULL REFERENCES person (person_id),
    visit_concept_id        INTEGER NOT NULL,
    visit_start_date        TEXT NOT NULL,
    visit_start_datetime    TEXT,
    visit_end_date          TEXT NOT NULL,
    visit_end_datetime      TEXT,
    visit_type_concept_id   INTEGER NOT NULL,
    visit_source_value      TEXT,
    visit_source_concept_id INTEGER
);

CREATE TABLE condition_occurrence (
    condition_occurrence_id       INTEGER PRIMARY KEY,
    person_id                     INTEGER NOT NULL REFERENCES person (person_id),
    condition_concept_id          INTEGER NOT NULL,
    condition_start_date          TEXT NOT NULL,
    condition_start_datetime      TEXT,
    condition_type_concept_id     INTEGER NOT NULL,
    condition_status_concept_id   INTEGER,
    visit_occurrence_id           INTEGER REFERENCES visit_occurrence (visit_occurrence_id),
    condition_source_value        TEXT,
    condition_source_concept_id   INTEGER,
    condition_status_source_value TEXT
);

CREATE TABLE measurement (
    measurement_id                INTEGER PRIMARY KEY,
    person_id                     INTEGER NOT NULL REFERENCES person (person_id),
    measurement_concept_id        INTEGER NOT NULL,
    measurement_date              TEXT NOT NULL,
    measurement_datetime          TEXT,
    measurement_type_concept_id   INTEGER NOT NULL,
    value_as_number               REAL,
    unit_concept_id               INTEGER,
    visit_occurrence_id           INTEGER REFERENCES visit_occurrence (visit_occurrence_id),
    measurement_source_value      TEXT,
    measurement_source_concept_id INTEGER,
    unit_source_value             TEXT,
    value_source_value            TEXT
);

CREATE TABLE source_to_concept_map (
    source_vocabulary_id    TEXT NOT NULL,
    source_code             TEXT NOT NULL,
    source_code_description TEXT,
    target_concept_id       INTEGER NOT NULL,
    target_concept_name     TEXT,
    target_domain_id        TEXT,
    target_vocabulary_id    TEXT,
    PRIMARY KEY (source_vocabulary_id, source_code)
);

-- Not part of OMOP: rows the ETL could not load, with the reason.
CREATE TABLE etl_reject (
    source_table  TEXT NOT NULL,
    source_id     TEXT NOT NULL,
    reason        TEXT NOT NULL
);

-- Not part of OMOP: results of the data quality checks.
CREATE TABLE dq_result (
    check_name      TEXT NOT NULL,
    category        TEXT NOT NULL,
    num_violated    INTEGER NOT NULL,
    num_denominator INTEGER NOT NULL,
    pct_violated    REAL NOT NULL,
    threshold_pct   REAL NOT NULL,
    passed          INTEGER NOT NULL
);
