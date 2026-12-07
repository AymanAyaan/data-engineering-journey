# Module 5 Assignment: Robust Pipeline and ETL Classes

## Completed Levels
Completed all 3 levels:
- **Level 1 (`robust_report.py`)**: Exception hierarchy, dual-handler logging (`pipeline.log` + console), row validation, and rejected CSV export.
- **Level 2 (`etl_classes.py`)**: Refactored into `Extractor`, `Transformer`, and `Loader` ABCs with a composed `Pipeline`.
- **Level 3 (`etl_classes.py`)**: Added `FlakyCsvExtractor`, `RetryingExtractor` with exponential backoff, and `JsonLoader`.

## Design Question: Why is `RetryingExtractor` both an `Extractor` and wrapping an `Extractor`?
Because `RetryingExtractor` inherits from `Extractor` (is-a relationship), `Pipeline` treats it just like any normal extractor without knowing retries are happening behind the scenes. Because it wraps an inner `Extractor` (has-a composition), retry logic is written once and can wrap *any* future extractor—such as an `ApiExtractor` or `DatabaseExtractor`—without modifying `Pipeline`, `WeekTransformer`, or any loaders.
