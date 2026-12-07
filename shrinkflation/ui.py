"""Streamlit presentation layer for the local product-observation app."""

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from shrinkflation.agent import (
    INSUFFICIENT_EVIDENCE,
    NO_SIGNIFICANT_CHANGE,
    POSSIBLE_REDUCTION,
    UNIT_PRICE_ALERT,
    analyze_all,
)
from shrinkflation.csv_io import (
    findings_csv,
    import_rows,
    observations_csv,
    template_csv,
    validate_csv,
)
from shrinkflation.database import (
    add_observation,
    create_product,
    initialize_database,
    list_observations,
    list_products,
    observation_count,
    seed_demo_data,
    transaction,
)


st.set_page_config(page_title="Shrinkflation Detective", page_icon="🔎", layout="wide")

_CATEGORY_ICON = {
    POSSIBLE_REDUCTION: "⚠️",
    UNIT_PRICE_ALERT: "📈",
    NO_SIGNIFICANT_CHANGE: "✅",
    INSUFFICIENT_EVIDENCE: "ℹ️",
}


def _show_finding(finding, expanded=False):
    with st.expander(
        f"{_CATEGORY_ICON.get(finding.category, 'ℹ️')} {finding.product_name} — "
        f"{finding.category} ({finding.confidence}% confidence)",
        expanded=expanded,
    ):
        st.write(f"**Brand:** {finding.brand}")
        st.write(finding.explanation)
        if finding.earlier_unit_price is not None:
            left, right = st.columns(2)
            left.metric(
                "Earlier unit price",
                f"{finding.earlier_unit_price:.2f} {finding.price_unit}",
            )
            right.metric(
                "Latest unit price",
                f"{finding.latest_unit_price:.2f} {finding.price_unit}",
            )
        st.caption(
            f"Confidence is a transparent rule-based score, not a statistical "
            f"probability: {finding.confidence_reason}."
        )
        st.info(f"**Next action:** {finding.next_action}")


def _findings(rows, threshold):
    return analyze_all(rows, threshold) if rows else []


def _chart_rows(rows):
    """Keep the chart on one dimension and currency so its axes stay comparable."""
    if not rows:
        return []
    latest = max(rows, key=lambda row: row["observed_at"])
    return [
        row for row in rows
        if row["dimension"] == latest["dimension"]
        and row["currency"] == latest["currency"]
    ]


def _product_chart(rows):
    frame = pd.DataFrame(
        [
            {
                "Date": row["observed_at"],
                "Quantity": row["quantity"],
                "Package unit": row["unit"],
                "Normalized quantity": row["base_quantity"],
                "Price": row["price"],
                "Currency": row["currency"],
                "Retailer": row["retailer"],
                "Unit price": row["price"] / row["base_quantity"],
                "Price denominator": {"mass": "per kg", "volume": "per L", "count": "per item"}[
                    row["dimension"]
                ],
            }
            for row in _chart_rows(rows)
        ]
    )
    if frame.empty:
        return
    chart = make_subplots(specs=[[{"secondary_y": True}]])
    chart.add_trace(
        go.Scatter(
            x=frame["Date"], y=frame["Normalized quantity"], name="Package quantity",
            mode="lines+markers", customdata=frame[["Package unit", "Retailer"]],
            hovertemplate="%{x}<br>%{y:g} base units (%{customdata[0]})"
                          "<br>%{customdata[1]}<extra></extra>",
        ),
        secondary_y=False,
    )
    chart.add_trace(
        go.Scatter(
            x=frame["Date"], y=frame["Unit price"], name="Unit price",
            mode="lines+markers", customdata=frame[["Currency", "Price denominator", "Retailer"]],
            hovertemplate="%{x}<br>%{customdata[0]} %{y:.2f} %{customdata[1]}"
                          "<br>%{customdata[2]}<extra></extra>",
        ),
        secondary_y=True,
    )
    chart.update_layout(title="Package quantity and unit price over time", hovermode="x unified")
    chart.update_yaxes(title_text="Normalized quantity (kg / L / item)", secondary_y=False)
    chart.update_yaxes(title_text="Price per kg / L / item", secondary_y=True)
    st.plotly_chart(chart, use_container_width=True)
    st.caption(
        "The chart includes only observations matching the latest record's size dimension "
        "and currency; retailers are shown in hover details. The table retains all records."
    )


