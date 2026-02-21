"""Reporters: format aggregated dimension results for output.

Each Reporter subclass owns a single responsibility — converting a list of
DimensionResult objects into a specific string format.

To add a new output format (e.g., HTML, PDF):
  1. Subclass Reporter
  2. Implement ``generate()``
  3. Register it in the factory in main.py
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod

from .constants import CSV_HEADER, JSON_INDENT, PERCENTAGE_DECIMALS
from .models import DimensionResult


class Reporter(ABC):
    """Abstract base class for report formatters."""

    @abstractmethod
    def generate(self, results: list[DimensionResult]) -> str:
        """Format the aggregated results into a complete report string."""


class ConsoleReporter(Reporter):
    """Plain-text output matching the assignment specification.

    Format::

        **Country:**
          United States    35.10%
          United Kingdom   27.55%
          ...
    """

    def generate(self, results: list[DimensionResult]) -> str:
        sections: list[str] = []

        for result in results:
            lines: list[str] = [f"**{result.name}:**"]

            if not result.distribution:
                lines.append("  No data")
            else:
                max_label_len = max(len(label) for label, _ in result.distribution)
                for label, percentage in result.distribution:
                    lines.append(
                        f"  {label:<{max_label_len}}  "
                        f"{percentage:.{PERCENTAGE_DECIMALS}f}%"
                    )

            sections.append("\n".join(lines))

        return "\n\n".join(sections) + "\n"


class JSONReporter(Reporter):
    """Structured JSON output for downstream consumption / APIs."""

    def generate(self, results: list[DimensionResult]) -> str:
        output: dict[str, dict[str, float]] = {
            result.name: {
                label: round(pct, PERCENTAGE_DECIMALS)
                for label, pct in result.distribution
            }
            for result in results
        }
        return json.dumps(output, indent=JSON_INDENT, ensure_ascii=False)


class CSVReporter(Reporter):
    """CSV output — one row per (dimension, value, percentage).

    Uses proper quoting for labels that may contain commas.
    """

    def generate(self, results: list[DimensionResult]) -> str:
        lines: list[str] = [CSV_HEADER]
        for result in results:
            for label, pct in result.distribution:
                escaped = f'"{label}"' if "," in label else label
                lines.append(
                    f"{result.name},{escaped},{pct:.{PERCENTAGE_DECIMALS}f}"
                )
        return "\n".join(lines) + "\n"
