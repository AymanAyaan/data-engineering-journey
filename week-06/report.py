#!/usr/bin/env python3
"""
Module 6 assignment — Config-driven sales reporting CLI.

Supports CLI arguments, YAML configuration, .env secrets, layered precedence,
multiple output formats (table, json, csv), and scheduler-friendly exit codes.
"""

import argparse
import csv
import io
import json
import logging
import os
import sys
from datetime import date

import dotenv
import yaml

VERSION = "0.1.0"

DEFAULTS = {
    "source": "week-06/data/sales_week3.csv",
    "top": 5,
    "by": "revenue",
    "group": "item",
}

COLUMNS = [
    "order_id", "order_date", "customer_name", "item_name",
    "quantity", "amount", "payment", "status"
]

GROUP_COLUMN = {
    "item": "item_name",
    "customer": "customer_name",
    "payment": "payment",
}

VALID_BY = {"revenue", "quantity"}
VALID_GROUP = {"item", "customer", "payment"}

log = logging.getLogger("report")


class BadRecordError(Exception):
    """This row cannot be used."""


def setup_logging(level_name):
    log.setLevel(logging.DEBUG)
    log.handlers.clear()
    to_screen = logging.StreamHandler()
    to_screen.setLevel(getattr(logging, level_name))
    to_screen.setFormatter(logging.Formatter("   %(levelname)-8s %(message)s"))
    log.addHandler(to_screen)


def parse_row(row):
    """Validate and clean a single CSV row."""
    if len(row) != len(COLUMNS):
        raise BadRecordError(f"expected {len(COLUMNS)} fields, got {len(row)}")

    rec = {}
    for name, value in zip(COLUMNS, row):
        rec[name] = value.strip()

    if not rec["order_id"]:
        raise BadRecordError("order_id is empty")

    try:
        date.fromisoformat(rec["order_date"])
    except ValueError as err:
        raise BadRecordError(f"bad date: {rec['order_date']!r}") from err

    try:
        rec["quantity"] = int(rec["quantity"])
    except ValueError as err:
        raise BadRecordError(
            f"quantity is not a number: {rec['quantity']!r}") from err

    if rec["quantity"] <= 0:
        raise BadRecordError(f"quantity is zero or negative: {rec['quantity']}")

    try:
        rec["amount"] = float(rec["amount"])
    except ValueError as err:
        raise BadRecordError(f"amount is not a number: {rec['amount']!r}") from err

    return rec


def read_rows(path, include_cancelled=False):
    """Read CSV rows, dropping invalid rows and optionally filtering cancelled orders."""
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))

    kept = []
    dropped = 0
    cancelled = 0

    for offset, row in enumerate(rows[1:]):
        line_no = offset + 2
        try:
            rec = parse_row(row)
        except BadRecordError as err:
            dropped += 1
            log.error("line %d dropped — %s", line_no, err)
            continue

        if rec["status"].lower() != "delivered":
            cancelled += 1
            if not include_cancelled:
                continue

        kept.append(rec)

    return kept, dropped, cancelled


def rank(records, group, by, top):
    """Group records and return top N sorted (name, value) tuples."""
    col = GROUP_COLUMN[group]
    metric = "amount" if by == "revenue" else "quantity"

    totals = {}
    for rec in records:
        key = rec[col]
        totals[key] = totals.get(key, 0) + rec[metric]

    pairs = []
    for key in totals:
        val = round(totals[key], 2) if by == "revenue" else int(totals[key])
        pairs.append((key, val))

    pairs.sort(key=lambda pair: (-pair[1], pair[0]))
    return pairs[:top]


def as_table(pairs, group, by):
    lines = [f"{'rank':>4}  {group:<22}{by:>9}"]
    for index, pair in enumerate(pairs, start=1):
        name, value = pair
        cell = f"{value:>9.2f}" if by == "revenue" else f"{value:>9d}"
        lines.append(f"{index:>4}  {name:<22}{cell}")
    return "\n".join(lines)


def as_json(pairs, group, by):
    data = [
        {"rank": idx, group: name, by: value}
        for idx, (name, value) in enumerate(pairs, start=1)
    ]
    return json.dumps(data, ensure_ascii=False, indent=2)


def as_csv(pairs, group, by):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["rank", group, by])
    for idx, (name, value) in enumerate(pairs, start=1):
        formatted = f"{value:.2f}" if by == "revenue" else str(value)
        writer.writerow([idx, name, formatted])
    return buf.getvalue().rstrip("\n")


RENDER = {
    "table": as_table,
    "json": as_json,
    "csv": as_csv,
}


def mask(secret):
    """Mask an API key for safe display."""
    if not secret:
        return "(not set)"
    if len(secret) <= 11:
        return "*" * len(secret)
    return f"{secret[:7]}...{secret[-4:]}"


