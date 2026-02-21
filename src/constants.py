"""Centralized constants for the reporting module.

All magic strings, default values, and configuration constants live here.
This prevents scattered literals and makes changes trivial.
"""

# ---------------------------------------------------------------------------
# Fallback / sentinel values
# ---------------------------------------------------------------------------
UNKNOWN: str = "Unknown"
OTHER: str = "Other"
NO_DATA_MESSAGE: str = "No log entries found.\n"

# ---------------------------------------------------------------------------
# Apache log parsing
# ---------------------------------------------------------------------------
MISSING_VALUE: str = "-"
MAX_MALFORMED_WARNINGS: int = 5

# ---------------------------------------------------------------------------
# HTTP status code labels
# ---------------------------------------------------------------------------
STATUS_CODE_LABELS: dict[int, str] = {
    2: "2xx Success",
    3: "3xx Redirect",
    4: "4xx Client Error",
    5: "5xx Server Error",
}

# ---------------------------------------------------------------------------
# Reporter formatting
# ---------------------------------------------------------------------------
PERCENTAGE_DECIMALS: int = 2
CSV_HEADER: str = "dimension,value,percentage"
JSON_INDENT: int = 2

# ---------------------------------------------------------------------------
# GeoIP
# ---------------------------------------------------------------------------
GEOIP_COUNTRY_LANG: str = "en"
GEOIP_MISSING_DB_ERROR: str = (
    "No GeoIP database available. Either provide a .mmdb path "
    "or install maxminddb-geolite2: pip install maxminddb-geolite2"
)

# ---------------------------------------------------------------------------
# UA parsing
# ---------------------------------------------------------------------------
UA_OTHER_FAMILY: str = "Other"

# ---------------------------------------------------------------------------
# Default pipeline config
# ---------------------------------------------------------------------------
DEFAULT_CACHE_SIZE: int = 4096
