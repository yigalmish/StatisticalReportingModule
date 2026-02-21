# Statistical Reporting Module — Technical Design

## 1. Overview

A CLI module that parses an Apache web server log file (10K lines) and produces a
statistical report showing the percentage breakdown of requests by **Country**, **OS**,
and **Browser**.

## 2. High-Level Architecture

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Log File   │────▶│  LogParser   │────▶│  Dimensions  │────▶│   Reporter   │
│ (apache.txt)│     │  (generator) │     │  (cached     │     │  (formatted  │
│             │     │              │     │   enrichment │     │   output)    │
│             │     │  Yields:     │     │   + count)   │     │              │
│             │     │  LogEntry    │     │              │     │  Console     │
│             │     │  (Pydantic)  │     │  Country     │     │  JSON        │
│             │     │              │     │  OS          │     │  CSV         │
│             │     │              │     │  Browser     │     │              │
└─────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
                                │
                         Pipeline orchestrates
                         single-pass extraction
                         with context-managed
                         dimension lifecycle
```

**Data flow:** Raw log line → regex parse → `LogEntry` (validated Pydantic model) →
Dimension extraction (cached) → Counter aggregation → Reporter formatting → output string.

## 3. Key Abstractions

### 3.1 `LogEntry` (Pydantic `BaseModel`)

Validated, immutable data object for a single log line:

```python
class LogEntry(BaseModel):
    model_config = {"frozen": True}

    ip: str
    timestamp: str
    method: str
    path: str
    protocol: str
    status: int = Field(ge=100, le=599)
    size: int = Field(ge=0)
    referrer: str
    user_agent: str

    @field_validator("size", mode="before")
    def parse_size(cls, v): ...  # handles Apache's '-' → 0
```

**Why Pydantic over dataclass:**
- Runtime validation (status range, size coercion) catches malformed data at parse time
- `frozen=True` guarantees immutability through the pipeline
- `field_validator` provides clean, declarative coercion (e.g., `"-"` → `0`)
- Self-documenting schema with `Field(description=...)` metadata

### 3.2 `Dimension` (Abstract Base Class) — **Core Extension Point**

```python
class Dimension(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def extract(self, entry: LogEntry) -> str: ...

    def setup(self) -> None: ...     # lifecycle hook
    def teardown(self) -> None: ...  # lifecycle hook (guaranteed)
```

**Concrete implementations:**
- `CountryDimension` — GeoIP lookup with IP-level dict cache
- `OSDimension` — UA parsing with module-level `@lru_cache`
- `BrowserDimension` — shares the same cached UA parse (zero extra cost)

**Adding a new dimension** requires only:
1. Create a class extending `Dimension`
2. Register it in `main.py`'s dimension list

### 3.3 `Reporter` (Abstract Base Class)

```python
class Reporter(ABC):
    @abstractmethod
    def generate(self, results: list[DimensionResult]) -> str: ...
```

**Implementations:** `ConsoleReporter`, `JSONReporter`, `CSVReporter`.

### 3.4 `ReportPipeline` (Orchestrator)

- Uses a **context manager** to guarantee `setup()` / `teardown()` lifecycle
- **Single-pass** aggregation — iterates the entry stream exactly once
- Returns `(counters, total)` tuple — no mutable state between methods
- Optional `top_n` parameter for "Other" grouping

## 4. Performance Design

### 4.1 Caching Strategy

The two hot paths are UA parsing and GeoIP lookups. Both exhibit high repetition
in real Apache logs:

| Metric | Total | Unique | Cache Savings |
|---|---|---|---|
| User-Agent strings | 10,000 | 559 | **94.4%** of parse calls avoided |
| IP addresses | 10,000 | 1,753 | **82.5%** of GeoIP lookups avoided |

**UA cache:** Module-level `@lru_cache(maxsize=4096)` on the UA parser. Shared
across `OSDimension` and `BrowserDimension` — parsing happens once per unique UA,
both dimensions read from the same cached result.

**GeoIP cache:** Instance-level `dict[str, str]` on `CountryDimension`. Bounded
to `DEFAULT_CACHE_SIZE` (4096) with full eviction when exceeded. Chosen over
`lru_cache` because the GeoIP reader is instance-specific.

### 4.2 Streaming / Memory

- `parse_file()` returns a **generator** (`Iterator[LogEntry]`), so only one line
  is held in memory at a time.
- The pipeline consumes the generator in a single pass, making it compatible with
  arbitrarily large files.
- For 10K records, peak memory is dominated by the Counter dicts (~KBs), not the entries.

### 4.3 Scaling Beyond 10K

| Scale | Approach |
|---|---|
| 10K–100K | Current design works as-is |
| 100K–10M | Increase `DEFAULT_CACHE_SIZE`, generator streaming handles memory |
| 10M+ | Shard by IP prefix, `multiprocessing.Pool` for dimension extraction |

## 5. Extensibility Matrix

| Change Required | What to Do |
|---|---|
| Add "Device Type" dimension | Create `DeviceTypeDimension(Dimension)`, register in `main.py` |
| Add JSON output format | Already done: `JSONReporter` |
| Support NGINX logs | New parser function → same `LogEntry` output |
| Filter by date/status | Add a `filter` parameter to the pipeline |
| Add "Top N" threshold | Already supported via `--top` CLI flag |
| New GeoIP provider | Swap the backend inside `CountryDimension._resolve_ip()` |

## 6. Technology Choices

| Choice | Rationale |
|---|---|
| **Python 3.11+** | Rich parsing ecosystem, clean OOP, native type unions |
| **Pydantic v2** | Fast validation, immutable models, declarative field coercion |
| **geoip2** + GeoLite2 | Offline B-tree lookup, no rate limits, industry standard |
| **user-agents** library | Maintained, good OS/browser detection, simple API |
| **functools.lru_cache** | Zero-dependency, thread-safe caching for pure functions |
| **logging** module | Structured, level-based, production-ready (replaces print-to-stderr) |

## 7. Error Handling

- **Malformed log lines** — skipped with a `logger.warning` (capped to avoid log spam)
- **Unknown IPs** — resolved as `"Unknown"` country
- **Empty/missing UA** — resolved as `"Unknown"` for both OS and browser
- **Missing GeoIP database** — `RuntimeError` with clear setup instructions
- **Pydantic validation failure** — invalid lines rejected at parse time

## 8. Project Structure

```
apache-log-reporter/
├── DESIGN.md              # This document
├── README.md              # Setup & usage instructions
├── requirements.txt
├── data/
│   ├── apache_log.txt     # Input log file (user-provided)
│   └── GeoLite2-Country.mmdb  # Optional MaxMind DB
├── src/
│   ├── __init__.py
│   ├── constants.py       # All magic strings and config values
│   ├── models.py          # Pydantic models (LogEntry, DimensionResult)
│   ├── parser.py          # Apache log parser (generator-based)
│   ├── dimensions.py      # Dimension ABC + cached implementations
│   ├── reporters.py       # Reporter ABC + Console/JSON/CSV
│   ├── pipeline.py        # ReportPipeline orchestrator
│   └── main.py            # CLI entry point
└── tests/
    └── test_parser.py     # 24 unit tests
```
