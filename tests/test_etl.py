import csv
import sqlite3
from datetime import date

import pytest

from omop_etl import etl
from omop_etl.generate import generate
from omop_etl.report import SQL_DIR, run_query


@pytest.mark.parametrize("raw, expected", [
    ("E11.9", "E11.9"),
    ("E119", "E11.9"),
    (" e11.65 ", "E11.65"),
    ("I10", "I10"),
    ("N183", "N18.3"),
    ("11.9", ""),
    ("", ""),
])
def test_normalize_icd10(raw, expected):
    assert etl.normalize_icd10(raw) == expected


def test_german_number_and_date_parsing():
    assert etl.parse_de_number("7,2") == 7.2
    assert etl.parse_de_number("1.234,5") == 1234.5
    assert etl.parse_de_number("") is None
    assert etl.parse_de_date("05.03.1961") == date(1961, 3, 5)


def test_vocabulary_maps_to_standard_concepts():
    vocab = etl.load_vocabulary()
    assert vocab[("ICD10", "E11")] == 201826       # SNOMED Type 2 diabetes mellitus
    assert vocab[("LOCAL_LAB", "HBA1C_P")] == 3004410  # LOINC HbA1c
    assert vocab[("LOCAL_VISIT", "STAT")] == 9201      # Inpatient Visit


def write_source(tmp_path, patients, visits, diagnoses, labs):
    tables = {"patients": patients, "visits": visits, "diagnoses": diagnoses, "labs": labs}
    headers = {
        "patients": ["pat_id", "geschlecht", "geb_datum", "plz"],
        "visits": ["fall_id", "pat_id", "fallart", "aufnahme", "entlassung"],
        "diagnoses": ["fall_id", "icd_code", "diag_datum", "diag_typ"],
        "labs": ["befund_id", "fall_id", "test_code", "wert", "einheit", "abnahme"],
    }
    for name, rows in tables.items():
        with open(tmp_path / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers[name], delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
    return tmp_path


def test_transform_rules(tmp_path):
    source = write_source(
        tmp_path,
        patients=[{"pat_id": "P1", "geschlecht": "F", "geb_datum": "01.02.1960", "plz": "94469"},
                  {"pat_id": "P2", "geschlecht": "M", "geb_datum": "", "plz": "94469"}],
        visits=[{"fall_id": "F1", "pat_id": "P1", "fallart": "STAT",
                 "aufnahme": "01.03.2025 08:00", "entlassung": "05.03.2025 10:00"},
                {"fall_id": "F1", "pat_id": "P1", "fallart": "STAT",
                 "aufnahme": "01.03.2025 08:00", "entlassung": "05.03.2025 10:00"},
                {"fall_id": "F2", "pat_id": "P2", "fallart": "AMB",
                 "aufnahme": "01.03.2025 08:00", "entlassung": "01.03.2025 09:00"}],
        diagnoses=[{"fall_id": "F1", "icd_code": "e119", "diag_datum": "01.03.2025", "diag_typ": "HD"},
                   {"fall_id": "F1", "icd_code": "R51", "diag_datum": "01.03.2025", "diag_typ": "ND"}],
        labs=[{"befund_id": "L1", "fall_id": "F1", "test_code": "HBA1C_P", "wert": "9,4", "einheit": "%",
               "abnahme": "01.03.2025 09:00"}],
    )
    out = etl.transform(source, etl.load_vocabulary())

    assert len(out["person"]) == 1 and out["person"][0][1] == 8532          # FEMALE
    assert len(out["visit_occurrence"]) == 1 and out["visit_occurrence"][0][2] == 9201
    conditions = {row[8]: row[2] for row in out["condition_occurrence"]}
    assert conditions == {"E11.9": 201826, "R51": 0}                         # unmapped kept as 0
    assert out["measurement"][0][6] == 9.4 and out["measurement"][0][7] == 8554
    reasons = sorted(r[2] for r in out["etl_reject"])
    assert reasons == ["duplicate visit row", "missing birth date (year_of_birth is required)",
                       "patient not loaded"]
    assert out["observation_period"][0][2:4] == ("2025-03-01", "2025-03-05")


def test_end_to_end_with_data_quality(tmp_path):
    generate(150, tmp_path / "source", seed=2)
    db = tmp_path / "omop.db"
    counts = etl.run(tmp_path / "source", db)
    assert counts["person"] > 140

    with sqlite3.connect(db) as conn:
        checks = dict(conn.execute("SELECT check_name, passed FROM dq_result").fetchall())
        # rows that break OMOP rules must never reach the CDM tables
        assert checks["visit_end_before_start"] == 1
        assert checks["condition_without_visit"] == 1
        assert checks["person_implausible_age"] == 1
        orphan_measurements = conn.execute(
            "SELECT COUNT(*) FROM measurement m LEFT JOIN person p USING (person_id) WHERE p.person_id IS NULL"
        ).fetchone()[0]
        assert orphan_measurements == 0
        for path in SQL_DIR.glob("*.sql"):
            _, rows = run_query(conn, path.stem)
            assert rows, f"{path.stem} returned no rows"
