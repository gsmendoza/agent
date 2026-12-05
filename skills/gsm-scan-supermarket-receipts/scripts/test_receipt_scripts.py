#!/usr/bin/env python3
"""Unit tests for supermarket receipt processing and pivot-table scripts."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import process_receipt
import receipt_common
import update_pivot


class ReceiptCommonTests(unittest.TestCase):
    def test_format_decimal_clean(self) -> None:
        self.assertEqual(receipt_common.format_decimal(Decimal("10.00")), "10")
        self.assertEqual(receipt_common.format_decimal(Decimal("100")), "100")
        self.assertEqual(receipt_common.format_decimal(Decimal("36.50")), "36.5")
        self.assertEqual(receipt_common.format_decimal(Decimal("36.75")), "36.75")
        self.assertEqual(receipt_common.format_decimal(Decimal("0.095")), "0.095")
        self.assertEqual(receipt_common.format_decimal(Decimal("0.00")), "0")

    def test_validate_date_str(self) -> None:
        self.assertEqual(receipt_common.validate_date_str("2026-12-05"), "2026-12-05")
        with self.assertRaises(ValueError):
            receipt_common.validate_date_str("2026-12")
        with self.assertRaises(ValueError):
            receipt_common.validate_date_str("12/05/2026")


class ProcessReceiptTests(unittest.TestCase):
    def test_valid_consolidation_sorting_and_weighted_item(self) -> None:
        data = {
            "date": "2026-12-05",
            "receipt_total": 182.66,
            "discount": 0,
            "items_purchased": 4,
            "items": [
                {
                    "item_name": "Yakult 5s",
                    "product_description": "Yakult 5s",
                    "unit_price": 50,
                    "units": 1,
                    "total_price": 50,
                },
                {
                    "item_name": "NVW Carrots",
                    "product_description": "Carrots",
                    "unit_price": 98,
                    "units": 0.17,
                    "total_price": 16.66,
                },
                {
                    "item_name": "EcoBag 10",
                    "product_description": "EcoBag 10",
                    "unit_price": 10,
                    "units": 1,
                    "total_price": 10,
                },
                {
                    "item_name": "Yakult 5s",
                    "product_description": "Yakult 5s",
                    "unit_price": 50,
                    "units": 1,
                    "total_price": 50,
                },
                {
                    "item_name": "Alpha Item",
                    "product_description": "Alpha",
                    "unit_price": 56,
                    "units": 1,
                    "total_price": 56,
                },
            ],
        }
        # Recompute expected: 50 + 16.66 + 10 + 50 + 56 = 182.66; units: 1 + 1(weighted) + 1 + 1 + 1 = 5
        data["items_purchased"] = 5
        rows, warnings, summary = process_receipt.validate_and_consolidate(data)
        self.assertEqual(warnings, [])
        self.assertEqual(summary["computed_total"], "182.66")
        self.assertEqual(summary["computed_pos_units"], 5)
        self.assertEqual([r["item_name"] for r in rows], ["EcoBag 10", "Yakult 5s", "Alpha Item", "NVW Carrots"])
        yakult = [r for r in rows if r["item_name"] == "Yakult 5s"][0]
        self.assertEqual(yakult["units"], Decimal("2"))
        self.assertEqual(yakult["total_price"], Decimal("100"))

    def test_line_math_mismatch_raises(self) -> None:
        data = {
            "date": "2026-12-05",
            "receipt_total": 100,
            "items": [
                {
                    "item_name": "Bad Item",
                    "product_description": "Bad Item",
                    "unit_price": 25,
                    "units": 2,
                    "total_price": 100,
                }
            ],
        }
        with self.assertRaises(ValueError):
            process_receipt.validate_and_consolidate(data)

    def test_receipt_total_mismatch_raises(self) -> None:
        data = {
            "date": "2026-12-05",
            "receipt_total": 60,
            "discount": 5,
            "items": [
                {
                    "item_name": "Good Item",
                    "product_description": "Good Item",
                    "unit_price": 25,
                    "units": 2,
                    "total_price": 50,
                }
            ],
        }
        with self.assertRaises(ValueError):
            process_receipt.validate_and_consolidate(data)


class UpdatePivotTests(unittest.TestCase):
    def test_merge_rename_chronological_and_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pivot_csv = tmp / "purchases-groceries-supermarket.csv"
            pivot_csv.write_text(
                ",,2026-10-04\n"
                "Item Name,Product Description,Unit price (PHP)\n"
                "SMN NatVinegar1L,SM Bonus Natural Vinegar 1L,37.5\n"
                "TVO PremBrown600,TVO PremBrown600,78\n"
                "WhiskasTuna 1.2kg,Whiskas Tuna Cat Food 1.2kg,289\n",
                encoding="utf-8",
            )

            trip_csv = tmp / "2026-12-05.csv"
            trip_csv.write_text(
                "Item Name,Product Description,Unit price (PHP),Number of units,Total Price (PHP)\n"
                "SMB NatVinegar1L,SM Bonus Natural Vinegar 1L,37.5,2,75\n"
                "TVB PremBrown600,TVB PremBrown600,78,2,156\n"
                "WhiskasTuna 1.2kg,Whiskas Tuna Cat Food 1.2kg,295,1,295\n"
                "Aaa New Item,New Item Description,15,1,15\n",
                encoding="utf-8",
            )

            rename_json = tmp / "trip.json"
            rename_json.write_text(
                json.dumps(
                    {
                        "rename_map": {
                            "SMN NatVinegar1L": "SMB NatVinegar1L",
                            "TVO PremBrown600": "TVB PremBrown600",
                        }
                    }
                ),
                encoding="utf-8",
            )

            rc = update_pivot.main(
                [
                    "--trip-csv",
                    str(trip_csv),
                    "--pivot-csv",
                    str(pivot_csv),
                    "--rename-json",
                    str(rename_json),
                ]
            )
            self.assertEqual(rc, 0)

            with open(pivot_csv, "r", encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle))

            self.assertEqual(rows[0], ["", "", "2026-10-04", "2026-12-05"])
            self.assertEqual(
                rows[1],
                ["Item Name", "Product Description", "Unit price (PHP)", "Unit price (PHP)"],
            )
            self.assertEqual(
                rows[2:],
                [
                    ["Aaa New Item", "New Item Description", "", "15"],
                    ["SMB NatVinegar1L", "SM Bonus Natural Vinegar 1L", "37.5", "37.5"],
                    ["TVB PremBrown600", "TVB PremBrown600", "78", "78"],
                    ["WhiskasTuna 1.2kg", "Whiskas Tuna Cat Food 1.2kg", "289", "295"],
                ],
            )

            # Re-running the same date must be idempotent (no duplicate column).
            rc2 = update_pivot.main(
                ["--trip-csv", str(trip_csv), "--pivot-csv", str(pivot_csv)]
            )
            self.assertEqual(rc2, 0)
            with open(pivot_csv, "r", encoding="utf-8", newline="") as handle:
                rows_after = list(csv.reader(handle))
            self.assertEqual(rows_after, rows)

    def test_lock_file_blocks_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pivot_csv = tmp / "purchases-groceries-supermarket.csv"
            pivot_csv.write_text(
                ",,2026-10-04\nItem Name,Product Description,Unit price (PHP)\n",
                encoding="utf-8",
            )
            lock_file = tmp / ".~lock.purchases-groceries-supermarket.csv#"
            lock_file.write_text("lock", encoding="utf-8")

            trip_csv = tmp / "2026-12-05.csv"
            trip_csv.write_text(
                "Item Name,Product Description,Unit price (PHP),Number of units,Total Price (PHP)\n"
                "EcoBag 10,EcoBag 10,10,1,10\n",
                encoding="utf-8",
            )

            rc = update_pivot.main(
                ["--trip-csv", str(trip_csv), "--pivot-csv", str(pivot_csv)]
            )
            self.assertEqual(rc, 1)

            rc_forced = update_pivot.main(
                ["--trip-csv", str(trip_csv), "--pivot-csv", str(pivot_csv), "--force"]
            )
            self.assertEqual(rc_forced, 0)


if __name__ == "__main__":
    unittest.main()
