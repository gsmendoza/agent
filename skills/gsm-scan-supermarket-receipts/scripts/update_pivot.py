#!/usr/bin/env python3
"""Merge a trip CSV into the supermarket unit-price pivot table CSV."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from receipt_common import format_decimal, parse_decimal, validate_date_str

UNIT_PRICE_HEADER = "Unit price (PHP)"


def check_libreoffice_lock(pivot_path: Path, force: bool) -> None:
    lock_path = pivot_path.parent / f".~lock.{pivot_path.name}#"
    if lock_path.exists() and not force:
        raise RuntimeError(
            f"LibreOffice lock file detected at {lock_path}. "
            f"Close {pivot_path.name} in LibreOffice Calc before updating, "
            "or pass --force to override."
        )


def load_rename_map(rename_json_path: Optional[str]) -> Dict[str, str]:
    if not rename_json_path:
        return {}
    with open(rename_json_path, "r", encoding="utf-8") as handle:
        raw = json.load(handle)
    if isinstance(raw, dict) and "rename_map" in raw:
        mapping = raw["rename_map"] or {}
    elif isinstance(raw, dict):
        mapping = raw
    else:
        raise ValueError("rename_json must be a JSON object or contain a 'rename_map' object.")
    return {str(k).strip(): str(v).strip() for k, v in mapping.items() if str(k).strip() and str(v).strip()}


def read_pivot_csv(pivot_path: Path) -> Tuple[List[str], Dict[str, Dict[str, Any]]]:
    """Read an existing 2-row header pivot CSV.

    Returns (dates, records_by_lower_name).
    """
    if not pivot_path.exists():
        return [], {}

    with open(pivot_path, "r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))

    if not rows:
        return [], {}

    if len(rows) < 2:
        raise ValueError(f"Pivot CSV {pivot_path} must have a 2-row header.")

    date_row = rows[0]
    dates = [validate_date_str(cell) for cell in date_row[2:] if cell.strip()]

    records: Dict[str, Dict[str, Any]] = {}
    for row in rows[2:]:
        if not row or not any(cell.strip() for cell in row):
            continue
        item_name = row[0].strip()
        if not item_name:
            continue
        product_description = row[1].strip() if len(row) > 1 else item_name
        prices: Dict[str, str] = {}
        for idx, date_col in enumerate(dates):
            cell_idx = idx + 2
            if cell_idx < len(row):
                cell_val = row[cell_idx].strip()
                if cell_val:
                    prices[date_col] = format_decimal(parse_decimal(cell_val, f"{item_name} {date_col}"))
        key = item_name.lower()
        records[key] = {
            "item_name": item_name,
            "product_description": product_description or item_name,
            "prices": prices,
        }

    return dates, records


def apply_renames(
    records: Dict[str, Dict[str, Any]], rename_map: Dict[str, str]
) -> List[Tuple[str, str]]:
    """Apply old_name -> new_name renames, merging historical prices if target exists."""
    applied: List[Tuple[str, str]] = []
    for old_name, new_name in rename_map.items():
        old_key = old_name.lower()
        new_key = new_name.lower()
        if old_key not in records:
            continue
        old_record = records.pop(old_key)
        if new_key in records:
            target = records[new_key]
            for d, price in old_record["prices"].items():
                target["prices"].setdefault(d, price)
            if (
                target["product_description"] == target["item_name"]
                and old_record["product_description"] != old_record["item_name"]
            ):
                target["product_description"] = old_record["product_description"]
        else:
            if old_record["product_description"] == old_record["item_name"]:
                old_record["product_description"] = new_name
            old_record["item_name"] = new_name
            records[new_key] = old_record
        applied.append((old_name, new_name))
    return applied


def read_trip_csv(trip_path: Path) -> List[Dict[str, str]]:
    with open(trip_path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        items: List[Dict[str, str]] = []
        for row in reader:
            item_name = (row.get("Item Name") or "").strip()
            if not item_name:
                continue
            product_description = (row.get("Product Description") or "").strip() or item_name
            unit_price = format_decimal(
                parse_decimal(row["Unit price (PHP)"], f"{item_name} Unit price (PHP)")
            )
            items.append(
                {
                    "item_name": item_name,
                    "product_description": product_description,
                    "unit_price": unit_price,
                }
            )
    return items


def merge_trip_into_pivot(
    trip_path: Path,
    pivot_path: Path,
    date_str: str,
    rename_map: Dict[str, str],
) -> Dict[str, Any]:
    date_str = validate_date_str(date_str)
    dates, records = read_pivot_csv(pivot_path)
    applied_renames = apply_renames(records, rename_map)

    if date_str not in dates:
        dates.append(date_str)
    dates = sorted(set(dates))

    # Clear any existing values for date_str so re-runs are idempotent.
    for record in records.values():
        record["prices"].pop(date_str, None)

    trip_items = read_trip_csv(trip_path)
    matched_count = 0
    added_count = 0

    for item in trip_items:
        key = item["item_name"].lower()
        if key in records:
            record = records[key]
            record["prices"][date_str] = item["unit_price"]
            if (
                record["product_description"] == record["item_name"]
                and item["product_description"] != item["item_name"]
            ):
                record["product_description"] = item["product_description"]
            matched_count += 1
        else:
            records[key] = {
                "item_name": item["item_name"],
                "product_description": item["product_description"],
                "prices": {date_str: item["unit_price"]},
            }
            added_count += 1

    sorted_records = sorted(records.values(), key=lambda r: r["item_name"].lower())

    pivot_path.parent.mkdir(parents=True, exist_ok=True)
    with open(pivot_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["", ""] + dates)
        writer.writerow(["Item Name", "Product Description"] + [UNIT_PRICE_HEADER] * len(dates))
        for record in sorted_records:
            price_cells = [record["prices"].get(d, "") for d in dates]
            writer.writerow(
                [record["item_name"], record["product_description"]] + price_cells
            )

    return {
        "date": date_str,
        "dates": dates,
        "total_catalog_items": len(sorted_records),
        "matched_existing": matched_count,
        "added_new": added_count,
        "renames_applied": [{"from": old, "to": new} for old, new in applied_renames],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Merge a trip CSV into purchases-groceries-supermarket.csv."
    )
    parser.add_argument("--trip-csv", required=True, help="Path to yyyy-mm-dd.csv.")
    parser.add_argument(
        "--pivot-csv",
        required=True,
        help="Path to purchases-groceries-supermarket.csv.",
    )
    parser.add_argument(
        "--date",
        help="Trip date in YYYY-MM-DD format (defaults to trip CSV filename stem).",
    )
    parser.add_argument(
        "--rename-json",
        help="Optional JSON file containing a 'rename_map' (or direct {old: new} dict).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass LibreOffice lock-file check.",
    )
    args = parser.parse_args(argv)

    trip_path = Path(args.trip_csv)
    pivot_path = Path(args.pivot_csv)
    date_str = args.date or trip_path.stem

    try:
        check_libreoffice_lock(pivot_path, args.force)
        rename_map = load_rename_map(args.rename_json)
        summary = merge_trip_into_pivot(trip_path, pivot_path, date_str, rename_map)
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(json.dumps({"status": "ok", "pivot_csv": str(pivot_path), "summary": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
