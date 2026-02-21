"""Apache Combined Log Format parser.

Parses lines in the format:
  IP - - [timestamp] "METHOD /path PROTOCOL" status size "referrer" "user-agent"

Uses a pre-compiled regex with named groups for clarity.
Returns a generator for memory-efficient streaming of large files.
"""

import logging
import re
from collections.abc import Iterator
from pathlib import Path

from .constants import MAX_MALFORMED_WARNINGS
from .models import LogEntry

logger = logging.getLogger(__name__)

# Pre-compiled regex with named groups for readability and slight perf gain.
# The UA closing quote is optional to handle truncated lines (e.g., line 8899
# in the sample data has an unclosed User-Agent string).
_LOG_PATTERN: re.Pattern[str] = re.compile(
    r"^(?P<ip>\S+)\s+"
    r"\S+\s+"                       # ident (always -)
    r"\S+\s+"                       # auth user (always -)
    r"\[(?P<timestamp>[^\]]+)\]\s+"
    r'"(?P<method>\S+)\s+'
    r"(?P<path>\S+)\s+"
    r'(?P<protocol>\S+)"\s+'
    r"(?P<status>\d{3})\s+"
    r"(?P<size>\S+)\s+"
    r'"(?P<referrer>[^"]*)"\s+'
    r'"(?P<user_agent>[^"]*)"?'     # closing quote optional for truncated lines
)


def parse_line(line: str) -> LogEntry | None:
    """Parse a single Apache log line into a LogEntry.

    Returns None if the line doesn't match the expected format.
    Pydantic handles field validation (status range, size coercion).
    """
    match = _LOG_PATTERN.match(line.strip())
    if not match:
        return None

    groups = match.groupdict()

    return LogEntry(
        ip=groups["ip"],
        timestamp=groups["timestamp"],
        method=groups["method"],
        path=groups["path"],
        protocol=groups["protocol"],
        status=int(groups["status"]),
        size=groups["size"],  # Pydantic validator handles '-' → 0
        referrer=groups["referrer"],
        user_agent=groups["user_agent"],
    )


def parse_file(filepath: str | Path) -> Iterator[LogEntry]:
    """Parse an Apache log file, yielding LogEntry objects.

    Uses a generator so only one line is held in memory at a time,
    enabling processing of arbitrarily large files.

    Malformed lines are skipped with a warning (capped to avoid log spam).
    """
    filepath = Path(filepath)
    line_number: int = 0
    skipped: int = 0

    with filepath.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line_number += 1
            entry = parse_line(line)
            if entry is not None:
                yield entry
            else:
                skipped += 1
                if skipped <= MAX_MALFORMED_WARNINGS:
                    logger.warning(
                        "Skipping malformed line %d: %.80s...",
                        line_number,
                        line.strip(),
                    )

    if skipped > 0:
        logger.warning(
            "Skipped %d malformed line(s) out of %d total.",
            skipped,
            line_number,
        )
