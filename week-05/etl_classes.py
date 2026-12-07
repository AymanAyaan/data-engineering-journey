#!/usr/bin/env python3
"""
Module 5 Assignment - Levels 2 & 3: Object-Oriented ETL Pipeline with Retries
Rebuilds the pipeline using ABCs, inheritance, composition, and exponential backoff.
"""

import csv
import json
import os
import time
from abc import ABC, abstractmethod

from robust_report import (
    BadRecordError,
    COLUMNS,
    OUTDIR,
    PATH,
    log,
    parse_row,
    print_summary,
)


# ========== Abstract Base Classes ==========
class Extractor(ABC):
    """Abstract base class for data extractors."""

    def __init__(self, source):
        self.source = source
        self.rows_read = 0

    @abstractmethod
    def extract(self):
        """Return a list of (line_no, row) pairs."""


class Transformer(ABC):
    """Abstract base class for record transformers."""

    def __init__(self):
        self.rejected = []

    @abstractmethod
    def transform(self, raw_rows):
        """Validate and transform raw rows into clean records."""


class Loader(ABC):
    """Abstract base class for output loaders."""

    def __init__(self, target):
        self.target = target
        self.rows_written = 0

    @abstractmethod
    def load(self, records):
        """Write records to target destination."""


# ========== Level 2 Concrete Classes ==========
class CsvExtractor(Extractor):
    """Extracts rows from a CSV file with 1-based file line numbers."""

    def extract(self):
        with open(self.source, encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        data_rows = rows[1:]
        self.rows_read = len(data_rows)
        return list(enumerate(data_rows, start=2))


class WeekTransformer(Transformer):
    """Validates week 3 sales records using Level 1 rules."""

    def __init__(self):
        super().__init__()
        self.seen_ids = set()

    def transform(self, raw_rows):
        records = []
        for line_no, row in raw_rows:
            try:
                rec = parse_row(row, self.seen_ids)
            except BadRecordError as err:
                err_type = type(err).__name__
                reason = str(err)
                self.rejected.append((line_no, err_type, reason))
                log.error("Line %d rejected - %s: %s", line_no, err_type, reason)
            else:
                records.append(rec)
                self.seen_ids.add(rec["order_id"])
                log.debug("Line %d accepted: %s", line_no, rec["order_id"])
        return records


class CsvLoader(Loader):
    """Writes clean record dictionaries to a CSV file."""

    def load(self, records):
        os.makedirs(os.path.dirname(self.target), exist_ok=True)
        with open(self.target, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(records)
        self.rows_written = len(records)
        print(f"  CsvLoader    {self.rows_written:>3} rows -> {self.target}")


class RejectLoader(Loader):
    """Writes rejected row tuples (line_no, error_type, reason) to CSV."""

    def load(self, rejected):
        os.makedirs(os.path.dirname(self.target), exist_ok=True)
        with open(self.target, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["line_no", "error_type", "reason"])
            writer.writerows(rejected)
        self.rows_written = len(rejected)
        print(f"  RejectLoader {self.rows_written:>3} rows -> {self.target}")


class Pipeline:
    """Composed ETL pipeline connecting extractor, transformer, and loaders."""

    def __init__(self, extractor, transformer, loaders, reject_loader):
        self.extractor = extractor
        self.transformer = transformer
        self.loaders = loaders
        self.reject_loader = reject_loader

    def run(self):
        raw_rows = self.extractor.extract()
        records = self.transformer.transform(raw_rows)
        for loader in self.loaders:
            loader.load(records)
        self.reject_loader.load(self.transformer.rejected)
        return records


# ========== Level 3 Extensions ==========
class TransientError(Exception):
    """Temporary error that may succeed if retried."""


class FlakyCsvExtractor(CsvExtractor):
    """Simulates a flaky source that fails twice before succeeding."""

    def __init__(self, source):
        super().__init__(source)
        self.attempts = 0

    def extract(self):
        self.attempts += 1
        if self.attempts <= 2:
            raise TransientError("network drive not available")
        return super().extract()


class RetryingExtractor(Extractor):
    """Decorator extractor that retries an inner extractor with exponential backoff."""

    def __init__(self, inner, max_tries=4, base_delay=0.1):
        super().__init__(inner.source)
        self.inner = inner
        self.max_tries = max_tries
        self.base_delay = base_delay
        self.attempts_used = 0

    def extract(self):
        for attempt in range(1, self.max_tries + 1):
            self.attempts_used = attempt
            try:
                rows = self.inner.extract()
                self.rows_read = self.inner.rows_read
                return rows
            except TransientError as err:
                if attempt == self.max_tries:
                    log.error("Attempt %d failed (%s) - giving up", attempt, err)
                    raise
                delay = self.base_delay * (2 ** (attempt - 1))
                log.warning("Attempt %d failed (%s) - retrying in %.1f s", attempt, err, delay)
                time.sleep(delay)


class JsonLoader(Loader):
    """Writes clean record dictionaries to a JSON file."""

    def load(self, records):
        os.makedirs(os.path.dirname(self.target), exist_ok=True)
        with open(self.target, "w", encoding="utf-8") as fh:
            json.dump(records, fh, ensure_ascii=False, indent=2)
        self.rows_written = len(records)
        print(f"  JsonLoader   {self.rows_written:>3} rows -> {self.target}")


# ========== Runners ==========
def level_2():
    extractor = CsvExtractor(PATH)
    transformer = WeekTransformer()
    clean_csv = os.path.join(OUTDIR, "orders_week3_clean.csv")
    reject_csv = os.path.join(OUTDIR, "rejected.csv")

    pipeline = Pipeline(
        extractor=extractor,
        transformer=transformer,
        loaders=[CsvLoader(clean_csv)],
        reject_loader=RejectLoader(reject_csv),
    )
    records = pipeline.run()
    print_summary(
        "Level 2 - same job, built from classes",
        extractor.rows_read,
        records,
        transformer.rejected,
    )


def level_3():
    flaky = FlakyCsvExtractor(PATH)
    retrying = RetryingExtractor(flaky, max_tries=4, base_delay=0.1)
    transformer = WeekTransformer()

    clean_csv = os.path.join(OUTDIR, "orders_week3_clean.csv")
    clean_json = os.path.join(OUTDIR, "orders_week3_clean.json")
    reject_csv = os.path.join(OUTDIR, "rejected.csv")

    pipeline = Pipeline(
        extractor=retrying,
        transformer=transformer,
        loaders=[CsvLoader(clean_csv), JsonLoader(clean_json)],
        reject_loader=RejectLoader(reject_csv),
    )
    records = pipeline.run()
    print(
        f"  Level 3: {retrying.rows_read} rows read after "
        f"{retrying.attempts_used} attempts, {len(records)} good rows"
    )


if __name__ == "__main__":
    level_2()
    print()
    level_3()
