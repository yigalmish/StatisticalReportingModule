"""Unit tests for parser, dimensions, pipeline, and reporters."""

from __future__ import annotations

import pytest

from src.constants import OTHER, UNKNOWN
from src.dimensions import (
    BrowserDimension,
    HttpMethodDimension,
    OSDimension,
    StatusCodeDimension,
    _cached_ua_parse,
)
from src.models import DimensionResult, LogEntry
from src.parser import parse_line
from src.pipeline import ReportPipeline
from src.reporters import ConsoleReporter, CSVReporter, JSONReporter


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_entry(
    ua: str = "",
    ip: str = "1.1.1.1",
    status: int = 200,
    method: str = "GET",
) -> LogEntry:
    """Factory for test LogEntry objects with sensible defaults."""
    return LogEntry(
        ip=ip,
        timestamp="17/May/2015:10:05:03 +0000",
        method=method,
        path="/",
        protocol="HTTP/1.1",
        status=status,
        size=0,
        referrer="-",
        user_agent=ua,
    )


# ---------------------------------------------------------------------------
# Model tests (Pydantic)
# ---------------------------------------------------------------------------


class TestLogEntry:
    def test_frozen_model(self) -> None:
        entry = _make_entry()
        with pytest.raises(Exception):  # Pydantic ValidationError on frozen model
            entry.status = 404  # type: ignore[misc]

    def test_size_dash_coercion(self) -> None:
        """The '-' size in Apache logs should be coerced to 0."""
        entry = LogEntry(
            ip="1.1.1.1", timestamp="t", method="GET", path="/",
            protocol="HTTP/1.1", status=304, size="-",  # type: ignore[arg-type]
            referrer="-", user_agent="-",
        )
        assert entry.size == 0

    def test_status_validation(self) -> None:
        with pytest.raises(Exception):
            _make_entry(status=999)  # out of range

    def test_dimension_result_frozen(self) -> None:
        result = DimensionResult(name="Test", distribution=[("A", 100.0)])
        with pytest.raises(Exception):
            result.name = "Changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Parser tests
# ---------------------------------------------------------------------------


class TestParser:
    SAMPLE_LINE = (
        '83.149.9.216 - - [17/May/2015:10:05:03 +0000] '
        '"GET /presentations/logstash.pdf HTTP/1.1" 200 3478 '
        '"-" "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_9_1) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/32.0.1700.77 Safari/537.36"'
    )

    TRUNCATED_UA_LINE = (
        '46.118.127.106 - - [20/May/2015:12:05:17 +0000] '
        '"GET /scripts/grok-py-test/configlib.py HTTP/1.1" 200 235 '
        '"-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html'
    )

    def test_parse_valid_line(self) -> None:
        entry = parse_line(self.SAMPLE_LINE)
        assert entry is not None
        assert entry.ip == "83.149.9.216"
        assert entry.method == "GET"
        assert entry.path == "/presentations/logstash.pdf"
        assert entry.status == 200
        assert entry.size == 3478
        assert "Chrome" in entry.user_agent

    def test_parse_invalid_line(self) -> None:
        assert parse_line("this is not a log line") is None
        assert parse_line("") is None

    def test_parse_line_with_dash_size(self) -> None:
        line = (
            '10.0.0.1 - - [01/Jan/2020:00:00:00 +0000] '
            '"GET / HTTP/1.1" 304 - "-" "curl/7.68.0"'
        )
        entry = parse_line(line)
        assert entry is not None
        assert entry.size == 0

    def test_parse_truncated_ua(self) -> None:
        """Line 8899 in sample data has no closing quote on UA string."""
        entry = parse_line(self.TRUNCATED_UA_LINE)
        assert entry is not None
        assert "Googlebot" in entry.user_agent


# ---------------------------------------------------------------------------
# Dimension tests
# ---------------------------------------------------------------------------


class TestOSDimension:
    def setup_method(self) -> None:
        self.dim = OSDimension()

    def test_mac_os(self) -> None:
        ua = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 Chrome/91.0.4472.124 Safari/537.36"
        )
        assert self.dim.extract(_make_entry(ua=ua)) == "Mac OS X"

    def test_windows(self) -> None:
        ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/91.0 Safari/537.36"
        )
        assert self.dim.extract(_make_entry(ua=ua)) == "Windows"

    def test_empty_ua_returns_unknown(self) -> None:
        assert self.dim.extract(_make_entry(ua="")) == UNKNOWN
        assert self.dim.extract(_make_entry(ua="-")) == UNKNOWN


class TestBrowserDimension:
    def setup_method(self) -> None:
        self.dim = BrowserDimension()

    def test_chrome(self) -> None:
        ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0 Safari/537.36"
        )
        assert self.dim.extract(_make_entry(ua=ua)) == "Chrome"

    def test_firefox(self) -> None:
        ua = "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:89.0) Gecko/20100101 Firefox/89.0"
        assert self.dim.extract(_make_entry(ua=ua)) == "Firefox"

    def test_empty_ua_returns_unknown(self) -> None:
        assert self.dim.extract(_make_entry(ua="")) == UNKNOWN


