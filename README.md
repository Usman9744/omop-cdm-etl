# Legacy Hospital Exports → OMOP CDM v5.4 ETL with Data Quality Checks

Many hospitals and research networks convert their data into the **OMOP Common Data Model**, so the same analysis can run anywhere. The hard part is the ETL: source exports use local codes, local date formats and contain errors.

This project takes messy CSV exports from a pretend German hospital information system, maps them into **OMOP CDM v5.4**, runs **data quality checks** modelled on the OHDSI Data Quality Dashboard, and builds a clinical **cohort** with SQL.

All data is synthetic. No real patient information is used.

## What it shows

| Area | Implementation |
|------|----------------|
| Standard data model | OMOP CDM v5.4 tables `person`, `observation_period`, `visit_occurrence`, `condition_occurrence`, `measurement` and `source_to_concept_map` (v5.4 column names) |
| Terminology mapping | ICD-10 → SNOMED standard concepts; local lab codes → LOINC; local visit types → OMOP visit concepts; units → UCUM. Unmapped codes are kept with `concept_id = 0`, as OMOP recommends, and listed for follow-up |
| Messy source data | German dates (`DD.MM.YYYY`) and comma decimals (`7,2`); ICD-10 written as `E119`, `e11.9` or with spaces; duplicate rows; missing birth dates; visits that end before they start |
| Traceability | Every row that cannot be loaded goes to `etl_reject` with a reason; nothing is dropped silently |
| Data quality | 10 checks in 3 categories (completeness, conformance, plausibility), each with a threshold and PASS/FAIL |
| Cohort SQL | Type 2 diabetes patients grouped by their latest plausible HbA1c, using CTEs and `ROW_NUMBER()` |
| Quality | pytest suite (11 tests) and GitHub Actions CI |

## Pipeline

```
omop_etl/generate.py          omop_etl/etl.py                          omop_etl/dq.py + sql/
┌─────────────────────┐      ┌────────────────────────────────────┐   ┌─────────────────────────┐
│ patients.csv         │      │ parse German dates/numbers          │   │ data quality checks     │
│ visits.csv           │  →   │ normalize ICD-10, map local codes   │ → │ cohort + prevalence     │
│ diagnoses.csv        │      │ via source_to_concept_map           │   │ mapping coverage        │
│ labs.csv  (local)    │      │ → OMOP CDM v5.4 (SQLite)            │   │ unmapped code worklist  │
└─────────────────────┘      │ → etl_reject (with reasons)         │   └─────────────────────────┘
                             └────────────────────────────────────┘
```

## Quick start

Needs Python 3.10+.

```sh
pip install -r requirements.txt
python -m omop_etl.generate --patients 800   # writes data/source/*.csv
python -m omop_etl.etl                       # builds data/omop.db
python -m omop_etl.report                    # data quality, rejects and all queries
pytest
```

## Sample output (800 patients, seed 11)

**Data quality.** The HbA1c plausibility check fails on purpose: the source data contains values where the decimal point slipped (for example `72,0` instead of `7,2`). This is the kind of problem the checks exist to catch.

```
check_name                              category      num_violated  num_denominator  pct_violated  status
condition_unmapped_concept              completeness  576           3583             16.08         PASS
measurement_value_missing               completeness  30            2651             1.13          PASS
visit_end_before_start                  conformance   0             2701             0.0           PASS
hba1c_outside_3_to_20_pct               plausibility  6             512              1.17          FAIL
...
```

**Cohort: type 2 diabetes by latest HbA1c**

```
control_group              persons  avg_latest_hba1c
Above target (7-9 %)       78       7.95
At target (<= 7 %)         65       6.05
No HbA1c on record         2
Poorly controlled (> 9 %)  37       10.06
```

**ETL rejects**: 19 patients without a birth date, 20 duplicate visit rows and 16 visits ending before they start, plus the rows that depend on them.

## Vocabulary note

`vocabulary/source_to_concept_map.csv` holds a small hand-made mapping to OMOP standard concept IDs (for example SNOMED 201826 *Type 2 diabetes mellitus* and LOINC 3004410 *Hemoglobin A1c*). A production ETL would load the full OHDSI vocabularies from Athena and map through `CONCEPT_RELATIONSHIP` ("Maps to"), not a hand-made list.
