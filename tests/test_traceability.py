import json

import pandas as pd
import pytest

from pipeline.load import ROOT, connect, load

DATA = ROOT / "data"


@pytest.fixture(scope="module")
def database():
    with connect() as connection:
        load(connection)
        yield connection


def count(database, table):
    return database.execute(f"SELECT count(*) FROM trace.{table}").fetchone()[0]


def test_every_planted_error_is_found(database):
    expected = json.loads((DATA / "expected_errors.json").read_text())
    found = dict(database.execute("SELECT reason, count(*) FROM trace.rejected_record GROUP BY reason").fetchall())
    assert found == expected


def test_no_delivery_is_lost(database):
    source = len(pd.read_csv(DATA / "delivery.csv"))
    rejected = database.execute("SELECT count(*) FROM trace.rejected_record WHERE source_table = 'delivery'").fetchone()[0]
    assert count(database, "fact_delivery") + rejected == source


def test_second_load_changes_nothing(database):
    tables = ["raw_batch", "finished_batch", "batch_usage", "fact_delivery", "rejected_record"]
    before = [count(database, table) for table in tables]
    load(database)
    assert [count(database, table) for table in tables] == before


def test_recall_matches_independent_calculation(database):
    usage = pd.read_csv(DATA / "batch_usage.csv")
    valid = pd.DataFrame(
        database.execute("SELECT delivery_id FROM trace.fact_delivery").fetchall(), columns=["delivery_id"]
    )
    deliveries = pd.read_csv(DATA / "delivery.csv").drop_duplicates("delivery_id").merge(valid)
    deliveries["quantity_kg"] = deliveries["quantity_kg"].astype(float)
    for raw_batch_id in usage["raw_batch_id"].drop_duplicates().head(50):
        batches = usage.loc[usage["raw_batch_id"] == raw_batch_id, "finished_batch_id"]
        expected = deliveries[deliveries["finished_batch_id"].isin(batches)]
        rows = database.execute("SELECT * FROM trace.recall_forward(%s)", [raw_batch_id]).fetchall()
        assert len(rows) == len(expected)
        assert float(sum(row[6] for row in rows)) == pytest.approx(expected["quantity_kg"].sum())


def test_trace_back_covers_the_whole_batch(database):
    rows = database.execute("""
        SELECT f.finished_batch_id FROM trace.finished_batch f
        JOIN trace.batch_usage u USING (finished_batch_id)
        GROUP BY f.finished_batch_id HAVING sum(u.quantity_kg) <> f.quantity_kg
    """).fetchall()
    assert rows == []


def test_unknown_batch_returns_no_stores(database):
    assert database.execute("SELECT * FROM trace.recall_forward('RAW-0000')").fetchall() == []


def test_recall_shows_rejected_deliveries_of_the_same_batch(database):
    raw_batch_id, finished_batch_id = database.execute("""
        SELECT u.raw_batch_id, u.finished_batch_id FROM trace.rejected_record j
        JOIN trace.batch_usage u ON u.finished_batch_id = j.record ->> 'finished_batch_id'
        WHERE j.reason = 'unknown store' LIMIT 1
    """).fetchone()
    rows = database.execute("SELECT * FROM trace.recall_open_items(%s)", [raw_batch_id]).fetchall()
    assert finished_batch_id in {row[3] for row in rows}
    assert "duplicate delivery number" not in {row[1] for row in rows}


def test_store_list_adds_up_to_the_deliveries(database):
    stores = database.execute("SELECT sum(quantity_kg), count(*) FROM trace.recall_stores('RAW-0003')").fetchone()
    deliveries = database.execute(
        "SELECT sum(quantity_kg), count(DISTINCT store_name) FROM trace.recall_forward('RAW-0003')"
    ).fetchone()
    assert stores == deliveries


def test_confirmed_stores_survive_a_new_load(database):
    database.execute("""
        INSERT INTO trace.recall_call (raw_batch_id, store_id, called, removed) VALUES ('RAW-0001', 'STR-01', true, true)
        ON CONFLICT (raw_batch_id, store_id) DO UPDATE SET called = true, removed = true
    """)
    database.commit()
    load(database)
    saved = database.execute(
        "SELECT called, removed FROM trace.recall_call WHERE raw_batch_id = 'RAW-0001' AND store_id = 'STR-01'"
    ).fetchone()
    database.execute("DELETE FROM trace.recall_call WHERE raw_batch_id = 'RAW-0001' AND store_id = 'STR-01'")
    database.commit()
    assert saved == (True, True)