class TestStatusCodeDimension:
    def setup_method(self) -> None:
        self.dim = StatusCodeDimension()

    def test_categories(self) -> None:
        assert self.dim.extract(_make_entry(status=200)) == "2xx Success"
        assert self.dim.extract(_make_entry(status=301)) == "3xx Redirect"
        assert self.dim.extract(_make_entry(status=404)) == "4xx Client Error"
        assert self.dim.extract(_make_entry(status=500)) == "5xx Server Error"


class TestUACaching:
    def test_same_ua_returns_cached_object(self) -> None:
        """Verify the LRU cache returns the same object for identical UA strings."""
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/91.0"
        result1 = _cached_ua_parse(ua)
        result2 = _cached_ua_parse(ua)
        assert result1 is result2  # Same object reference = cache hit


# ---------------------------------------------------------------------------
# Pipeline tests
# ---------------------------------------------------------------------------


class TestPipeline:
    def test_browser_dimension_percentages(self) -> None:
        entries = [
            _make_entry(ua="Mozilla/5.0 (Windows NT 10.0) Chrome/91.0 Safari/537.36"),
            _make_entry(ua="Mozilla/5.0 (Windows NT 10.0) Chrome/91.0 Safari/537.36"),
            _make_entry(ua="Mozilla/5.0 (X11; Linux x86_64; rv:89.0) Gecko/20100101 Firefox/89.0"),
        ]
        pipeline = ReportPipeline(
            dimensions=[BrowserDimension()],
            reporter=ConsoleReporter(),
        )
        report = pipeline.run(iter(entries))
        assert "Chrome" in report
        assert "Firefox" in report
        assert "66.67%" in report  # Chrome: 2/3
        assert "33.33%" in report  # Firefox: 1/3

    def test_top_n_grouping(self) -> None:
        entries = [
            _make_entry(status=200),
            _make_entry(status=200),
            _make_entry(status=301),
            _make_entry(status=404),
            _make_entry(status=500),
        ]
        pipeline = ReportPipeline(
            dimensions=[StatusCodeDimension()],
            reporter=ConsoleReporter(),
            top_n=2,
        )
        report = pipeline.run(iter(entries))
        assert OTHER in report
        assert "2xx Success" in report

    def test_empty_entries(self) -> None:
        pipeline = ReportPipeline(
            dimensions=[BrowserDimension()],
            reporter=ConsoleReporter(),
        )
        report = pipeline.run(iter([]))
        assert "No log entries" in report

    def test_multiple_dimensions(self) -> None:
        entries = [
            _make_entry(
                ua="Mozilla/5.0 (Windows NT 10.0) Chrome/91.0 Safari/537.36",
                status=200,
            ),
        ]
        pipeline = ReportPipeline(
            dimensions=[OSDimension(), BrowserDimension(), StatusCodeDimension()],
            reporter=ConsoleReporter(),
        )
        report = pipeline.run(iter(entries))
        assert "**OS:**" in report
        assert "**Browser:**" in report
        assert "**Status Code:**" in report


# ---------------------------------------------------------------------------
# Reporter tests
# ---------------------------------------------------------------------------


class TestConsoleReporter:
    def test_format_output(self) -> None:
        reporter = ConsoleReporter()
        results = [
            DimensionResult(
                name="Browser",
                distribution=[("Chrome", 66.67), ("Firefox", 33.33)],
            )
        ]
        output = reporter.generate(results)
        assert "**Browser:**" in output
        assert "Chrome" in output
        assert "66.67%" in output

    def test_empty_distribution(self) -> None:
        reporter = ConsoleReporter()
        results = [DimensionResult(name="Test", distribution=[])]
        output = reporter.generate(results)
        assert "No data" in output


class TestJSONReporter:
    def test_valid_json(self) -> None:
        import json
        reporter = JSONReporter()
        results = [
            DimensionResult(name="OS", distribution=[("Windows", 60.0), ("Linux", 40.0)])
        ]
        output = reporter.generate(results)
        parsed = json.loads(output)
        assert parsed["OS"]["Windows"] == 60.0
        assert parsed["OS"]["Linux"] == 40.0


class TestCSVReporter:
    def test_csv_header_and_rows(self) -> None:
        reporter = CSVReporter()
        results = [
            DimensionResult(name="Browser", distribution=[("Chrome", 100.0)])
        ]
        output = reporter.generate(results)
        lines = output.strip().split("\n")
        assert lines[0] == "dimension,value,percentage"
        assert lines[1] == "Browser,Chrome,100.00"
