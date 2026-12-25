# Food Batch Traceability

A supplier reports that a batch of meat is unsafe. This tool shows which products contain it, which stores received them, and which stores have already removed them.

![Home page](docs/home.png)

> The data is simulated and the company is fictional. Real batch data is confidential, so I generated 90 days of production with 42 known errors. That way I can test that every error is found.

## A recall, step by step

Pork batch `RAW-0003` went into 11 product batches. They reached all 15 stores, 2,196 kg in total.

![Which store received which product](docs/recall.png)

The quality team calls the stores one by one. Each tick is saved in the database and stays there when new data is loaded.

![List of stores to call](docs/calls.png)

Some delivery records contain errors and cannot be trusted. Eight of them might belong to this recall, so the tool lists them separately.

## Other pages

**Trace a complaint** works in the other direction. Enter the batch number of a meat pie and see the suppliers behind it.

**Data checks** shows every rejected record with its reason.

![Data checks](docs/data-quality.png)

**Deliveries** shows how much one store received each day.

![Deliveries](docs/deliveries.png)

## Under the hood

The CSV files are copied into staging tables. SQL checks every record, then moves the good ones into the main tables and the bad ones into `rejected_record`. If one step fails, the whole load is rolled back.

The most important table is `batch_usage`. It stores how many kg of each raw batch went into each product batch. Because of it, one query can go from supplier to store, and another from a product back to its suppliers. Both are in [`sql/03_trace.sql`](sql/03_trace.sql).

I left out Spark and Airflow on purpose. There are about 4,600 deliveries here, and PostgreSQL handles them easily.

The [specification](docs/specification.md) lists 8 requirements. Seven have an automatic test, and the CSV download was checked by hand. This is the recall process behind the tool:

![Recall process in BPMN](docs/recall_process.png)

## Run it

You need Docker.

```bash
docker compose up --build -d
```

Then open http://localhost:8501. The 9 tests run with:

```bash
docker compose run --rm load python -m pytest -p no:cacheprovider
```

Built with PostgreSQL, Python, Streamlit and Docker by [Jabin Tasnim Khan Urmy](https://jabintasnimurmy.com).
