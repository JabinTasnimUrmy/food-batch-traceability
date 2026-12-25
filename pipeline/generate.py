import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
START = datetime(2026, 9, 1)
DAYS = 90

SUPPLIERS = [
    ("SUP-01", "Ardenne Beef", "Belgium", "beef"),
    ("SUP-02", "Oesling Farm", "Luxembourg", "beef"),
    ("SUP-03", "Moselle Pork", "Luxembourg", "pork"),
    ("SUP-04", "Eifel Pork", "Germany", "pork"),
    ("SUP-05", "Lorraine Poultry", "France", "poultry"),
    ("SUP-06", "Gutland Poultry", "Luxembourg", "poultry"),
    ("SUP-07", "Saar Spices", "Germany", "spices"),
    ("SUP-08", "Vosges Dairy", "France", "dairy"),
]
PRODUCTS = [
    ("PRD-01", "Beef mince 500 g", "Fresh meat", 5, ["beef"]),
    ("PRD-02", "Rib-eye steak", "Fresh meat", 8, ["beef"]),
    ("PRD-03", "Pork chops", "Fresh meat", 7, ["pork"]),
    ("PRD-04", "Mixed mince 500 g", "Fresh meat", 5, ["beef", "pork"]),
    ("PRD-05", "Chicken fillet", "Fresh meat", 6, ["poultry"]),
    ("PRD-06", "Grilling sausage", "Sausage", 14, ["pork", "spices"]),
    ("PRD-07", "Beef sausage", "Sausage", 14, ["beef", "spices"]),
    ("PRD-08", "Cooked ham", "Delicatessen", 21, ["pork", "spices"]),
    ("PRD-09", "Chicken salad", "Delicatessen", 6, ["poultry", "dairy", "spices"]),
    ("PRD-10", "Meat pie", "Delicatessen", 10, ["beef", "pork", "dairy", "spices"]),
]
STORES = [
    ("STR-01", "Esch", "South"), ("STR-02", "Differdange", "South"), ("STR-03", "Dudelange", "South"),
    ("STR-04", "Petange", "South"), ("STR-05", "Bettembourg", "South"), ("STR-06", "Kirchberg", "Centre"),
    ("STR-07", "Gare", "Centre"), ("STR-08", "Strassen", "Centre"), ("STR-09", "Mersch", "Centre"),
    ("STR-10", "Ettelbruck", "North"), ("STR-11", "Diekirch", "North"), ("STR-12", "Clervaux", "North"),
    ("STR-13", "Echternach", "East"), ("STR-14", "Grevenmacher", "East"), ("STR-15", "Remich", "East"),
]
RAW_SHELF_LIFE = {"beef": 12, "pork": 9, "poultry": 7, "spices": 180, "dairy": 20}


