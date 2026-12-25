import os
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
TABLES = ["supplier", "product", "store", "raw_batch", "finished_batch", "batch_usage", "delivery"]


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"])


def load(connection, data=ROOT / "data"):
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute((ROOT / "sql/01_schema.sql").read_text())
        for table in TABLES:
            cursor.execute(f"TRUNCATE staging.{table}")
            with cursor.copy(f"COPY staging.{table} FROM STDIN WITH (FORMAT csv, HEADER true)") as copy:
                copy.write((data / f"{table}.csv").read_text())
        cursor.execute((ROOT / "sql/02_load.sql").read_text())
        cursor.execute((ROOT / "sql/03_trace.sql").read_text())


def main():
    with connect() as connection:
        load(connection)
        loaded = connection.execute("SELECT count(*) FROM trace.fact_delivery").fetchone()[0]
        rejected = connection.execute("SELECT count(*) FROM trace.rejected_record").fetchone()[0]
    print(f"{loaded} deliveries loaded, {rejected} records rejected")


if __name__ == "__main__":
    main()
