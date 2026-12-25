import os
from pathlib import Path

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

BLUE = "#1f5fa8"
PALE = "#c3d2e5"
INK = "#16202e"
HEADERS = {
    "store_name": "Store", "region": "Region", "products": "Products to remove", "product_name": "Product",
    "finished_batch_id": "Product batch", "supplier_name": "Supplier", "country": "Country",
    "raw_batch_id": "Raw batch", "material": "Material", "delivery_id": "Delivery", "reason": "Problem",
    "store_id": "Store no.", "batches": "Batches", "too_warm": "Above 4 °C", "records": "Records",
    "quantity_kg": st.column_config.NumberColumn("kg", format="%.1f"),
    "produced_kg": st.column_config.NumberColumn("Made kg", format="%.1f"),
    "delivered_kg": st.column_config.NumberColumn("Delivered kg", format="%.1f"),
    "difference_kg": st.column_config.NumberColumn("Missing kg", format="%.1f"),
    "temperature_c": st.column_config.NumberColumn("°C on arrival", format="%.1f"),
    "too_warm_percent": st.column_config.NumberColumn("Share", format="%.1f %%"),
    "last_use_by": st.column_config.DateColumn("Last use-by", format="DD/MM/YYYY"),
    "expiry_date": st.column_config.DateColumn("Use by", format="DD/MM/YYYY"),
    "delivered_at": st.column_config.DatetimeColumn("Delivered", format="DD/MM/YYYY HH:mm"),
    "received_at": st.column_config.DatetimeColumn("Received", format="DD/MM/YYYY HH:mm"),
    "produced_at": st.column_config.DatetimeColumn("Made", format="DD/MM/YYYY HH:mm"),
    "delivered_text": "Delivered",
    "quantity_text": "Weight in file",
    "stores_called": "Stores called",
    "stores_done": "Stores finished",
    "called": st.column_config.CheckboxColumn("Called"),
    "removed": st.column_config.CheckboxColumn("Removed"),
}

st.set_page_config(page_title="Food Batch Traceability", layout="wide")
st.html(f"<style>{(Path(__file__).parent / 'style.css').read_text()}</style>")


def query(sql, *parameters):
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        cursor = connection.execute(sql, parameters)
        frame = pd.DataFrame(cursor.fetchall(), columns=[column.name for column in cursor.description])
    for column in frame.columns:
        if column.endswith(("_kg", "_c", "_percent")):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def save_call(batch, store_id, called, removed):
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute(
            """
            INSERT INTO trace.recall_call (raw_batch_id, store_id, called, removed) VALUES (%s, %s, %s, %s)
            ON CONFLICT (raw_batch_id, store_id)
            DO UPDATE SET called = excluded.called, removed = excluded.removed, changed_at = now()
            """,
            [batch, store_id, called, removed],
        )


def table(frame, **options):
    st.dataframe(frame, hide_index=True, column_config=HEADERS, **options)


def intro(title, text, *steps):
    items = "".join(f"<div><b>{number}</b>{step}</div>" for number, step in enumerate(steps, 1))
    guide = f'<div class="steps">{items}</div>' if steps else ""
    st.html(f'<p class="page-title">{title}</p><p class="page-text">{text}</p>{guide}')


