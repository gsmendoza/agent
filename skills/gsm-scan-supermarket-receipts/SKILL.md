---
name: gsm-scan-supermarket-receipts
description: Scan supermarket receipt photos in a yyyy-mm-dd folder, save the validated trip CSV, and merge unit prices into purchases-groceries-supermarket.csv.
user_invocable: true
---

# GSM > Scan Supermarket Receipts

## Description

- Scan supermarket receipt photos in a `yyyy-mm-dd` folder, save the validated trip CSV, and merge unit prices into `purchases-groceries-supermarket.csv`.

## Input

- A `yyyy-mm-dd` folder containing receipt photos (e.g., `/home/gsmendoza/records/purchases-groceries-supermarket/2026-12-05`).
- The parent folder's `purchases-groceries-supermarket.csv` pivot table (default: `../purchases-groceries-supermarket.csv`).

## Instructions

- Read the existing `purchases-groceries-supermarket.csv` first to load known `Item Name` and `Product Description` pairs.
  - Why: Reusing existing keys and descriptions keeps recurring products on a single row across dates and exposes earlier OCR typos.

- Read all receipt images in the `yyyy-mm-dd` folder in filename order and transcribe every line item into a temporary JSON file:
  - Schema:
    - `date`: folder date (`YYYY-MM-DD`)
    - `receipt_total`: receipt `Total` amount
    - `discount`: receipt `Discount` amount (default `0`)
    - `items_purchased`: receipt `ITEMS PURCHASED` count (if printed)
    - `items`: list of `{item_name, product_description, unit_price, units, total_price}`
    - `rename_map`: optional `{old_item_name: corrected_item_name}` for fixing clear OCR typos in existing pivot rows

  - Strip tax prefixes such as `(V)` or `(V)+` from `item_name`.

  - Match each transcribed item against the existing catalog (exact and fuzzy match):
    - Reuse the existing `Product Description` when an item matches a known product.
    - If a new receipt shows an obvious OCR typo in an existing pivot `Item Name` (e.g., `SMN NatVinegar1L` vs `SMB NatVinegar1L`), use the accurate `Item Name` and add an entry to `rename_map` so historical prices merge cleanly.
    - For new items, expand abbreviated names into a readable `Product Description` when clear; otherwise fall back to `item_name`.

- Validate the transcription and generate `<folder>/<yyyy-mm-dd>.csv` using `scripts/process_receipt.py`:
  - Command: `python3 /home/gsmendoza/repos/gsmendoza/agent/skills/gsm-scan-supermarket-receipts/scripts/process_receipt.py --input <trip.json> --output <folder>/<yyyy-mm-dd>.csv`
  - If validation fails or warns on total/unit mismatches, re-inspect the receipt photos and fix the JSON until reconciled.

- Merge the trip CSV into `purchases-groceries-supermarket.csv` using `scripts/update_pivot.py`:
  - Command: `python3 /home/gsmendoza/repos/gsmendoza/agent/skills/gsm-scan-supermarket-receipts/scripts/update_pivot.py --trip-csv <folder>/<yyyy-mm-dd>.csv --pivot-csv <parent>/purchases-groceries-supermarket.csv --rename-json <trip.json>`
  - If a LibreOffice lock file is detected, stop and ask the user to close the spreadsheet before re-running.

- Remove the temporary JSON file after both CSVs are written.

## Output

- Links to the generated `<yyyy-mm-dd>.csv` and updated `purchases-groceries-supermarket.csv`.

- A concise reconciliation summary:
  - Line count, computed total vs receipt total, and unit count vs `ITEMS PURCHASED`
  - Matched existing items, newly added items, and any `rename_map` typo fixes applied
