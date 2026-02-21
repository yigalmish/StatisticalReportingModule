"""ReportPipeline: orchestrates the full flow from log entries → formatted report.

Responsibilities:
  - Manage dimension lifecycle (setup / teardown)
  - Single-pass extraction and aggregation via Counter
  - Optional top-N grouping with "Other" bucket
  - Delegation to a Reporter for formatting

The pipeline iterates the entry stream exactly once, making it compatible
with generators and enabling constant-memory processing of large files.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterable
from contextlib import contextmanager
from typing import Iterator

from .constants import NO_DATA_MESSAGE, OTHER, PERCENTAGE_DECIMALS
from .dimensions import Dimension
from .models import DimensionResult, LogEntry
from .reporters import Reporter

logger = logging.getLogger(__name__)


class ReportPipeline:
    """Orchestrates dimension extraction, aggregation, and reporting.

    Args:
        dimensions: Ordered list of Dimension instances to extract.
        reporter:   Reporter instance that formats the final output.
        top_n:      If set, only show top N values per dimension;
                    remaining values are grouped under "Other".
    """

    __slots__ = ("_dimensions", "_reporter", "_top_n")

    def __init__(
        self,
        dimensions: list[Dimension],
        reporter: Reporter,
        top_n: int | None = None,
    ) -> None:
        self._dimensions = dimensions
        self._reporter = reporter
        self._top_n = top_n

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self, entries: Iterable[LogEntry]) -> str:
        """Execute the full pipeline and return the formatted report string."""
        with self._managed_dimensions():
            result = self._aggregate(entries)
            if result is None:
                return NO_DATA_MESSAGE
            counters, total = result
            return self._format(counters, total)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @contextmanager
    def _managed_dimensions(self) -> Iterator[None]:
        """Context manager that guarantees setup/teardown of all dimensions."""
        for dim in self._dimensions:
            dim.setup()
        try:
            yield
        finally:
            for dim in self._dimensions:
                dim.teardown()

    def _aggregate(
        self, entries: Iterable[LogEntry]
    ) -> tuple[dict[str, Counter[str]], int] | None:
        """Single-pass extraction: iterate entries once, populate all counters.

        Returns None if no entries were processed (empty input).
        Otherwise returns (counters_by_dimension, total_entry_count).
        """
        counters: dict[str, Counter[str]] = {
            dim.name: Counter() for dim in self._dimensions
        }
        total: int = 0

        for entry in entries:
            total += 1
            for dim in self._dimensions:
                value = dim.extract(entry)
                counters[dim.name][value] += 1

        if total == 0:
            return None

        logger.info("Aggregated %d log entries across %d dimensions.", total, len(self._dimensions))
        return counters, total

    def _format(self, counters: dict[str, Counter[str]], total: int) -> str:
        """Build DimensionResult objects and delegate to the reporter."""
        results: list[DimensionResult] = [
            DimensionResult(
                name=dim.name,
                distribution=self._build_distribution(counters[dim.name], total),
            )
            for dim in self._dimensions
        ]
        return self._reporter.generate(results)

    def _build_distribution(
        self,
        counter: Counter[str],
        total: int,
    ) -> list[tuple[str, float]]:
        """Convert raw counts → sorted (label, percentage) pairs.

        If top_n is set, values beyond the threshold are grouped into "Other".
        """
        # Sort: descending by count, then alphabetically for deterministic ties
        sorted_items: list[tuple[str, int]] = sorted(
            counter.items(),
            key=lambda item: (-item[1], item[0]),
        )

        if self._top_n is not None and len(sorted_items) > self._top_n:
            top = sorted_items[: self._top_n]
            other_count = sum(count for _, count in sorted_items[self._top_n :])

            distribution = [
                (label, round((count / total) * 100, PERCENTAGE_DECIMALS))
                for label, count in top
            ]
            if other_count > 0:
                distribution.append(
                    (OTHER, round((other_count / total) * 100, PERCENTAGE_DECIMALS))
                )
        else:
            distribution = [
                (label, round((count / total) * 100, PERCENTAGE_DECIMALS))
                for label, count in sorted_items
            ]

        return distribution
