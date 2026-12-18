"""Print the data quality results, the ETL rejects and every query in sql/.

Usage:
    python -m omop_etl.report --db data/omop.db
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
DQ_SQL = "SELECT check_name, category, num_violated, num_denominator, pct_violated, threshold_pct, " \
         "CASE passed WHEN 1 THEN 'PASS' ELSE 'FAIL' END AS status FROM dq_result ORDER BY category, check_name"
REJECT_SQL = "SELECT source_table, reason, COUNT(*) AS rows_rejected FROM etl_reject " \
             "GROUP BY source_table, reason ORDER BY rows_rejected DESC"


def run_sql(conn: sqlite3.Connection, sql: str) -> tuple[list[str], list[tuple]]:
    cursor = conn.execute(sql)
    return [d[0] for d in cursor.description], cursor.fetchall()


def run_query(conn: sqlite3.Connection, name: str) -> tuple[list[str], list[tuple]]:
    return run_sql(conn, (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8"))


def format_table(columns: list[str], rows: list[tuple]) -> str:
    cells = [columns] + [["" if v is None else str(v) for v in row] for row in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(columns))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(row, widths)) for row in cells]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, default=Path("data/omop.db"))
    args = parser.parse_args()
    with sqlite3.connect(args.db) as conn:
        print("\n## data_quality\n")
        print(format_table(*run_sql(conn, DQ_SQL)))
        print("\n## etl_rejects\n")
        print(format_table(*run_sql(conn, REJECT_SQL)))
        for path in sorted(SQL_DIR.glob("*.sql")):
            print(f"\n## {path.stem}\n")
            print(format_table(*run_query(conn, path.stem)))


if __name__ == "__main__":
    main()
