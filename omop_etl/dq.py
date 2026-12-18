"""Data quality checks on the OMOP tables, grouped like the OHDSI Data Quality Dashboard:
completeness, conformance and plausibility. Each check counts violating rows against a
denominator and passes when the violation rate is at or below its threshold.
"""

from __future__ import annotations

import sqlite3

# (name, category, threshold %, SQL returning (num_violated, num_denominator))
CHECKS = [
    ("measurement_value_missing", "completeness", 5.0,
     "SELECT SUM(value_as_number IS NULL), COUNT(*) FROM measurement"),
    ("condition_unmapped_concept", "completeness", 20.0,
     "SELECT SUM(condition_concept_id = 0), COUNT(*) FROM condition_occurrence"),
    ("person_gender_unmapped", "completeness", 5.0,
     "SELECT SUM(gender_concept_id = 0), COUNT(*) FROM person"),
    ("visit_end_before_start", "conformance", 0.0,
     "SELECT SUM(visit_end_datetime < visit_start_datetime), COUNT(*) FROM visit_occurrence"),
    ("condition_without_visit", "conformance", 0.0,
     """SELECT SUM(v.visit_occurrence_id IS NULL), COUNT(*)
        FROM condition_occurrence c LEFT JOIN visit_occurrence v USING (visit_occurrence_id)"""),
    ("measurement_outside_observation_period", "conformance", 0.0,
     """SELECT SUM(op.person_id IS NULL), COUNT(*)
        FROM measurement m
        LEFT JOIN observation_period op
          ON op.person_id = m.person_id
         AND m.measurement_date BETWEEN op.observation_period_start_date AND op.observation_period_end_date"""),
    ("person_implausible_age", "plausibility", 0.0,
     "SELECT SUM(year_of_birth < 1900 OR year_of_birth > CAST(strftime('%Y', 'now') AS INTEGER)), COUNT(*) "
     "FROM person"),
    ("hba1c_outside_3_to_20_pct", "plausibility", 1.0,
     """SELECT SUM(value_as_number NOT BETWEEN 3 AND 20), COUNT(*)
        FROM measurement WHERE measurement_concept_id = 3004410 AND value_as_number IS NOT NULL"""),
    ("glucose_outside_20_to_1000_mg_dl", "plausibility", 1.0,
     """SELECT SUM(value_as_number NOT BETWEEN 20 AND 1000), COUNT(*)
        FROM measurement WHERE measurement_concept_id = 3004501 AND value_as_number IS NOT NULL"""),
    ("creatinine_outside_0_2_to_15_mg_dl", "plausibility", 1.0,
     """SELECT SUM(value_as_number NOT BETWEEN 0.2 AND 15), COUNT(*)
        FROM measurement WHERE measurement_concept_id = 3016723 AND value_as_number IS NOT NULL"""),
]


def run_checks(conn: sqlite3.Connection) -> list[tuple]:
    results = []
    for name, category, threshold, sql in CHECKS:
        violated, denominator = conn.execute(sql).fetchone()
        violated, denominator = violated or 0, denominator or 0
        pct = round(100.0 * violated / denominator, 2) if denominator else 0.0
        results.append((name, category, violated, denominator, pct, threshold, int(pct <= threshold)))
    conn.execute("DELETE FROM dq_result")
    conn.executemany("INSERT INTO dq_result VALUES (?, ?, ?, ?, ?, ?, ?)", results)
    return results
