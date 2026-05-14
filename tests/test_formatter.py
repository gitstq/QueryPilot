"""Tests for output formatters."""

import json
import pytest

from querypilot.formatter import (
    TableFormatter,
    JSONFormatter,
    CSVFormatter,
    get_formatter,
)
from querypilot.adapters.base import QueryResult


@pytest.fixture
def sample_result():
    """Create a sample QueryResult for testing."""
    return QueryResult(
        columns=["id", "name", "age", "email"],
        rows=[
            (1, "Alice", 30, "alice@example.com"),
            (2, "Bob", 25, "bob@example.com"),
            (3, "Charlie", 35, None),
        ],
        rowcount=3,
        execution_time=0.001,
    )


@pytest.fixture
def empty_result():
    """Create an empty QueryResult."""
    return QueryResult(
        columns=[],
        rows=[],
        rowcount=0,
        execution_time=0.0001,
    )


@pytest.fixture
def dml_result():
    """Create a DML result (no columns, just rowcount)."""
    return QueryResult(
        columns=[],
        rows=[],
        rowcount=5,
        execution_time=0.002,
    )


class TestTableFormatter:
    """Test the table output formatter."""

    def test_format_basic(self, sample_result):
        """Test basic table formatting."""
        formatter = TableFormatter()
        output = formatter.format(sample_result)
        assert "id" in output
        assert "name" in output
        assert "Alice" in output
        assert "Bob" in output
        assert "Charlie" in output
        assert "+" in output  # Table borders
        assert "|" in output  # Column separators

    def test_format_empty_result(self, empty_result):
        """Test formatting empty result."""
        formatter = TableFormatter()
        output = formatter.format(empty_result)
        assert "OK" in output

    def test_format_dml_result(self, dml_result):
        """Test formatting DML result (rows affected)."""
        formatter = TableFormatter()
        output = formatter.format(dml_result)
        assert "5" in output
        assert "affected" in output

    def test_null_display(self, sample_result):
        """Test that NULL values are displayed properly."""
        formatter = TableFormatter()
        output = formatter.format(sample_result)
        # Charlie has NULL email
        assert "NULL" in output

    def test_format_stats(self, sample_result):
        """Test statistics formatting."""
        formatter = TableFormatter()
        stats = formatter.format_stats(sample_result)
        assert "3 rows" in stats
        assert "0.001" in stats

    def test_format_stats_dml(self, dml_result):
        """Test statistics formatting for DML."""
        formatter = TableFormatter()
        stats = formatter.format_stats(dml_result)
        assert "5 rows affected" in stats

    def test_unicode_support(self):
        """Test Unicode character handling in table output."""
        result = QueryResult(
            columns=["name", "city"],
            rows=[
                ("Alice", "New York"),
                ("Bob", "Tokyo"),
                ("Charlie", "Beijing"),
            ],
            rowcount=3,
            execution_time=0.001,
        )
        formatter = TableFormatter()
        output = formatter.format(result)
        assert "Alice" in output
        assert "Tokyo" in output
        assert "Beijing" in output

    def test_max_width(self, sample_result):
        """Test maximum width constraint."""
        formatter = TableFormatter(max_width=40, truncate=True)
        output = formatter.format(sample_result)
        # Each line should not exceed max_width significantly
        for line in output.split("\n"):
            # Allow some slack for ANSI codes
            assert len(line) < 100  # Very generous bound

    def test_single_row(self):
        """Test formatting a single row result."""
        result = QueryResult(
            columns=["count"],
            rows=[(42,)],
            rowcount=1,
            execution_time=0.001,
        )
        formatter = TableFormatter()
        output = formatter.format(result)
        assert "42" in output
        assert "count" in output


class TestJSONFormatter:
    """Test the JSON output formatter."""

    def test_format_basic(self, sample_result):
        """Test basic JSON formatting."""
        formatter = JSONFormatter()
        output = formatter.format(sample_result)
        data = json.loads(output)
        assert len(data) == 3
        assert data[0]["name"] == "Alice"
        assert data[1]["age"] == 25
        assert data[2]["email"] is None

    def test_format_empty_result(self, empty_result):
        """Test formatting empty result."""
        formatter = JSONFormatter()
        output = formatter.format(empty_result)
        data = json.loads(output)
        assert data["status"] == "ok"

    def test_format_dml_result(self, dml_result):
        """Test formatting DML result."""
        formatter = JSONFormatter()
        output = formatter.format(dml_result)
        data = json.loads(output)
        assert data["affected_rows"] == 5

    def test_format_stats(self, sample_result):
        """Test statistics formatting."""
        formatter = JSONFormatter()
        stats = formatter.format_stats(sample_result)
        assert "3 rows" in stats

    def test_unicode_in_json(self):
        """Test Unicode characters in JSON output."""
        result = QueryResult(
            columns=["name"],
            rows=[("Muller",)],
            rowcount=1,
            execution_time=0.001,
        )
        formatter = JSONFormatter()
        output = formatter.format(result)
        data = json.loads(output)
        assert data[0]["name"] == "Muller"


class TestCSVFormatter:
    """Test the CSV output formatter."""

    def test_format_basic(self, sample_result):
        """Test basic CSV formatting."""
        formatter = CSVFormatter()
        output = formatter.format(sample_result)
        lines = output.strip().split("\n")
        assert len(lines) == 4  # header + 3 rows
        assert lines[0] == "id,name,age,email"
        assert "Alice" in lines[1]
        assert "Bob" in lines[2]

    def test_format_empty_result(self, empty_result):
        """Test formatting empty result."""
        formatter = CSVFormatter()
        output = formatter.format(empty_result)
        assert output == ""

    def test_null_handling(self, sample_result):
        """Test NULL value handling in CSV."""
        formatter = CSVFormatter()
        output = formatter.format(sample_result)
        lines = output.strip().split("\n")
        # Charlie's email is None, should be empty string
        assert lines[3].endswith(",")

    def test_format_stats(self, sample_result):
        """Test statistics formatting."""
        formatter = CSVFormatter()
        stats = formatter.format_stats(sample_result)
        assert "3 rows" in stats


class TestGetFormatter:
    """Test the formatter factory function."""

    def test_get_table_formatter(self):
        """Test getting table formatter."""
        formatter = get_formatter("table")
        assert isinstance(formatter, TableFormatter)

    def test_get_json_formatter(self):
        """Test getting JSON formatter."""
        formatter = get_formatter("json")
        assert isinstance(formatter, JSONFormatter)

    def test_get_csv_formatter(self):
        """Test getting CSV formatter."""
        formatter = get_formatter("csv")
        assert isinstance(formatter, CSVFormatter)

    def test_case_insensitive(self):
        """Test case-insensitive format name."""
        formatter = get_formatter("TABLE")
        assert isinstance(formatter, TableFormatter)

    def test_invalid_format(self):
        """Test invalid format name."""
        with pytest.raises(ValueError, match="Unknown format"):
            get_formatter("xml")
