"""Domain models for the reporting module.

Uses Pydantic for runtime validation, immutability, and clear schema definition.
"""

from pydantic import BaseModel, Field, field_validator

from .constants import MISSING_VALUE


class LogEntry(BaseModel):
    """Represents a single parsed Apache Combined Log Format line.

    Immutable (frozen) to prevent accidental mutation during pipeline processing.
    Uses __slots__ via Pydantic for reduced memory footprint at scale.
    """

    model_config = {"frozen": True}

    ip: str = Field(description="Client IP address")
    timestamp: str = Field(description="Request timestamp in Apache format")
    method: str = Field(description="HTTP method (GET, POST, etc.)")
    path: str = Field(description="Requested resource path")
    protocol: str = Field(description="HTTP protocol version")
    status: int = Field(ge=100, le=599, description="HTTP response status code")
    size: int = Field(ge=0, description="Response body size in bytes")
    referrer: str = Field(description="Referrer URL or '-'")
    user_agent: str = Field(description="Client User-Agent string or '-'")

    @field_validator("size", mode="before")
    @classmethod
    def parse_size(cls, v: int | str) -> int:
        """Handle Apache's '-' for missing Content-Length (e.g., 304 responses)."""
        if v == MISSING_VALUE:
            return 0
        return int(v)


class DimensionResult(BaseModel):
    """Aggregated result for a single reporting dimension.

    Produced by the pipeline, consumed by reporters.
    """

    model_config = {"frozen": True}

    name: str = Field(description="Dimension display name (e.g., 'Country')")
    distribution: list[tuple[str, float]] = Field(
        description="Sorted (label, percentage) pairs, descending by percentage",
    )
