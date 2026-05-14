"""Output formatting module for QueryPilot.

Provides multiple output formats for query results:
- Table (default): Aligned ASCII table with borders
- JSON: JSON array of objects
- CSV: Comma-separated values
"""

import csv
import io
import json
from typing import Any, Dict, List, Optional, Tuple

from .adapters.base import QueryResult
from .utils import (
    Colors,
    colorize,
    get_display_width,
    pad_string,
    style_bold,
    style_dim,
    style_green,
    style_red,
    style_yellow,
)


class BaseFormatter:
    """Abstract base class for output formatters."""

    def format(self, result: QueryResult) -> str:
        """Format a QueryResult into a string.

        Args:
            result: The query result to format.

        Returns:
            Formatted string representation.
        """
        raise NotImplementedError

    def format_stats(self, result: QueryResult) -> str:
        """Format query execution statistics.

        Args:
            result: The query result with timing info.

        Returns:
            Formatted statistics string.
        """
        parts: List[str] = []
        if result.rows:
            parts.append(f"{len(result.rows)} rows")
        elif result.rowcount:
            parts.append(f"{result.rowcount} rows affected")
        parts.append(f"in {result.execution_time:.4f}s")
        return "  ".join(parts)


class TableFormatter(BaseFormatter):
    """Format query results as an aligned ASCII table.

    Dynamically calculates column widths to fit content,
    supports Unicode characters, and applies ANSI colors.
    """

    def __init__(self, max_width: int = 0, truncate: bool = True) -> None:
        """Initialize the table formatter.

        Args:
            max_width: Maximum total width of the table (0 = no limit).
            truncate: Whether to truncate wide columns.
        """
        self.max_width = max_width
        self.truncate = truncate

    def format(self, result: QueryResult) -> str:
        """Format query result as an ASCII table.

        Args:
            result: QueryResult to format.

        Returns:
            Formatted table string.
        """
        if not result.columns:
            if result.rowcount:
                return style_green(f"OK, {result.rowcount} row(s) affected.")
            return style_green("OK.")

        return self._build_table(result.columns, result.rows)

    def _build_table(
        self, columns: List[str], rows: List[Tuple[Any, ...]]
    ) -> str:
        """Build the ASCII table string.

        Args:
            columns: Column names.
            rows: Data rows.

        Returns:
            Complete table as a string.
        """
        # Convert all values to strings
        str_rows = [[self._value_to_str(v) for v in row] for row in rows]

        # Calculate column widths
        col_widths = [get_display_width(col) for col in columns]
        for row in str_rows:
            for i, val in enumerate(row):
                col_widths[i] = max(col_widths[i], get_display_width(val))

        # Apply max width constraint
        if self.max_width > 0:
            total_width = sum(col_widths) + 3 * len(col_widths) + 1
            if total_width > self.max_width:
                self._adjust_widths(col_widths, self.max_width)

        # Build separator line
        separator = "+" + "+".join("-" * (w + 2) for w in col_widths) + "+"

        # Build header
        header_parts: List[str] = []
        for i, col in enumerate(columns):
            header_parts.append(" " + pad_string(col, col_widths[i]) + " ")
        header = "|" + "|".join(header_parts) + "|"

        # Build data rows
        data_lines: List[str] = []
        for row in str_rows:
            row_parts: List[str] = []
            for i, val in enumerate(row):
                row_parts.append(" " + pad_string(val, col_widths[i]) + " ")
            data_lines.append("|" + "|".join(row_parts) + "|")

        # Assemble table
        lines: List[str] = [
            separator,
            colorize(header, Colors.BOLD),
            separator,
        ]
        lines.extend(data_lines)
        lines.append(separator)

        return "\n".join(lines)

    def _adjust_widths(self, col_widths: List[int], max_total: int) -> None:
        """Adjust column widths to fit within max_total.

        Args:
            col_widths: Mutable list of column widths.
            max_total: Maximum total width including separators.
        """
        sep_width = 3 * len(col_widths) + 1
        available = max_total - sep_width
        if available <= 0:
            for i in range(len(col_widths)):
                col_widths[i] = 1
            return

        total = sum(col_widths)
        if total <= available:
            return

        # Proportionally reduce widths
        ratio = available / total
        for i in range(len(col_widths)):
            col_widths[i] = max(1, int(col_widths[i] * ratio))

    @staticmethod
    def _value_to_str(value: Any) -> str:
        """Convert a value to its string representation.

        Args:
            value: Any value.

        Returns:
            String representation, or 'NULL' for None values.
        """
        if value is None:
            return style_dim("NULL")
        return str(value)


class JSONFormatter(BaseFormatter):
    """Format query results as JSON."""

    def format(self, result: QueryResult) -> str:
        """Format query result as a JSON array of objects.

        Args:
            result: QueryResult to format.

        Returns:
            JSON string.
        """
        if not result.columns:
            if result.rowcount:
                return json.dumps({"affected_rows": result.rowcount})
            return json.dumps({"status": "ok"})

        records = []
        for row in result.rows:
            record: Dict[str, Any] = {}
            for col, val in zip(result.columns, row):
                record[col] = val
            records.append(record)
        return json.dumps(records, indent=2, ensure_ascii=False, default=str)


class CSVFormatter(BaseFormatter):
    """Format query results as CSV."""

    def format(self, result: QueryResult) -> str:
        """Format query result as CSV.

        Args:
            result: QueryResult to format.

        Returns:
            CSV string.
        """
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        if result.columns:
            writer.writerow(result.columns)
            for row in result.rows:
                writer.writerow([str(v) if v is not None else "" for v in row])
        return output.getvalue()


def get_formatter(format_name: str) -> BaseFormatter:
    """Get a formatter instance by name.

    Args:
        format_name: One of 'table', 'json', 'csv'.

    Returns:
        Formatter instance.

    Raises:
        ValueError: If the format name is not recognized.
    """
    formatters = {
        "table": TableFormatter,
        "json": JSONFormatter,
        "csv": CSVFormatter,
    }
    format_lower = format_name.lower()
    if format_lower not in formatters:
        raise ValueError(
            f"Unknown format '{format_name}'. "
            f"Supported formats: {', '.join(formatters.keys())}"
        )
    return formatters[format_lower]()
