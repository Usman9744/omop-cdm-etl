"""Load legacy hospital CSV exports into OMOP CDM v5.4 tables in SQLite.

Usage:
    python -m omop_etl.etl --source data/source --db data/omop.db
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from .dq import run_checks

ROOT = Path(__file__).resolve().parent.parent
DDL_PATH = Path(__file__).with_name("ddl.sql")
VOCAB_PATH = ROOT / "vocabulary" / "source_to_concept_map.csv"
EHR = 32817  # type concept: "EHR"


def load_vocabulary(path: Path = VOCAB_PATH) -> dict[tuple[str, str], int]:
    with open(path, encoding="utf-8", newline="") as f:
        return {(r["source_vocabulary_id"], r["source_code"]): int(r["target_concept_id"])
                for r in csv.DictReader(f)}


def normalize_icd10(raw: str) -> str:
    """' e119 ' -> 'E11.9'. Returns '' for values that are not ICD-10 shaped."""
    code = raw.strip().upper().replace(".", "")
    if not re.fullmatch(r"[A-Z]\d{2}[0-9A-Z]{0,4}", code):
        return ""
    return code if len(code) == 3 else f"{code[:3]}.{code[3:]}"


def parse_de_date(value: str) -> date | None:
    value = value.strip()
    return datetime.strptime(value, "%d.%m.%Y").date() if value else None


def parse_de_datetime(value: str) -> datetime:
    return datetime.strptime(value.strip(), "%d.%m.%Y %H:%M")


def parse_de_number(value: str) -> float | None:
    value = value.strip().replace(".", "").replace(",", ".") if "," in value else value.strip()
    return float(value) if value else None


def _read(source: Path, name: str) -> list[dict]:
    with open(source / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def transform(source: Path, vocab: dict[tuple[str, str], int]) -> dict[str, list]:
    out: dict[str, list] = defaultdict(list)

    def reject(table: str, source_id: str, reason: str) -> None:
        out["etl_reject"].append((table, source_id, reason))

    # person
    person_ids: dict[str, int] = {}
    for row in _read(source, "patients"):
        birth = parse_de_date(row["geb_datum"])
        if birth is None:
            reject("patients", row["pat_id"], "missing birth date (year_of_birth is required)")
            continue
        pid = len(person_ids) + 1
        person_ids[row["pat_id"]] = pid
        out["person"].append((pid, vocab.get(("LOCAL_SEX", row["geschlecht"]), 0), birth.year, birth.month,
                              birth.day, birth.isoformat(), 0, 0, row["pat_id"], row["geschlecht"], 0))

    # visit_occurrence
    visit_ids: dict[str, tuple[int, int, datetime]] = {}
    span: dict[int, list[date]] = defaultdict(list)
    for row in _read(source, "visits"):
        if row["fall_id"] in visit_ids:
            reject("visits", row["fall_id"], "duplicate visit row")
            continue
        if row["pat_id"] not in person_ids:
            reject("visits", row["fall_id"], "patient not loaded")
            continue
        start, end = parse_de_datetime(row["aufnahme"]), parse_de_datetime(row["entlassung"])
        if end < start:
            reject("visits", row["fall_id"], "visit ends before it starts")
            continue
        pid = person_ids[row["pat_id"]]
        vid = len(visit_ids) + 1
        visit_ids[row["fall_id"]] = (vid, pid, start)
        span[pid] += [start.date(), end.date()]
        out["visit_occurrence"].append((vid, pid, vocab.get(("LOCAL_VISIT", row["fallart"]), 0),
                                        start.date().isoformat(), start.isoformat(sep=" "),
                                        end.date().isoformat(), end.isoformat(sep=" "), EHR, row["fallart"], 0))

    # observation_period: first to last visit per person
    for n, (pid, days) in enumerate(sorted(span.items()), start=1):
        out["observation_period"].append((n, pid, min(days).isoformat(), max(days).isoformat(), EHR))

    # condition_occurrence: unmapped codes are kept with concept_id 0, as OMOP recommends
    for row in _read(source, "diagnoses"):
        if row["fall_id"] not in visit_ids:
            reject("diagnoses", row["fall_id"], "visit not loaded")
            continue
        vid, pid, _ = visit_ids[row["fall_id"]]
        code = normalize_icd10(row["icd_code"])
        if not code:
            reject("diagnoses", row["fall_id"], f"invalid ICD-10 code {row['icd_code']!r}")
            continue
        start = parse_de_date(row["diag_datum"])
        out["condition_occurrence"].append((
            len(out["condition_occurrence"]) + 1, pid, vocab.get(("ICD10", code[:3]), 0), start.isoformat(),
            None, EHR, 0, vid, code, 0, row["diag_typ"]))

    # measurement
    for row in _read(source, "labs"):
        if row["fall_id"] not in visit_ids:
            reject("labs", row["befund_id"], "visit not loaded")
            continue
        vid, pid, _ = visit_ids[row["fall_id"]]
        taken = parse_de_datetime(row["abnahme"])
        out["measurement"].append((
            len(out["measurement"]) + 1, pid, vocab.get(("LOCAL_LAB", row["test_code"]), 0),
            taken.date().isoformat(), taken.isoformat(sep=" "), EHR, parse_de_number(row["wert"]),
            vocab.get(("LOCAL_UNIT", row["einheit"].lower()), 0), vid, row["test_code"], 0,
            row["einheit"], row["wert"]))
    return out


def run(source: Path, db_path: Path) -> dict[str, int]:
    vocab = load_vocabulary()
    data = transform(source, vocab)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(DDL_PATH.read_text(encoding="utf-8"))
        with open(VOCAB_PATH, encoding="utf-8", newline="") as f:
            conn.executemany("INSERT INTO source_to_concept_map VALUES (?, ?, ?, ?, ?, ?, ?)",
                             [tuple(r.values()) for r in csv.DictReader(f)])
        for table in ("person", "observation_period", "visit_occurrence", "condition_occurrence",
                      "measurement", "etl_reject"):
            rows = data.get(table, [])
            if rows:
                conn.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(rows[0]))})", rows)
        run_checks(conn)
    return {table: len(rows) for table, rows in data.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=Path("data/source"))
    parser.add_argument("--db", type=Path, default=Path("data/omop.db"))
    args = parser.parse_args()
    for table, count in run(args.source, args.db).items():
        print(f"{table:<22} {count:>7} rows")


if __name__ == "__main__":
    main()