def load_env(path):
    """Load environment variables from a .env file if it exists."""
    if os.path.exists(path):
        dotenv.load_dotenv(path, override=False)


def load_yaml(path):
    """Safely load known configuration keys from a YAML file."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    if not isinstance(raw, dict):
        return {}
    return {k: raw[k] for k in DEFAULTS if k in raw and raw[k] is not None}


def resolve_settings(args):
    """Merge settings across 4 layers: defaults < config.yaml < env < CLI flags."""
    settings = dict(DEFAULTS)
    origin = {k: "default" for k in DEFAULTS}

    # Layer 2: config.yaml
    yaml_cfg = load_yaml(args.config)
    for k, v in yaml_cfg.items():
        settings[k] = v
        origin[k] = f"config.yaml ({args.config})"

    # Layer 3: environment variables
    env_map = {
        "source": "REPORT_SOURCE",
        "top": "REPORT_TOP",
        "by": "REPORT_BY",
        "group": "REPORT_GROUP",
    }
    for k, env_var in env_map.items():
        if env_var in os.environ and os.environ[env_var].strip() != "":
            settings[k] = os.environ[env_var].strip()
            origin[k] = f"env ({env_var})"

    # Layer 4: CLI flags (only when explicitly provided)
    cli_map = {
        "source": args.source,
        "top": args.top,
        "by": args.by,
        "group": args.group,
    }
    for k, v in cli_map.items():
        if v is not None:
            settings[k] = v
            origin[k] = "command line"

    # Normalize & validate merged settings
    try:
        settings["top"] = int(settings["top"])
    except (ValueError, TypeError):
        print(f"invalid --top value: {settings['top']!r}", file=sys.stderr)
        return None, None

    if settings["top"] < 1:
        print(f"--top must be >= 1, got {settings['top']}", file=sys.stderr)
        return None, None

    if settings["by"] not in VALID_BY:
        print(f"invalid --by value: {settings['by']!r}", file=sys.stderr)
        return None, None

    if settings["group"] not in VALID_GROUP:
        print(f"invalid --group value: {settings['group']!r}", file=sys.stderr)
        return None, None

    for k in DEFAULTS:
        log.debug("setting %-8s = %-32r (from %s)", k, settings[k], origin[k])

    return settings, origin


def build_parser():
    parser = argparse.ArgumentParser(
        prog="report.py",
        description="Rank ThelaGari sales by revenue or quantity.",
    )
    parser.add_argument("--source", metavar="CSV", default=None,
                        help="path to input sales CSV file")
    parser.add_argument("--top", metavar="N", type=int, default=None,
                        help="number of top rows to display (must be >= 1)")
    parser.add_argument("--by", choices=["revenue", "quantity"], default=None,
                        help="metric to rank by: revenue or quantity")
    parser.add_argument("--group", choices=["item", "customer", "payment"], default=None,
                        help="dimension to group by: item, customer, or payment")
    parser.add_argument("--include-cancelled", action="store_true",
                        help="include cancelled orders in totals")
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table",
                        help="output format (default: table)")
    parser.add_argument("--out", metavar="FILE", default=None,
                        help="write formatted output to FILE instead of stdout")
    parser.add_argument("--config", metavar="YAML", default="week-06/config.yaml",
                        help="path to YAML config file (default: week-06/config.yaml)")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        default="WARNING", help="logging verbosity on screen")
    parser.add_argument("--version", action="version",
                        version="ThelaGari report " + VERSION)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    setup_logging(args.log_level)

    # Load .env from week-06/.env (or alongside config)
    env_path = os.path.join(os.path.dirname(args.config) or ".", ".env")
    load_env(env_path)
    api_key = os.environ.get("THELAGARI_API_KEY")
    log.debug("API key: %s", mask(api_key))

    settings, _ = resolve_settings(args)
    if settings is None:
        return 2

    if not os.path.exists(settings["source"]):
        print("source file not found: " + settings["source"], file=sys.stderr)
        return 2

    records, dropped, cancelled = read_rows(
        settings["source"],
        include_cancelled=args.include_cancelled,
    )
    pairs = rank(records, settings["group"], settings["by"], settings["top"])
    text = RENDER[args.format](pairs, settings["group"], settings["by"])
    total = round(sum(rec["amount"] for rec in records), 2)

    if args.out:
        out_dir = os.path.dirname(args.out)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="") as fh:
            fh.write(text + "\n")
    else:
        print(text)

    print(f"API key: {mask(api_key)}")
    print(f"{len(records)} rows counted · {dropped} dropped · "
          f"{cancelled} cancelled · total BDT {total:.2f}")

    return 1 if dropped > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