def _observation_form(products):
    st.subheader("Record an observation")
    if products:
        mode = st.radio(
            "Product identity",
            ("Choose an existing product", "Create a new product"),
            horizontal=True,
        )
    else:
        mode = "Create a new product"
        st.info("Create your first product profile; product names are never auto-merged.")

    with st.form("observation_form", clear_on_submit=True):
        if mode == "Choose an existing product":
            choices = {
                f"{product['name']} — {product['brand']} · ID {product['id'][:8]}": product["id"]
                for product in products
                if not product["is_demo"]
            }
            if choices:
                selected_label = st.selectbox("Exact product profile", list(choices))
                product_id = choices[selected_label]
                product_name = product_brand = None
            else:
                st.warning("No user-created product profiles are available to select.")
                product_id = product_name = product_brand = None
        else:
            product_id = None
            product_name = st.text_input("Product name")
            product_brand = st.text_input("Brand")

        quantity_col, unit_col = st.columns([2, 1])
        quantity = quantity_col.number_input("Package quantity", min_value=0.001, value=500.0)
        unit = unit_col.selectbox(
            "Unit", ("g", "kg", "ml", "L", "item", "count", "piece", "each")
        )
        price_col, currency_col = st.columns([2, 1])
        price = price_col.number_input("Shelf price", min_value=0.01, value=1.00, step=0.25)
        currency = currency_col.text_input("Currency (ISO code)", value="USD", max_chars=3)
        retailer = st.text_input("Retailer")
        observed_at = st.date_input("Observation date", value=date.today())
        notes = st.text_area("Notes (optional)")
        image = st.file_uploader(
            "Package label image (optional)", type=("png", "jpg", "jpeg", "webp")
        )
        submitted = st.form_submit_button("Save observation", type="primary")

    if submitted:
        if mode == "Choose an existing product" and product_id is None:
            st.error("Choose or create a user product profile before saving.")
            return
        if mode == "Create a new product" and (not product_name or not product_brand):
            st.error("Product name and brand are required.")
            return
        try:
            with transaction() as connection:
                if mode == "Create a new product":
                    product_id = create_product(connection, product_name, product_brand)
                add_observation(
                    connection=connection,
                    product_id=product_id,
                    quantity=quantity,
                    unit=unit,
                    price=price,
                    currency=currency,
                    retailer=retailer,
                    observed_at=observed_at.isoformat(),
                    notes=notes,
                    image=image.getvalue() if image else None,
                    image_mime=image.type if image else None,
                )
            st.success("Observation saved. The product profile was not merged with any other product.")
        except (ValueError, KeyError) as exc:
            st.error(str(exc))


def _dashboard(rows, products, threshold):
    findings = _findings(rows, threshold)
    st.title("Shrinkflation Detective")
    st.caption(
        "A local, evidence-first tracker. It flags possible package-size reductions "
        "separately from unit-price changes; it does not infer intent."
    )
    metric_a, metric_b, metric_c = st.columns(3)
    metric_a.metric("Tracked products", len(products))
    metric_b.metric(
        "Possible size reductions",
        sum(item.category == POSSIBLE_REDUCTION for item in findings),
    )
    metric_c.metric("Unit-price alerts", sum(item.unit_price_alert for item in findings))

    product_ids = {row["product_id"] for row in rows}
    chart_products = [product for product in products if product["id"] in product_ids]
    if chart_products:
        options = {
            f"{product['name']} — {product['brand']}": product["id"]
            for product in chart_products
        }
        selected = st.selectbox("Product chart", list(options), key="dashboard_chart_product")
        st.subheader("Size and unit-price history")
        _product_chart([row for row in rows if row["product_id"] == options[selected]])

    if st.button("Load clearly labeled synthetic demo data"):
        with transaction() as connection:
            added = seed_demo_data(connection)
        if added:
            st.success("Synthetic examples added and marked as demo data.")
        else:
            st.info("Synthetic demo records are already present.")
        st.rerun()

    st.subheader("Recent findings")
    if not findings:
        st.info("No observations yet. Add one, import a CSV, or explicitly load synthetic demo data.")
        return
    for finding in reversed(findings[-8:]):
        _show_finding(finding)


def _history(products, rows, threshold):
    st.title("Product history")
    if not products:
        st.info("No products in this data view. Add an observation or load demo data.")
        return
    options = {
        f"{product['name']} — {product['brand']} ({product['observation_count']} observations)": product["id"]
        for product in products
    }
    label = st.selectbox("Select a tracked product", list(options))
    selected_id = options[label]
    product_rows = [row for row in rows if row["product_id"] == selected_id]
    if not product_rows:
        st.info("No observations in this data view for the selected product.")
        return

    frame = pd.DataFrame(
        [
            {
                "Date": row["observed_at"],
                "Quantity": row["quantity"],
                "Package unit": row["unit"],
                "Normalized quantity": row["base_quantity"],
                "Price": row["price"],
                "Currency": row["currency"],
                "Retailer": row["retailer"],
                "Unit price": row["price"] / row["base_quantity"],
                "Price denominator": {"mass": "per kg", "volume": "per L", "count": "per item"}[
                    row["dimension"]
                ],
                "Notes": row["notes"],
            }
            for row in product_rows
        ]
    )
    st.dataframe(
        frame[[
            "Date", "Quantity", "Package unit", "Price", "Currency", "Unit price",
            "Price denominator", "Retailer", "Notes",
        ]],
        use_container_width=True,
        hide_index=True,
    )
    _product_chart(product_rows)
    st.caption(
        "Agent comparisons require this exact product profile, matching currency, size "
        "dimension, and retailer. Retailers are visible above."
    )
    finding = next((item for item in _findings(rows, threshold) if item.product_id == selected_id), None)
    if finding:
        st.subheader("Latest comparison")
        _show_finding(finding, expanded=True)
    image_row = next((row for row in reversed(product_rows) if row["image"]), None)
    if image_row:
        st.subheader("Latest available package image")
        st.image(image_row["image"], caption=f"{image_row['observed_at']} · {image_row['retailer']}")