def store_grid(deliveries):
    cells = deliveries.groupby(["store_name", "product_name"], as_index=False)["quantity_kg"].sum()
    stores = cells.groupby("store_name")["quantity_kg"].sum().sort_values(ascending=False).index.tolist()
    products = cells.groupby("product_name")["quantity_kg"].sum().sort_values(ascending=False).index.tolist()
    base = alt.Chart(cells).encode(
        x=alt.X("product_name:N", sort=products, title=None, scale=alt.Scale(domain=products),
                axis=alt.Axis(orient="top", labelAngle=0, labelLimit=140, labelFontSize=13, labelColor=INK, labelFlush=False, labelBound=False, ticks=False, domain=False, labelPadding=8)),
        y=alt.Y("store_name:N", sort=stores, title=None, scale=alt.Scale(domain=stores),
                axis=alt.Axis(labelFontSize=13, labelColor=INK, labelFlush=False, labelBound=False, ticks=False, domain=False, labelPadding=10)),
        tooltip=[
            alt.Tooltip("store_name:N", title="Store"),
            alt.Tooltip("product_name:N", title="Product"),
            alt.Tooltip("quantity_kg:Q", title="kg", format=",.1f"),
        ],
    )
    boxes = base.mark_rect(stroke="white", strokeWidth=2).encode(
        color=alt.Color("quantity_kg:Q", scale=alt.Scale(range=["#e7eef7", "#6d9fd6"]), legend=None)
    )
    numbers = base.mark_text(fontSize=13, color=INK).encode(text=alt.Text("quantity_kg:Q", format=",.0f"))
    return (boxes + numbers).properties(height=30 * len(stores) + 40).configure_view(stroke=None)


def home():
    intro(
        "What do you need to do?",
        "Choose a task. Every page starts with a short guide.",
    )
    tasks = [
        (recall_page, "A supplier reports unsafe meat", "Find the products and stores that received it, and keep track of the calls."),
        (complaint_page, "A customer complains about a product", "Find the suppliers and raw batches behind the number on the label."),
        (checks_page, "The numbers look wrong", "See which records were rejected, and why."),
        (deliveries_page, "How much did a store receive?", "Follow the deliveries of one store day by day."),
    ]
    for row in (tasks[:2], tasks[2:]):
        for column, (page, situation, result) in zip(st.columns(2), row):
            with column.container(border=True, height="stretch"):
                st.markdown(f"**{situation}**  \n{result}")
                st.page_link(page, label=f"Open {page.title}", icon=":material/arrow_forward:")

    numbers = query("""
        SELECT (SELECT count(*) FROM trace.dim_supplier) AS suppliers, (SELECT count(*) FROM trace.raw_batch) AS raw,
            (SELECT count(*) FROM trace.finished_batch) AS products, (SELECT count(*) FROM trace.dim_store) AS stores
    """).iloc[0]
    st.header("How a batch is followed")
    st.html(f"""
        <div class="chain">
        <div><strong>{numbers['suppliers']}</strong>suppliers<small>deliver meat, dairy and spices</small></div>
        <div><strong>{numbers['raw']}</strong>raw batches<small>get a number when they arrive</small></div>
        <div><strong>{numbers['products']}</strong>product batches<small>remember which raw batches they contain</small></div>
        <div><strong>{numbers['stores']}</strong>stores<small>receive the finished products</small></div>
        </div>
    """)

    st.header("Recalls in progress")
    active = query("""
        SELECT c.raw_batch_id, s.supplier_name, r.material, count(*) FILTER (WHERE c.called) AS stores_called,
            count(*) FILTER (WHERE c.removed) AS stores_done
        FROM trace.recall_call c JOIN trace.raw_batch r USING (raw_batch_id) JOIN trace.dim_supplier s USING (supplier_id)
        GROUP BY 1, 2, 3 HAVING bool_or(c.called) ORDER BY 1
    """)
    if active.empty:
        st.write("No recall has been started. It appears here when the first store is marked as called.")
    else:
        table(active)