def write(name, header, rows):
    DATA.mkdir(exist_ok=True)
    with open(DATA / f"{name}.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def build(seed=42):
    rng = random.Random(seed)
    raw, finished, usage, deliveries = [], [], [], []
    stock = {material: [] for material in RAW_SHELF_LIFE}

    for day in range(DAYS):
        today = START + timedelta(days=day)
        for supplier_id, _, _, material in SUPPLIERS:
            interval = 30 if material == "spices" else 3
            if day % interval != int(supplier_id[-2:]) % 2 and day != 0:
                continue
            received = today + timedelta(hours=rng.randint(4, 6), minutes=rng.randint(0, 59))
            temperature = "" if material == "spices" else round(rng.gauss(2.6, 0.8), 1)
            batch = {
                "id": f"RAW-{len(raw) + 1:04d}",
                "expiry": received + timedelta(days=RAW_SHELF_LIFE[material]),
                "left": 1600.0 if material not in ("spices", "dairy") else 500.0,
            }
            stock[material].append(batch)
            raw.append([batch["id"], supplier_id, material, received, batch["expiry"].date(), batch["left"], temperature])

        for product_id, _, _, shelf_life, recipe in PRODUCTS:
            if today.weekday() == 6 or rng.random() < 0.15:
                continue
            produced = today + timedelta(hours=rng.randint(7, 13), minutes=rng.randint(0, 59))
            quantity = rng.randint(120, 320)
            shares = {m: 0.05 if m == "spices" else 0.15 if m == "dairy" else None for m in recipe}
            main = [m for m, share in shares.items() if share is None]
            for m in main:
                shares[m] = (1 - sum(s for s in shares.values() if s)) / len(main) if len(main) == 1 else 0.4
            parts = []
            for m in recipe:
                need = round(quantity * shares[m], 2)
                usable = [b for b in stock[m] if b["left"] >= 1 and b["expiry"].date() >= produced.date()]
                for batch in usable:
                    if need <= 0:
                        break
                    taken = round(min(need, batch["left"]), 2)
                    batch["left"] = round(batch["left"] - taken, 2)
                    need = round(need - taken, 2)
                    parts.append([batch["id"], taken])
            weight = round(sum(part[1] for part in parts), 2)
            if len({p[0] for p in parts}) == 0 or weight < 50:
                continue
            finished_id = f"FIN-{len(finished) + 1:04d}"
            finished.append([finished_id, product_id, produced, (produced + timedelta(days=shelf_life)).date(), weight])
            usage.extend([finished_id, raw_id, taken] for raw_id, taken in parts)

            targets = rng.sample(STORES, rng.randint(4, 10))
            weights = [rng.uniform(0.6, 1.4) for _ in targets]
            left = weight
            for index, (store, share) in enumerate(zip(targets, weights)):
                amount = left if index == len(targets) - 1 else round(weight * share / sum(weights), 2)
                left = round(left - amount, 2)
                arrival = produced + timedelta(hours=rng.randint(14, 30), minutes=rng.randint(0, 59))
                deliveries.append([f"DEL-{len(deliveries) + 1:05d}", finished_id, store[0], arrival, round(amount, 2)])
    return raw, finished, usage, deliveries


def add_errors(raw, usage, deliveries, seed=7):
    rng = random.Random(seed)
    picks = rng.sample(range(len(deliveries)), 40)
    for i in picks[:12]:
        deliveries.append(list(deliveries[i]))
    for i in picks[12:20]:
        deliveries[i][1] = "FIN-9999"
    for i in picks[20:26]:
        deliveries[i][2] = "STR-99"
    for i in picks[26:33]:
        deliveries[i][4] = -abs(deliveries[i][4])
    for i in picks[33:37]:
        deliveries[i][4] = "n/a"
    for i in picks[37:40]:
        deliveries[i][3] = deliveries[i][3] - timedelta(days=5)
    raw.append(["RAW-9001", "SUP-99", "beef", START + timedelta(days=10), (START + timedelta(days=20)).date(), 800.0, 2.4])
    usage.append(["FIN-0001", "RAW-9999", 12.0])
    return {
        "duplicate delivery number": 12, "unknown finished batch": 8, "unknown store": 6,
        "invalid quantity": 11, "delivered before production": 3, "unknown supplier": 1, "unknown raw batch": 1,
    }


def main():
    raw, finished, usage, deliveries = build()
    errors = add_errors(raw, usage, deliveries)
    write("supplier", ["supplier_id", "supplier_name", "country"], [s[:3] for s in SUPPLIERS])
    write("product", ["product_id", "product_name", "category", "shelf_life_days"], [p[:4] for p in PRODUCTS])
    write("store", ["store_id", "store_name", "region"], STORES)
    write("raw_batch", ["raw_batch_id", "supplier_id", "material", "received_at", "expiry_date", "quantity_kg", "temperature_c"], raw)
    write("finished_batch", ["finished_batch_id", "product_id", "produced_at", "expiry_date", "quantity_kg"], finished)
    write("batch_usage", ["finished_batch_id", "raw_batch_id", "quantity_kg"], usage)
    write("delivery", ["delivery_id", "finished_batch_id", "store_id", "delivered_at", "quantity_kg"], deliveries)
    (DATA / "expected_errors.json").write_text(json.dumps(errors, indent=2))
    print(f"{len(raw)} raw batches, {len(finished)} finished batches, {len(deliveries)} deliveries")


if __name__ == "__main__":
    main()
