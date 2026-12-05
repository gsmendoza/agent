#!/usr/bin/env python3
"""Shared utilities for supermarket receipt processing scripts."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any


def parse_decimal(value: Any, field_name: str = "value") -> Decimal:
    """Parse a numeric or string value into an exact Decimal."""
    if isinstance(value, Decimal):
        return value
    text = str(value).strip().replace(",", "")
    if not text:
        raise ValueError(f"Empty decimal value for {field_name}")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal for {field_name}: {value!r}") from exc


def format_decimal(value: Decimal) -> str:
    """Format a Decimal without scientific notation or unnecessary trailing zeros."""
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def validate_date_str(date_str: str) -> str:
    """Validate that date_str uses YYYY-MM-DD format."""
    cleaned = date_str.strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(
            f"Expected date in YYYY-MM-DD format, got: {date_str!r}"
        ) from exc
    return cleaned
