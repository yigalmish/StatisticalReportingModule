# Apache Log Statistical Reporter

A modular tool that reads Apache web server log files and produces statistical reports showing the percentage breakdown by **Country**, **OS**, and **Browser**.

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Download Required Data Files

**Apache Log File** (place in `data/`):
- Download from: https://www.dropbox.com/s/xs47xk59p7mgkbz/apache_log.txt?dl=0

**GeoLite2-Country Database** (place in `data/`):
- Sign up at: https://www.maxmind.com/en/geolite2/signup
- Download the **GeoLite2 Country** database (`.mmdb` format)

### 3. Run

```bash
# Default console output (uses embedded GeoIP DB)
python -m src.main --log data/apache_log.txt

# With custom MaxMind DB (higher accuracy)
python -m src.main --log data/apache_log.txt --geoip data/GeoLite2-Country.mmdb

# JSON output
python -m src.main --log data/apache_log.txt --format json

# Show only top 10 per dimension
python -m src.main --log data/apache_log.txt --top 10
```

### 4. Run Tests

```bash
pytest tests/ -v
```

## Project Structure

```
├── DESIGN.md              # Technical design document
├── README.md              # This file
├── requirements.txt
├── data/
│   ├── apache_log.txt     # (user-provided)
│   └── GeoLite2-Country.mmdb  # (user-provided)
├── src/
│   ├── main.py            # CLI entry point
│   ├── models.py          # LogEntry dataclass
│   ├── parser.py          # Apache log parser
│   ├── dimensions.py      # Dimension ABC + Country/OS/Browser
│   ├── reporters.py       # Reporter ABC + Console/JSON/CSV
│   └── pipeline.py        # ReportPipeline orchestrator
└── tests/
    └── test_parser.py     # Unit tests
```

## Extending

**Add a new dimension** (e.g., Device Type):

```python
class DeviceTypeDimension(Dimension):
    @property
    def name(self) -> str:
        return "Device Type"

    def extract(self, entry: LogEntry) -> str:
        ua = parse_ua(entry.user_agent)
        if ua.is_mobile: return "Mobile"
        if ua.is_tablet: return "Tablet"
        if ua.is_pc: return "Desktop"
        return "Other"
```

Then add it to the dimensions list in `main.py`.

**Add a new output format**: Subclass `Reporter` and implement `generate()`.
