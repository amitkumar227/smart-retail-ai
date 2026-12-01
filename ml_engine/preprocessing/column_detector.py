from io import BytesIO
import re
from typing import Any

import pandas as pd

STANDARD_FIELD_SYNONYMS: dict[str, list[str]] = {
    "sale_date": ["date", "sale_date", "bill_date", "transaction_date", "order_date", "txn_date", "day"],
    "product_name": ["product", "product_name", "item", "item_name", "sku_name", "description", "title"],
    "sku": ["sku", "product_id", "item_code", "barcode", "upc"],
    "category": ["category", "product_category", "dept", "department", "family", "group"],
    "quantity": ["quantity", "qty", "units_sold", "units", "sold_qty", "qty_sold", "count"],
    "unit_price": ["unit_price", "price", "selling_price", "mrp", "rate", "sp"],
    "cost_price": ["cost", "cost_price", "purchase_cost", "buying_price", "cp", "cogs"],
    "discount": ["discount", "discount_amount", "disc"],
    "order_id": ["order_id", "bill_no", "invoice_no", "invoice_id", "receipt_id", "txn_id"],
    "current_stock": ["current_stock", "stock", "on_hand", "qty_on_hand", "inventory", "stock_qty"],
    "lead_time_days": ["lead_time", "lead_time_days", "supplier_lead_time"],
}

PII_PATTERNS = re.compile(
    r"(patient|customer_name|client_name|phone|mobile|cell|email|e_mail|doctor|physician|prescription|rx_no|aadhar|ssn|dob|birth|address)",
    re.IGNORECASE,
)


def _normalize_col(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def load_tabular_bytes(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Parse CSV or XLSX bytes into a raw DataFrame with string-preserved preview fidelity."""
    lower = filename.lower()
    buf = BytesIO(file_bytes)
    if lower.endswith(".csv"):
        df = pd.read_csv(buf, dtype=str, keep_default_na=False)
    elif lower.endswith(".xlsx"):
        df = pd.read_excel(buf, dtype=str, keep_default_na=False, engine="openpyxl")
    else:
        raise ValueError("Unsupported file format. Upload .csv or .xlsx files.")

    df.columns = [str(c).strip() for c in df.columns]
    return df


def detect_columns(df: pd.DataFrame) -> dict[str, Any]:
    """Infer standard field mappings, PII warnings, and probable file granularity."""
    raw_columns = list(df.columns)
    detected_map: dict[str, str] = {}
    used_targets: set[str] = set()
    pii_columns: list[str] = []

    for col in raw_columns:
        norm = _normalize_col(col)
        if PII_PATTERNS.search(norm):
            pii_columns.append(col)
            continue

        matched_target: str | None = None
        for target, synonyms in STANDARD_FIELD_SYNONYMS.items():
            if target in used_targets:
                continue
            if norm in synonyms:
                matched_target = target
                break

        if matched_target is None:
            for target, synonyms in STANDARD_FIELD_SYNONYMS.items():
                if target in used_targets:
                    continue
                if any(syn in norm for syn in synonyms):
                    matched_target = target
                    break

        if matched_target is not None:
            detected_map[col] = matched_target
            used_targets.add(matched_target)

    if "order_id" in used_targets and "quantity" in used_targets:
        suggested_granularity = "transaction"
    elif "current_stock" in used_targets and "quantity" not in used_targets:
        suggested_granularity = "inventory_snapshot"
    else:
        suggested_granularity = "daily_summary"

    preview_rows = df.head(20).to_dict(orient="records")

    return {
        "columns": raw_columns,
        "suggested_mapping": detected_map,
        "pii_columns_flagged": pii_columns,
        "suggested_granularity": suggested_granularity,
        "row_count": int(len(df)),
        "preview_rows": preview_rows,
    }
