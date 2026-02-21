#!/usr/bin/env python3
"""Statistical Reporting Module — Entry Point.

Reads an Apache web server log file and produces a statistical report
showing the percentage breakdown by Country, OS, and Browser.

Usage examples::

    python -m src.main --log data/apache_log.txt
    python -m src.main --log data/apache_log.txt --geoip data/GeoLite2-Country.mmdb
    python -m src.main --log data/apache_log.txt --format json --top 10
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .dimensions import BrowserDimension, CountryDimension, Dimension, OSDimension
from .parser import parse_file
from .pipeline import ReportPipeline
from .reporters import ConsoleReporter, CSVReporter, JSONReporter, Reporter

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Supported output format registry (easy to extend)
# ---------------------------------------------------------------------------
_REPORTER_REGISTRY: dict[str, type[Reporter]] = {
    "console": ConsoleReporter,
    "json": JSONReporter,
    "csv": CSVReporter,
}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Apache log statistical reporting module.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--log",
        required=True,
        type=Path,
        help="Path to the Apache log file.",
    )
    parser.add_argument(
        "--geoip",
        required=False,
        default=None,
        type=Path,
        help=(
            "Path to MaxMind GeoLite2-Country.mmdb database file. "
            "Falls back to embedded DB (maxminddb-geolite2) if omitted."
        ),
    )
    parser.add_argument(
        "--format",
        choices=sorted(_REPORTER_REGISTRY.keys()),
        default="console",
        dest="output_format",
        help="Output format (default: console).",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=None,
        metavar="N",
        help="Show only top N values per dimension; rest grouped as 'Other'.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging.",
    )
    return parser


# ---------------------------------------------------------------------------
# Validation & Factories
# ---------------------------------------------------------------------------


def _validate_paths(log_path: Path, geoip_path: Path | None) -> None:
    """Validate required files, exit with helpful messages if missing."""
    if not log_path.exists():
        logger.error("Log file not found: %s", log_path)
        logger.error(
            "  Download from: https://www.dropbox.com/s/xs47xk59p7mgkbz/apache_log.txt?dl=0"
        )
        sys.exit(1)

    if geoip_path is not None and not geoip_path.exists():
        logger.error("GeoIP database not found: %s", geoip_path)
        logger.error(
            "  Download GeoLite2-Country.mmdb from: https://www.maxmind.com/en/geolite2/signup"
        )
        sys.exit(1)


def _create_dimensions(geoip_path: Path | None) -> list[Dimension]:
    """Build the default dimension list. Extend here to add new dimensions."""
    return [
        CountryDimension(db_path=str(geoip_path) if geoip_path else None),
        OSDimension(),
        BrowserDimension(),
    ]


def _create_reporter(format_name: str) -> Reporter:
    """Instantiate a reporter by name from the registry."""
    reporter_cls = _REPORTER_REGISTRY[format_name]
    return reporter_cls()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    parser = _build_arg_parser()
    args = parser.parse_args()

    # Logging setup
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )

    _validate_paths(args.log, args.geoip)

    dimensions = _create_dimensions(args.geoip)
    reporter = _create_reporter(args.output_format)

    pipeline = ReportPipeline(
        dimensions=dimensions,
        reporter=reporter,
        top_n=args.top,
    )

    entries = parse_file(args.log)
    report = pipeline.run(entries)
    print(report)


if __name__ == "__main__":
    main()
