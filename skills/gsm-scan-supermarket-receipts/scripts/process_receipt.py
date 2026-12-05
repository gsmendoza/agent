#!/usr/bin/env python3
"""Validate transcribed receipt JSON and write a sorted trip CSV."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from receipt_common import format_decimal, parse_decimal, validate_date_str

TRIP_HEADERS = [
    "Item Name",
    "Product Description",
    "Unit price (PHP)",
    "Number of units",
    "Total Price (PHP)",
]


def load_trip_data(input_path: str) -> Dict[str, Any]:
    if input_path == "-":
        return json.load(sys.stdin)
    with open(input_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_and_consolidate(
    data: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], List[str], Dict[str, Any]]:
    """Validate line items and receipt totals, consolidating identical lines.

    Returns (rows, warnings, summary). Raises ValueError on math or total errors.
    """
    if "date" in data and data["date"]:
        validate_date_str(str(data["date"]))

    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("Input JSON must include a non-empty 'items' list.")

    errors: List[str] = []
    warnings: List[str] = []
    consolidated: Dict[Tuple[str, Decimal], Dict[str, Any]] = {}
    seen_prices_by_name: Dict[str, List[Decimal]] = {}

    computed_subtotal = Decimal("0")
    computed_pos_units = 0

    for idx, item in enumerate(raw_items, start=1):
        item_name = str(item.get("item_name", "")).strip()
        if not item_name:
            errors.append(f"Line {idx}: missing 'item_name'.")
            continue

        product_description = str(
            item.get("product_description", item_name)
        ).strip() or item_name

        try:
            unit_price = parse_decimal(item["unit_price"], f"line {idx} unit_price")
            units = parse_decimal(item["units"], f"line {idx} units")
            total_price = parse_decimal(item["total_price"], f"line {idx} total_price")
        except (KeyError, ValueError) as exc:
            errors.append(f"Line {idx} ({item_name}): {exc}")
            continue

        expected_total = (unit_price * units).quantize(Decimal("0.01"))
        if abs(expected_total - total_price) > Decimal("0.01"):
            errors.append(
                f"Line {idx} ({item_name}): unit_price ({unit_price}) * units ({units}) "
                f"= {expected_total}, but total_price is {total_price}."
            )

        computed_subtotal += total_price
        if units % Decimal("1") == 0:
            computed_pos_units += int(units)
        else:
            # SM Supermarket POS counts weighted items as 1 purchased item.
            computed_pos_units += 1

        name_key = item_name.lower()
        seen_prices = seen_prices_by_name.setdefault(name_key, [])
        if unit_price not in seen_prices:
            seen_prices.append(unit_price)
            if len(seen_prices) > 1:
                warnings.append(
                    f"Item {item_name!r} appears with multiple unit prices: "
                    f"{[format_decimal(p) for p in seen_prices]}."
                )

        key = (name_key, unit_price)
        if key in consolidated:
            consolidated[key]["units"] += units
            consolidated[key]["total_price"] += total_price
            if (
                consolidated[key]["product_description"]
                == consolidated[key]["item_name"]
                and product_description != item_name
            ):
                consolidated[key]["product_description"] = product_description
        else:
            consolidated[key] = {
                "item_name": item_name,
                "product_description": product_description,
                "unit_price": unit_price,
                "units": units,
                "total_price": total_price,
            }

    discount = parse_decimal(data.get("discount", 0), "discount")
    computed_total = computed_subtotal - discount

    receipt_total: Optional[Decimal] = None
    if data.get("receipt_total") is not None:
        receipt_total = parse_decimal(data["receipt_total"], "receipt_total")
        if abs(computed_total - receipt_total) > Decimal("0.01"):
            diff = computed_total - receipt_total
            errors.append(
                f"Receipt total mismatch: computed {computed_total:.2f} "
                f"(subtotal {computed_subtotal:.2f} - discount {discount:.2f}) "
                f"vs receipt_total {receipt_total:.2f} (diff {diff:+.2f})."
            )

    items_purchased: Optional[int] = None
    if data.get("items_purchased") is not None:
        items_purchased = int(data["items_purchased"])
        if computed_pos_units != items_purchased:
            warnings.append(
                f"Item count differs from receipt: computed {computed_pos_units} "
                f"vs items_purchased {items_purchased}."
            )

    if errors:
        raise ValueError("Validation failed:\n- " + "\n- ".join(errors))

    sorted_rows = sorted(
        consolidated.values(),
        key=lambda row: (row["unit_price"], row["item_name"].lower()),
    )

    summary = {
        "line_count": len(sorted_rows),
        "computed_subtotal": format_decimal(computed_subtotal),
        "discount": format_decimal(discount),
        "computed_total": format_decimal(computed_total),
        "receipt_total": format_decimal(receipt_total) if receipt_total is not None else None,
        "computed_pos_units": computed_pos_units,
        "items_purchased": items_purchased,
    }
    return sorted_rows, warnings, summary


def write_trip_csv(rows: List[Dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(TRIP_HEADERS)
        for row in rows:
            writer.writerow(
                [
                    row["item_name"],
                    row["product_description"],
                    format_decimal(row["unit_price"]),
                    format_decimal(row["units"]),
                    format_decimal(row["total_price"]),
                ]
            )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate receipt JSON and write a sorted trip CSV."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to trip JSON file, or '-' to read from stdin.",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Path to output trip CSV (e.g. 2026-12-05/2026-12-05.csv).",
    )
    args = parser.parse_args(argv)

    try:
        data = load_trip_data(args.input)
        rows, warnings, summary = validate_and_consolidate(data)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    write_trip_csv(rows, Path(args.output))

    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    print(json.dumps({"status": "ok", "output": args.output, "summary": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
