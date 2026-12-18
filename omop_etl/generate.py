"""Generate synthetic CSV exports from a pretend legacy hospital information system.

The exports look like real extracts and have the same problems:
- German date format (DD.MM.YYYY) and comma decimals ("7,2"),
- ICD-10 codes written with and without the dot ("E11.9", "E119"), some lower case,
- local lab and visit codes instead of standard ones,
- missing birth dates, unknown sex, duplicate rows, implausible lab values,
- codes that have no mapping yet.

Usage:
    python -m omop_etl.generate --patients 800 --out data/source --seed 11
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

DX = {  # ICD-10 code -> (weight, local lab panel typically ordered)
    "E11.9": (6, ["HBA1C_P", "GLU_S"]),
    "E11.65": (2, ["HBA1C_P", "GLU_S"]),
    "I10": (8, ["CREA_S"]),
    "I50.9": (3, ["CREA_S"]),
    "I48.0": (2, ["CREA_S"]),
    "J18.9": (3, []),
    "J44.1": (2, []),
    "J45.9": (2, []),
    "E78.0": (4, ["LDL_C"]),
    "E66.0": (3, ["GLU_S"]),
    "N18.3": (2, ["CREA_S"]),
    "R51": (2, []),        # headache: deliberately left unmapped
    "Z00.0": (2, []),      # general check-up: deliberately left unmapped
}
LABS = {  # local code -> (unit, mean, sd, decimals)
    "HBA1C_P": ("%", 7.6, 1.6, 1),
    "GLU_S": ("mg/dl", 135, 40, 0),
    "CREA_S": ("mg/dl", 1.1, 0.4, 2),
    "LDL_C": ("mg/dl", 135, 35, 0),
}
VISIT_TYPES = [("AMB", 6), ("STAT", 3), ("NOTF", 2)]
START, END = date(2023, 1, 1), date(2026, 6, 30)


def _de_date(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def _de_datetime(dt: datetime) -> str:
    return dt.strftime("%d.%m.%Y %H:%M")


def _messy_icd(code: str, rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.25:
        return code.replace(".", "")
    if roll < 0.30:
        return code.lower()
    if roll < 0.33:
        return f" {code} "
    return code


def generate(patients: int, out_dir: Path, seed: int = 11) -> dict[str, int]:
    rng = random.Random(seed)
    rows = {"patients": [], "visits": [], "diagnoses": [], "labs": []}
    visit_no = lab_no = 0

    for p in range(1, patients + 1):
        pat_id = f"P{p:06d}"
        birth = START - timedelta(days=rng.randint(18 * 365, 90 * 365))
        sex = rng.choices(["M", "F", "U"], weights=[49, 49, 2])[0]
        rows["patients"].append({
            "pat_id": pat_id,
            "geschlecht": sex,
            "geb_datum": "" if rng.random() < 0.02 else _de_date(birth),
            "plz": f"{rng.randint(80000, 94999)}",
        })
        problems = rng.sample(list(DX), k=rng.choices([1, 2, 3], weights=[5, 3, 2])[0])
        for _ in range(rng.randint(1, 6)):
            visit_no += 1
            visit_id = f"F{visit_no:07d}"
            vtype = rng.choices([v for v, _ in VISIT_TYPES], weights=[w for _, w in VISIT_TYPES])[0]
            admit = datetime.combine(START + timedelta(days=rng.randrange((END - START).days)),
                                     datetime.min.time()) + timedelta(minutes=rng.randrange(7 * 60, 20 * 60))
            if vtype == "STAT":
                discharge = admit + timedelta(days=rng.randint(1, 12), hours=rng.randint(0, 8))
            else:
                discharge = admit + timedelta(hours=rng.uniform(0.3, 6))
            if rng.random() < 0.005:
                discharge = admit - timedelta(days=1)  # data entry error: ends before it starts
            visit = {"fall_id": visit_id, "pat_id": pat_id, "fallart": vtype,
                     "aufnahme": _de_datetime(admit), "entlassung": _de_datetime(discharge)}
            rows["visits"].append(visit)
            if rng.random() < 0.01:
                rows["visits"].append(dict(visit))  # duplicate export row

            for code in rng.sample(problems, k=rng.randint(1, len(problems))):
                rows["diagnoses"].append({"fall_id": visit_id, "icd_code": _messy_icd(code, rng),
                                          "diag_datum": _de_date(admit.date()),
                                          "diag_typ": rng.choice(["HD", "ND"])})
                for lab in DX[code][1]:
                    unit, mean, sd, decimals = LABS[lab]
                    value = round(max(mean * 0.3, rng.gauss(mean, sd)), decimals)
                    if rng.random() < 0.01:
                        value = value * 10  # implausible: decimal point slipped
                    lab_no += 1
                    rows["labs"].append({
                        "befund_id": f"L{lab_no:08d}", "fall_id": visit_id, "test_code": lab,
                        "wert": "" if rng.random() < 0.01 else f"{value}".replace(".", ","),
                        "einheit": unit,
                        "abnahme": _de_datetime(admit + timedelta(minutes=rng.randint(10, 240))),
                    })

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in rows.items():
        with open(out_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), delimiter=";")
            writer.writeheader()
            writer.writerows(data)
    return {name: len(data) for name, data in rows.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--patients", type=int, default=800)
    parser.add_argument("--out", type=Path, default=Path("data/source"))
    parser.add_argument("--seed", type=int, default=11)
    args = parser.parse_args()
    for name, count in generate(args.patients, args.out, args.seed).items():
        print(f"{name:<10} {count:>7} rows")


if __name__ == "__main__":
    main()