def recall():
    intro(
        "Recall a batch",
        "Use this page when a supplier or a laboratory reports that a raw batch is unsafe.",
        "Choose the raw batch that was reported.",
        "Call each store in the list and tick <strong>Called</strong>.",
        "Tick <strong>Removed</strong> when the store confirms that the product is off the shelf.",
    )
    raw = query("""
        SELECT r.raw_batch_id, s.supplier_name, r.material, r.received_at
        FROM trace.raw_batch r JOIN trace.dim_supplier s USING (supplier_id) ORDER BY r.raw_batch_id
    """)
    names = {
        row.raw_batch_id: f"{row.raw_batch_id}  {row.supplier_name}, {row.material}, {row.received_at:%d/%m/%Y}"
        for row in raw.itertuples()
    }
    options = list(names)
    start = options.index("RAW-0003") if "RAW-0003" in options else 0
    batch = st.selectbox("Which raw batch is unsafe?", options, index=start, format_func=names.get, width=460)
    stores = query("SELECT * FROM trace.recall_stores(%s)", batch)
    if stores.empty:
        st.write("This batch is not in any delivery.")
        return

    deliveries = query("SELECT * FROM trace.recall_forward(%s)", batch)
    open_items = query("SELECT * FROM trace.recall_open_items(%s)", batch)
    done = int(stores["removed"].sum())
    facts = [
        ("Stores to call", len(stores)),
        ("Weight to remove", f"{stores['quantity_kg'].sum():,.0f} kg"),
        ("Product batches affected", deliveries["finished_batch_id"].nunique()),
        ("Stores finished", f"{done} of {len(stores)}"),
    ]
    for column, (label, value) in zip(st.columns(4), facts):
        column.metric(label, value)
    st.progress(done / len(stores))

    st.header("Which store received what")
    st.caption("Each number is the weight in kg. A darker box means more. An empty box means the store did not receive that product.")
    st.altair_chart(store_grid(deliveries))

    st.header("Stores to call")
    st.caption("The store with the most kg is at the top. Your ticks are saved at once.")
    edited = st.data_editor(
        stores,
        hide_index=True,
        column_config=HEADERS,
        column_order=["store_name", "region", "products", "quantity_kg", "last_use_by", "called", "removed"],
        disabled=["store_name", "region", "products", "quantity_kg", "last_use_by"],
        height="content",
        key=f"calls_{batch}",
    )
    changed = edited[(edited["called"] != stores["called"]) | (edited["removed"] != stores["removed"])]
    for row in changed.itertuples():
        save_call(batch, row.store_id, bool(row.called or row.removed), bool(row.removed))
    if len(changed):
        del st.session_state[f"calls_{batch}"]
        st.rerun()
    st.download_button("Download list as CSV", stores.drop(columns="store_id").to_csv(index=False), f"recall_{batch}.csv")

    if len(open_items):
        st.header(f"Not in the list: {len(open_items)} records with errors")
        st.write("These deliveries were rejected and may belong to this recall. Check them before you close it.")
        table(open_items)
    with st.expander("All deliveries"):
        table(deliveries)


def complaint():
    intro(
        "Trace a complaint",
        "Use this page when a customer reports a problem with a product.",
        "Read the batch number on the product label and choose it below.",
        "See which suppliers and raw batches are behind it.",
        "Check which other products contain the same raw batches.",
    )
    finished = query("""
        SELECT f.finished_batch_id, p.product_name, f.produced_at, f.quantity_kg
        FROM trace.finished_batch f JOIN trace.dim_product p USING (product_id) ORDER BY f.finished_batch_id
    """)
    labels = {
        row.finished_batch_id: f"{row.finished_batch_id}  {row.product_name}, {row.produced_at:%d/%m/%Y}"
        for row in finished.itertuples()
    }
    pies = finished.index[finished["product_name"] == "Meat pie"]
    batch = st.selectbox(
        "Which number is on the label?", list(labels), index=int(pies[0]) if len(pies) else 0,
        format_func=labels.get, width=460,
    )
    sources = query("SELECT * FROM trace.trace_back(%s)", batch)
    product = finished[finished["finished_batch_id"] == batch].iloc[0]
    st.write(
        f"**{product['product_name']}**, {product['quantity_kg']:,.0f} kg, made on {product['produced_at']:%d/%m/%Y at %H:%M} "
        f"from {len(sources)} raw batches."
    )
    st.header("Raw batches used")
    table(sources)
    st.header("Other products made from the same raw batches")
    table(query("""
        SELECT DISTINCT o.finished_batch_id, p.product_name, f.produced_at, f.expiry_date, o.raw_batch_id
        FROM trace.batch_usage u
        JOIN trace.batch_usage o ON o.raw_batch_id = u.raw_batch_id AND o.finished_batch_id <> u.finished_batch_id
        JOIN trace.finished_batch f ON f.finished_batch_id = o.finished_batch_id
        JOIN trace.dim_product p USING (product_id)
        JOIN trace.raw_batch r ON r.raw_batch_id = o.raw_batch_id
        WHERE u.finished_batch_id = %s AND r.material <> 'spices'
        ORDER BY f.produced_at, o.finished_batch_id
    """, batch))