def _findings_page(rows, threshold):
    st.title("Agent findings")
    st.caption(
        f"The unit-price alert triggers only when the increase is strictly above "
        f"{threshold:g}%. A price increase alone is never called shrinkflation."
    )
    findings = _findings(rows, threshold)
    if not findings:
        st.info("Record at least one observation to see a finding.")
        return
    for finding in reversed(findings):
        _show_finding(finding, expanded=True)


def _csv_page(products, scope):
    st.title("CSV import and export")
    st.write(
        "Download the template, fill one observation per row, then upload it. "
        "Dates must use YYYY-MM-DD. A row without `product_id` creates a distinct "
        "product profile; rows are never merged by name."
    )
    st.download_button(
        "Download CSV template", template_csv(), "shrinkflation_template.csv", "text/csv"
    )
    uploaded = st.file_uploader("Upload observations CSV", type=("csv",), key="csv_upload")
    if uploaded is not None:
        try:
            text = uploaded.getvalue().decode("utf-8-sig")
        except UnicodeDecodeError:
            st.error("CSV must be encoded as UTF-8.")
            return
        with transaction() as connection:
            user_products = list_products(connection, scope="user")
        existing = {
            product["id"]: {"name": product["name"], "brand": product["brand"]}
            for product in user_products
        }
        valid_rows, errors = validate_csv(text, existing)
        if errors:
            st.error("No rows were imported. Fix every reported row and upload again.")
            for error in errors:
                st.write(f"- {error}")
        else:
            st.success(f"All {len(valid_rows)} row(s) passed validation.")
            if st.button("Import all validated rows", type="primary"):
                with transaction() as connection:
                    imported, created = import_rows(connection, valid_rows)
                st.success(
                    f"Imported {imported} observation(s); created {created} distinct "
                    "product profile(s) for rows without IDs."
                )
                st.rerun()

    with transaction() as connection:
        rows = list_observations(connection, scope)
    findings = _findings(rows, st.session_state.threshold_percent)
    st.subheader("Export")
    export_a, export_b = st.columns(2)
    export_a.download_button(
        "Export observations", observations_csv(rows), "observations.csv", "text/csv"
    )
    export_b.download_button(
        "Export findings", findings_csv(findings), "findings.csv", "text/csv"
    )


def run_app():
    initialize_database()
    st.sidebar.title("Shrinkflation Detective")
    st.sidebar.caption("Runs locally · data stored in SQLite")
    with st.sidebar:
        scope_label = st.radio("Data view", ("User data", "Synthetic demo", "All data"))
        scope = {"User data": "user", "Synthetic demo": "demo", "All data": "all"}[scope_label]
        threshold = st.number_input(
            "Unit-price alert threshold (%)",
            min_value=0.0,
            max_value=500.0,
            value=float(st.session_state.get("threshold_percent", 5.0)),
            step=0.5,
            help="A unit-price increase is flagged only when it is strictly above this percent.",
        )
        st.session_state.threshold_percent = threshold
        st.caption(
            "Possible size reduction and unit-price increase are separate evidence-based "
            "findings. Demo records are synthetic and labeled."
        )
        page = st.radio("Navigate", ("Dashboard", "Add observation", "Product history", "Agent findings", "CSV import/export"))

    with transaction() as connection:
        products = list_products(connection, scope)
        user_products = list_products(connection, "user")
        rows = list_observations(connection, scope)
        count = observation_count(connection, scope)

    st.sidebar.caption(f"{count} observation(s) in this view")
    if page == "Dashboard":
        _dashboard(rows, products, threshold)
    elif page == "Add observation":
        st.title("Add an observation")
        _observation_form(user_products)
    elif page == "Product history":
        _history(products, rows, threshold)
    elif page == "Agent findings":
        _findings_page(rows, threshold)
    else:
        _csv_page(products, scope)
