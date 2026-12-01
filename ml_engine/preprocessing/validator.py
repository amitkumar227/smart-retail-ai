from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import re
from typing import Any

import pandas as pd

from ml_engine.preprocessing.column_detector import PII_PATTERNS

CURRENCY_STRIP_RE = re.compile(r"[₹$€£¥,\s]")

DATE_FORMAT_MAP = {
    "YYYY-MM-DD": "%Y-%m-%d",
    "DD-MM-YY": "%d-%m-%y",
    "DD-MM-YYYY": "%d-%m-%Y",
    "MM-DD-YY": "%m-%d-%y",
    "MM-DD-YYYY": "%m-%d-%Y",
    "DD/MM/YYYY": "%d/%m/%Y",
    "MM/DD/YYYY": "%m/%d/%Y",
}


def parse_decimal_value(raw: Any, default: Decimal | None = None) -> Decimal | None:
    if raw is None:
        return default
    text = str(raw).strip()
    if text == "" or text.lower() in {"nan", "none", "null", "na"}:
        return default
    cleaned = CURRENCY_STRIP_RE.sub("", text)
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_date_value(raw: Any, date_format: str = "auto") -> date | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none", "null", "nat"}:
        return None
    # Strip optional timestamp suffix
    if " " in text and len(text.split(" ")[0]) >= 8:
        text = text.split(" ")[0]
    if "T" in text:
        text = text.split("T")[0]

    if date_format != "auto" and date_format in DATE_FORMAT_MAP:
        try:
            return datetime.strptime(text, DATE_FORMAT_MAP[date_format]).date()
        except ValueError:
            return None

    for fmt in ("%Y-%m-%d", "%d-%m-%y", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%m-%d-%y", "%m-%d-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    try:
        parsed = pd.to_datetime(text, dayfirst=True, errors="coerce")
        if pd.isna(parsed):
            return None
        return parsed.date()
    except Exception:
        return None


def validate_and_normalize(
    df: pd.DataFrame,
    column_map: dict[str, str],
    granularity: str = "daily_summary",
    date_format: str = "auto",
) -> dict[str, Any]:
    """Validate mapped dataset, exclude PII columns, and emit normalized records + errors."""
    # Invert map: standard_field -> source_column (ignoring unmapped or PII-blocked)
    field_to_source: dict[str, str] = {}
    blocked_pii: list[str] = []
    for src_col, target_field in column_map.items():
        if not target_field or target_field == "ignore":
            continue
        if PII_PATTERNS.search(src_col):
            blocked_pii.append(src_col)
            continue
        field_to_source[target_field] = src_col

    required = ["product_name"]
    if granularity != "inventory_snapshot":
        required.extend(["sale_date", "quantity"])
    else:
        required.append("current_stock")

    missing_required = [f for f in required if f not in field_to_source]
    if missing_required:
        return {
            "is_valid": False,
            "errors": [{"row": 0, "field": f, "message": f"Required field '{f}' is not mapped."} for f in missing_required],
            "warnings": [],
            "blocked_pii_columns": blocked_pii,
            "valid_rows": [],
            "duplicate_in_file_count": 0,
            "has_cost_price": "cost_price" in field_to_source,
        }

    errors: list[dict[str, Any]] = []
    warnings: list[str] = []
    if blocked_pii:
        warnings.append(f"Excluded sensitive PII columns: {', '.join(blocked_pii)}")
    if granularity != "inventory_snapshot" and "unit_price" not in field_to_source:
        warnings.append("No selling price mapped: unit quantities will import, but revenue will be $0.")
    if granularity != "inventory_snapshot" and "cost_price" not in field_to_source:
        warnings.append("No cost price mapped: revenue is tracked, but profit margins cannot be calculated.")

    valid_rows: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    duplicate_in_file = 0

    for idx, row in df.iterrows():
        row_num = int(idx) + 1
        product_name = str(row.get(field_to_source["product_name"], "")).strip()
        if not product_name:
            errors.append({"row": row_num, "field": "product_name", "message": "Missing product name"})
            continue

        sale_date: date | None = date.today()
        if "sale_date" in field_to_source:
            sale_date = parse_date_value(row.get(field_to_source["sale_date"]), date_format=date_format)
            if sale_date is None:
                errors.append({"row": row_num, "field": "sale_date", "message": "Invalid or missing date"})
                continue

        qty = Decimal("0")
        if "quantity" in field_to_source:
            parsed_qty = parse_decimal_value(row.get(field_to_source["quantity"]))
            if parsed_qty is None or parsed_qty <= 0:
                errors.append({"row": row_num, "field": "quantity", "message": "Quantity must be greater than 0"})
                continue
            qty = parsed_qty

        unit_price = Decimal("0.00")
        if "unit_price" in field_to_source:
            parsed_price = parse_decimal_value(row.get(field_to_source["unit_price"]))
            if parsed_price is None or parsed_price < 0:
                errors.append({"row": row_num, "field": "unit_price", "message": "Invalid unit price"})
                continue
            unit_price = parsed_price

        cost_price: Decimal | None = None
        if "cost_price" in field_to_source:
            parsed_cost = parse_decimal_value(row.get(field_to_source["cost_price"]))
            if parsed_cost is not None and parsed_cost >= 0:
                cost_price = parsed_cost

        discount = Decimal("0.00")
        if "discount" in field_to_source:
            parsed_disc = parse_decimal_value(row.get(field_to_source["discount"]), default=Decimal("0.00"))
            if parsed_disc is not None and parsed_disc >= 0:
                discount = parsed_disc

        current_stock: Decimal | None = None
        if "current_stock" in field_to_source:
            parsed_stock = parse_decimal_value(row.get(field_to_source["current_stock"]))
            if parsed_stock is not None and parsed_stock >= 0:
                current_stock = parsed_stock

        lead_time: int | None = None
        if "lead_time_days" in field_to_source:
            parsed_lt = parse_decimal_value(row.get(field_to_source["lead_time_days"]))
            if parsed_lt is not None and parsed_lt >= 0:
                lead_time = int(parsed_lt)

        category = str(row.get(field_to_source["category"], "")).strip() if "category" in field_to_source else ""
        sku = str(row.get(field_to_source["sku"], "")).strip() if "sku" in field_to_source else ""
        order_id = str(row.get(field_to_source["order_id"], "")).strip() if "order_id" in field_to_source else ""

        line_total = max(Decimal("0.00"), (qty * unit_price) - discount)
        hash_payload = f"{granularity}|{sale_date.isoformat()}|{order_id}|{product_name.lower()}|{qty}|{unit_price}"
        row_hash = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()

        if granularity != "inventory_snapshot" and row_hash in seen_hashes:
            duplicate_in_file += 1
            continue
        seen_hashes.add(row_hash)

        valid_rows.append(
            {
                "sale_date": sale_date,
                "product_name": product_name,
                "sku": sku or None,
                "category": category or "Uncategorized",
                "quantity": qty,
                "unit_price": unit_price,
                "cost_price": cost_price,
                "discount_amount": discount,
                "line_total": line_total,
                "order_id": order_id or None,
                "current_stock": current_stock,
                "lead_time_days": lead_time,
                "row_hash": row_hash,
            }
        )

    if duplicate_in_file > 0:
        warnings.append(f"Detected {duplicate_in_file} duplicate rows inside this file (deduplicated).")

    return {
        "is_valid": len(valid_rows) > 0 and len(errors) == 0,
        "has_partial_valid": len(valid_rows) > 0,
        "errors": errors[:100],
        "total_error_count": len(errors),
        "warnings": warnings,
        "blocked_pii_columns": blocked_pii,
        "valid_rows": valid_rows,
        "duplicate_in_file_count": duplicate_in_file,
        "has_cost_price": "cost_price" in field_to_source,
    }