def checks():
    intro(
        "Data checks",
        "Wrong records make a recall incomplete. They are kept apart here with the reason, and nothing is deleted.",
        "See how many records were rejected, and why.",
        "Choose a problem to open its records.",
        "Correct the source file and load it again.",
    )
    summary = query("SELECT * FROM trace.v_rejected_summary ORDER BY records DESC, reason")
    balance = query("SELECT * FROM trace.v_batch_balance WHERE difference_kg <> 0 ORDER BY difference_kg DESC")
    suppliers = query("SELECT * FROM trace.v_supplier_quality ORDER BY too_warm DESC, supplier_name")
    facts = [
        ("Records rejected", int(summary["records"].sum())),
        ("Product batches with missing weight", len(balance)),
        ("Raw batches above 4 °C", int(suppliers["too_warm"].sum())),
    ]
    for column, (label, value) in zip(st.columns(3), facts):
        column.metric(label, value)
    left, right = st.columns(2, gap="large")
    with left:
        st.header("Rejected records")
        table(summary[["reason", "records"]])
        reason = st.selectbox("Show records for", summary["reason"].unique())
    with right:
        st.header("Arrival temperature by supplier")
        table(suppliers)
    table(query("""
        SELECT record_id AS delivery_id, record ->> 'finished_batch_id' AS finished_batch_id,
            record ->> 'store_id' AS store_id, record ->> 'delivered_at' AS delivered_text, record ->> 'quantity_kg' AS quantity_text
        FROM trace.rejected_record WHERE reason = %s ORDER BY record_id
    """, reason))
    st.header(f"Product batches with missing weight ({len(balance)})")
    st.write("Part of the weight was made but does not appear in a valid delivery.")
    table(balance.drop(columns="product_id"), height=280)


def deliveries():
    intro(
        "Deliveries per store",
        "Choose a store to see how much it received each day. A sudden drop or peak can point to a missing or wrong record.",
    )
    daily = query("SELECT * FROM trace.v_store_daily ORDER BY store_name, delivery_date")
    store = st.selectbox("Store", sorted(daily["store_name"].unique()), width=300)
    selected = daily[daily["store_name"] == store]
    base = alt.Chart(selected).encode(x=alt.X("yearmonthdate(delivery_date):T", title=None, axis=alt.Axis(format="%d %b")))
    st.altair_chart(
        base.mark_bar(color=PALE).encode(y=alt.Y("delivered_kg:Q", title="kg"))
        + base.mark_line(color=BLUE, strokeWidth=2).encode(y="average_7_days_kg:Q"),
        height=320,
    )
    st.caption("Bars show the kg per day. The line is the average of the last 7 days.")


home_page = st.Page(home, title="Home", icon=":material/home:", default=True)
recall_page = st.Page(recall, title="Recall a batch", icon=":material/assignment_return:")
complaint_page = st.Page(complaint, title="Trace a complaint", icon=":material/search:")
checks_page = st.Page(checks, title="Data checks", icon=":material/fact_check:")
deliveries_page = st.Page(deliveries, title="Deliveries", icon=":material/local_shipping:")
page = st.navigation([home_page, recall_page, complaint_page, checks_page, deliveries_page])
st.sidebar.caption("Demo with simulated data. The company does not exist.")
if page == home_page:
    st.html("""
        <div class="band large"><div><div class="name">Food Batch Traceability</div>
        <div class="about">A supplier reports that a batch of meat is unsafe. This tool shows which products contain it,
        which stores received them, and which stores have already removed them.</div></div>
        <div class="label"><i></i>RAW-0003</div></div>
    """)
else:
    st.html("""
        <div class="band"><div><div class="name">Food Batch Traceability</div>
        <div class="about">Follow every batch of meat from the supplier to the store</div></div></div>
    """)
page.run()
