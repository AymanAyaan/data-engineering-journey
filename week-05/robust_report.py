#!/usr/bin/env python3
"""
Module 5 Assignment - Level 1: Robust Sales Report
Survives broken CSV rows using custom exceptions and dual-handler logging.
"""

import csv
import logging
import os
from datetime import date

PATH = os.path.join("week-05", "sales_week3_dirty.csv")
OUTDIR = os.path.join("week-05", "output")

COLUMNS = [
    "order_id", "order_date", "customer_name", "item_name",
    "quantity", "amount", "payment", "status"
]
PAYMENTS = {"bkash", "nagad", "rocket", "card", "cash on delivery"}


# ========== Exceptions ==========
class BadRecordError(Exception):
    """Base exception for an invalid sales record."""


class MissingFieldError(BadRecordError):
    """Raised when columns are missing/extra or required fields are blank."""


class BadValueError(BadRecordError):
    """Raised when a field has an invalid date, number, or category."""


class DuplicateOrderError(BadRecordError):
    """Raised when an order_id has already been processed."""


# ========== Logging ==========
def setup_logging():
    """Configure logger: DEBUG to file, WARNING to console."""
    os.makedirs(OUTDIR, exist_ok=True)
    logger = logging.getLogger("thelagari.level1")
    logger.setLevel(logging.DEBUG)

    if not logger.handlers:
        # File handler: logs everything (DEBUG+)
        fh = logging.FileHandler(os.path.join(OUTDIR, "pipeline.log"), mode="w", encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s %(message)s"))
        logger.addHandler(fh)

        # Console handler: prints WARNING+
        ch = logging.StreamHandler()
        ch.setLevel(logging.WARNING)
        ch.setFormatter(logging.Formatter("   %(levelname)-8s %(message)s"))
        logger.addHandler(ch)

    return logger


log = setup_logging()


# ========== Validation & Parsing ==========
def parse_row(row, seen_ids):
    """Validate a raw CSV row and return a cleaned dictionary."""
    # 1. Exactly 8 columns
    if len(row) != 8:
        raise MissingFieldError(f"expected 8 columns, got {len(row)}")

    order_id = row[0].strip().upper()
    order_date = row[1].strip()
    customer_name = " ".join(row[2].strip().title().split())
    item_name = row[3].strip()
    qty_raw = row[4].strip()
    amt_raw = row[5].replace("৳", "").replace(",", "").strip()
    payment = row[6].strip().lower()
    status = row[7].strip().lower()

    # 2. order_id is not empty
    if not order_id:
        raise MissingFieldError("order_id is empty")

    # 3. customer_name is not empty
    if not customer_name:
        raise MissingFieldError("customer_name is empty")

    # 4. order_id not already seen
    if order_id in seen_ids:
        raise DuplicateOrderError(f"order_id {order_id} appears twice")

    # 5. order_date is a real YYYY-MM-DD date
    try:
        date.fromisoformat(order_date)
    except ValueError:
        raise BadValueError(f"bad date: '{order_date}'")

    # 6. quantity is a whole number > 0
    try:
        quantity = int(qty_raw)
    except ValueError:
        raise BadValueError(f"quantity is not a whole number: '{qty_raw}'")
    if quantity <= 0:
        raise BadValueError(f"quantity is zero or negative: {quantity}")

    # 7. amount is a number
    if not amt_raw:
        raise BadValueError(f"amount is not a number: '{amt_raw}'")
    try:
        amount = float(amt_raw)
    except ValueError:
        raise BadValueError(f"amount is not a number: '{amt_raw}'")

    # 8. payment in allowed set
    if payment not in PAYMENTS:
        raise BadValueError(f"unknown payment method: '{payment}'")

    return {
        "order_id": order_id,
        "order_date": order_date,
        "customer_name": customer_name,
        "item_name": item_name,
        "quantity": quantity,
        "amount": amount,
        "payment": payment,
        "status": status,
    }


def print_summary(title, total_rows, records, rejected):
    """Print formatted summary matching expected assignment output."""
    cancelled_count = sum(1 for r in records if r["status"] == "cancelled")
    totals = {}
    for rec in records:
        if rec["status"] != "cancelled":
            pay = rec["payment"]
            totals[pay] = totals.get(pay, 0.0) + rec["amount"]

    grand = round(sum(totals.values()), 2)
    fail_rate = (len(rejected) / total_rows * 100) if total_rows else 0.0

    print("=" * 60)
    print(f"  {title}")
    print("=" * 60)
    print(f"  Total rows     : {total_rows}")
    print(f"  Good rows      : {len(records)}  (of which cancelled: {cancelled_count})")
    print(f"  Rejected rows  : {len(rejected)}")
    print(f"  Sales amount   : Tk {grand:.2f}   (cancelled not counted)")
    print()
    print("  Rejected")
    for line_no, err_type, reason in rejected:
        print(f"    line {line_no:>3}  {err_type:<20} {reason}")
    print()
    print("  Sales by payment")
    for pay in sorted(totals):
        print(f"    {pay:<18} Tk {totals[pay]:.2f}")
    print()
    status_note = " -> ABOVE LIMIT - check before publishing" if fail_rate > 5.0 else ""
    print(f"  Failure rate   : {fail_rate:.1f}%  (limit 5%){status_note}")
    print("=" * 60)


def main():
    log.info("Starting Level 1 pipeline on %s", PATH)
    with open(PATH, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    data_rows = rows[1:]

    records = []
    rejected = []
    seen_ids = set()

    for line_no, row in enumerate(data_rows, start=2):
        try:
            rec = parse_row(row, seen_ids)
        except BadRecordError as err:
            err_type = type(err).__name__
            reason = str(err)
            rejected.append((line_no, err_type, reason))
            log.error("Line %d rejected - %s: %s", line_no, err_type, reason)
        else:
            records.append(rec)
            seen_ids.add(rec["order_id"])
            log.debug("Line %d accepted: %s", line_no, rec["order_id"])

    # Write rejected rows
    reject_path = os.path.join(OUTDIR, "rejected.csv")
    with open(reject_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["line_no", "error_type", "reason"])
        writer.writerows(rejected)

    print_summary("Level 1 - ThelaGari week 3", len(data_rows), records, rejected)


if __name__ == "__main__":
    main()
