"""Interactive REPL module for QueryPilot.

Provides a full-featured interactive SQL REPL with:
- SQL syntax highlighting
- Auto-completion for keywords, tables, columns
- Command history
- Multi-line SQL support
- Special meta-commands
"""

import sys
from typing import Any, Dict, List, Optional

from .adapters.base import BaseAdapter, QueryResult
from .completer import SQLCompleter
from .formatter import BaseFormatter, get_formatter
from .utils import (
    Colors,
    highlight_sql,
    style_bold,
    style_cyan,
    style_dim,
    style_green,
    style_red,
    style_yellow,
)

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
    from prompt_toolkit.lexers import PygmentsLexer
    from prompt_toolkit.key_binding import KeyBindings
    _HAS_PROMPT_TOOLKIT = True
except ImportError:
    _HAS_PROMPT_TOOLKIT = False


class REPL:
    """Interactive Read-Eval-Print Loop for SQL queries.

    Supports multi-line SQL input, auto-completion, command history,
    and special meta-commands for database inspection.
    """

    def __init__(
        self,
        adapter: BaseAdapter,
        formatter: BaseFormatter,
        history_file: Optional[str] = None,
    ) -> None:
        """Initialize the REPL.

        Args:
            adapter: Connected database adapter.
            formatter: Output formatter instance.
            history_file: Path to command history file.
        """
        self.adapter = adapter
        self.formatter = formatter
        self.history_file = history_file
        self.running = True
        self.last_result: Optional[QueryResult] = None
        self._buffer: str = ""
        self._completer = SQLCompleter(adapter)

    def run(self) -> None:
        """Start the interactive REPL loop."""
        if _HAS_PROMPT_TOOLKIT:
            self._run_prompt_toolkit()
        else:
            self._run_fallback()

    def _run_prompt_toolkit(self) -> None:
        """Run REPL using prompt_toolkit for enhanced features."""
        history = None
        if self.history_file:
            try:
                history = FileHistory(self.history_file)
            except OSError:
                pass

        session: Any = PromptSession(
            history=history,
            completer=self._completer,
            auto_suggest=AutoSuggestFromHistory() if history else None,
            enable_history_search=True,
            multiline=False,
        )

        self._print_banner()

        while self.running:
            try:
                prompt_text = self._get_prompt()
                line = session.prompt(prompt_text)

                if not line.strip():
                    continue

                self._process_input(line)

            except KeyboardInterrupt:
                # Cancel current multi-line input
                if self._buffer:
                    self._buffer = ""
                    print(style_yellow("\nCancelled."))
                else:
                    print()
            except EOFError:
                print()
                self.running = False
            except Exception as e:
                print(style_red(f"Error: {e}"))

    def _run_fallback(self) -> None:
        """Run REPL using basic input() (fallback without prompt_toolkit)."""
        self._print_banner()
        print(style_yellow("Note: Install prompt_toolkit for auto-completion and history."))

        while self.running:
            try:
                prompt_text = self._get_prompt()
                line = input(prompt_text)

                if not line.strip():
                    continue

                self._process_input(line)

            except KeyboardInterrupt:
                if self._buffer:
                    self._buffer = ""
                    print(style_yellow("\nCancelled."))
                else:
                    print()
            except EOFError:
                print()
                self.running = False
            except Exception as e:
                print(style_red(f"Error: {e}"))

    def _print_banner(self) -> None:
        """Print the welcome banner."""
        db_type = type(self.adapter).__name__.replace("Adapter", "")
        print()
        print(style_bold(style_cyan("  QueryPilot")) + style_dim(f" v0.1.0 - {db_type}"))
        print(style_dim("  Type \\h for help, \\q to quit"))
        print()

    def _get_prompt(self) -> str:
        """Get the current prompt string.

        Returns:
            Prompt string with ANSI colors.
        """
        if self._buffer:
            return style_green("  -> ") if _HAS_PROMPT_TOOLKIT else "  -> "
        return style_cyan("qp> ") if _HAS_PROMPT_TOOLKIT else "qp> "

    def _process_input(self, line: str) -> None:
        """Process a line of input.

        Handles special commands and SQL execution.

        Args:
            line: Input line from the user.
        """
        stripped = line.strip()

        # Handle special commands (start with backslash)
        if stripped.startswith("\\"):
            self._handle_command(stripped)
            return

        # Handle multi-line SQL
        self._buffer += "\n" + line if self._buffer else line

        # Check if SQL is complete (ends with semicolon)
        if stripped.endswith(";"):
            sql = self._buffer.rstrip(";").strip()
            self._buffer = ""
            if sql:
                self._execute_sql(sql)
        # Check for incomplete SQL keywords that suggest multi-line
        elif self._is_incomplete_sql(stripped):
            pass  # Continue collecting multi-line input
        else:
            # Single-line SQL without semicolon - execute anyway
            sql = self._buffer.strip()
            self._buffer = ""
            if sql:
                self._execute_sql(sql)

    def _is_incomplete_sql(self, sql: str) -> bool:
        """Check if a SQL statement appears incomplete.

        Args:
            sql: SQL string to check.

        Returns:
            True if the SQL appears to need more input.
        """
        upper = sql.upper().strip()
        incomplete_endings = (
            "SELECT", "FROM", "WHERE", "AND", "OR", "JOIN", "INNER",
            "LEFT", "RIGHT", "OUTER", "FULL", "CROSS", "ON", "SET",
            "VALUES", "INTO", "ORDER", "GROUP", "HAVING", "LIMIT",
            "OFFSET", "UNION", "EXCEPT", "INTERSECT", "INSERT",
            "UPDATE", "DELETE", "CREATE", "ALTER", "DROP", "CASE",
            "WHEN", "THEN", "ELSE", "BEGIN",
        )
        for ending in incomplete_endings:
            if upper.endswith(ending):
                return True
        # Check for unbalanced parentheses
        if sql.count("(") > sql.count(")"):
            return True
        return False

    def _execute_sql(self, sql: str) -> None:
        """Execute a SQL statement and display results.

        Args:
            sql: SQL statement to execute.
        """
        # Print the SQL with syntax highlighting
        print(style_dim(f"  {highlight_sql(sql)}"))
        print()

        try:
            # Determine if it's a SELECT/query or a DML/DDL statement
            upper_sql = sql.upper().strip()
            is_query = upper_sql.startswith("SELECT") or upper_sql.startswith(
                "EXPLAIN"
            ) or upper_sql.startswith("WITH") or upper_sql.startswith("SHOW") or upper_sql.startswith("DESCRIBE") or upper_sql.startswith("PRAGMA")

            if is_query:
                result = self.adapter.query(sql)
            else:
                result = self.adapter.execute(sql)

            self.last_result = result

            # Format and display results
            output = self.formatter.format(result)
            print(output)

            # Display statistics
            stats = self.formatter.format_stats(result)
            if stats:
                print(style_dim(f"  {stats}"))
            print()

            # Refresh completer metadata after DDL
            if not is_query:
                self._completer.refresh()

        except RuntimeError as e:
            print(style_red(f"  Error: {e}"))
            print()
        except Exception as e:
            print(style_red(f"  Error: {e}"))
            print()

    def _handle_command(self, command: str) -> None:
        """Handle a special meta-command.

        Args:
            command: Command string (e.g., '\\d', '\\q').
        """
        parts = command.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        if cmd == "\\q" or cmd == "\\quit" or cmd == "\\exit":
            self.running = False
        elif cmd == "\\h" or cmd == "\\help":
            self._show_help()
        elif cmd == "\\d":
            self._list_tables()
        elif cmd == "\\dt":
            self._list_tables()
        elif cmd == "\\di":
            self._list_indexes(arg)
        elif cmd == "\\export":
            self._export_result(arg)
        elif cmd == "\\format":
            self._change_format(arg)
        elif cmd == "\\refresh":
            self._completer.refresh()
            print(style_green("  Metadata refreshed."))
        elif cmd == "\\history":
            self._show_history()
        elif cmd == "\\c" or cmd == "\\connect":
            print(style_yellow("  Use the CLI to switch connections."))
        elif cmd == "\\tables":
            self._list_tables()
        else:
            print(style_yellow(f"  Unknown command: {cmd}. Type \\h for help."))

    def _show_help(self) -> None:
        """Display help information."""
        help_text = """
  {bold}QueryPilot Commands:{reset}

  {cyan}\\d{reset}              List all tables
  {cyan}\\d{reset} <table>      Describe table structure
  {cyan}\\dt{reset}             List all tables (alias for \\d)
  {cyan}\\di{reset} [table]      List indexes (optionally for a specific table)
  {cyan}\\export{reset} <file>   Export last result to file
  {cyan}\\format{reset} <fmt>    Change output format (table/json/csv)
  {cyan}\\refresh{reset}         Refresh table/column metadata
  {cyan}\\history{reset}         Show recent command history
  {cyan}\\h{reset}, {cyan}\\help{reset}         Show this help message
  {cyan}\\q{reset}, {cyan}\\quit{reset}, {cyan}\\exit{reset}    Quit QueryPilot

  {bold}SQL Tips:{reset}
  - End SQL with semicolon (;) to execute
  - Multi-line SQL is supported (semicolon triggers execution)
  - Use {yellow}UP/DOWN{reset} arrows for command history
  - Use {yellow}TAB{reset} for auto-completion
""".format(
            bold=style_bold(""),
            reset=Colors.RESET,
            cyan=style_cyan(""),
            yellow=style_yellow(""),
        )
        print(help_text)

    def _list_tables(self) -> None:
        """List all tables in the database."""
        try:
            tables = self.adapter.get_tables()
            if not tables:
                print(style_dim("  No tables found."))
                return

            print(style_bold(f"  Tables ({len(tables)}):"))
            for table in tables:
                # Get row count for each table
                try:
                    result = self.adapter.query(f'SELECT COUNT(*) FROM "{table}"')
                    count = result.rows[0][0] if result.rows else "?"
                    print(f"    {style_cyan(table):<30} {style_dim(str(count) + ' rows')}")
                except Exception:
                    print(f"    {style_cyan(table)}")
            print()

            # If \d was called with a table argument, describe it
            # (handled by _process_input routing)
        except Exception as e:
            print(style_red(f"  Error listing tables: {e}"))
            print()

    def _describe_table(self, table_name: str) -> None:
        """Describe the structure of a table.

        Args:
            table_name: Name of the table to describe.
        """
        try:
            columns = self.adapter.get_columns(table_name)
            if not columns:
                print(style_dim(f"  Table '{table_name}' not found or has no columns."))
                return

            # Build a simple table display
            print(style_bold(f"  Table: {table_name}"))
            print(f"  {'Column':<25} {'Type':<20} {'Null':<6} {'Default':<15} {'PK'}")
            print(f"  {'-'*25} {'-'*20} {'-'*6} {'-'*15} {'-'}")
            for col in columns:
                null_str = "YES" if col.nullable else "NO"
                default_str = col.default if col.default else ""
                pk_str = "*" if col.is_primary_key else ""
                print(
                    f"  {col.name:<25} {col.data_type:<20} "
                    f"{null_str:<6} {default_str:<15} {pk_str}"
                )
            print()

            # Show indexes
            indexes = self.adapter.get_indexes(table_name)
            if indexes:
                print(style_bold("  Indexes:"))
                for idx in indexes:
                    unique = "UNIQUE " if idx.is_unique else ""
                    cols = ", ".join(idx.columns)
                    print(f"    {style_cyan(idx.name)}: {unique}({cols})")
                print()

        except Exception as e:
            print(style_red(f"  Error describing table: {e}"))
            print()

    def _list_indexes(self, table_name: str = "") -> None:
        """List indexes, optionally for a specific table.

        Args:
            table_name: Optional table name to filter indexes.
        """
        try:
            if table_name:
                indexes = self.adapter.get_indexes(table_name)
            else:
                # Get indexes for all tables
                indexes = []
                for table in self.adapter.get_tables():
                    indexes.extend(self.adapter.get_indexes(table))

            if not indexes:
                print(style_dim("  No indexes found."))
                return

            print(style_bold(f"  Indexes ({len(indexes)}):"))
            for idx in indexes:
                unique = "UNIQUE " if idx.is_unique else ""
                cols = ", ".join(idx.columns)
                print(
                    f"    {style_cyan(idx.name):<30} "
                    f"{style_dim(idx.table_name):<20} {unique}({cols})"
                )
            print()

        except Exception as e:
            print(style_red(f"  Error listing indexes: {e}"))
            print()

    def _export_result(self, filename: str) -> None:
        """Export the last query result to a file.

        Args:
            filename: Output file path.
        """
        if not filename:
            print(style_red("  Usage: \\export <filename>"))
            return

        if self.last_result is None:
            print(style_yellow("  No results to export. Execute a query first."))
            return

        try:
            # Determine format from extension
            ext = filename.lower().split(".")[-1] if "." in filename else ""
            if ext == "json":
                fmt = get_formatter("json")
            elif ext == "csv":
                fmt = get_formatter("csv")
            else:
                fmt = self.formatter

            content = fmt.format(self.last_result)

            with open(filename, "w", encoding="utf-8") as f:
                f.write(content)

            print(style_green(f"  Exported {self.last_result.rowcount} rows to {filename}"))
        except Exception as e:
            print(style_red(f"  Export error: {e}"))

    def _change_format(self, format_name: str) -> None:
        """Change the output format.

        Args:
            format_name: New format name (table, json, csv).
        """
        if not format_name:
            print(style_red("  Usage: \\format <table|json|csv>"))
            return

        try:
            self.formatter = get_formatter(format_name)
            print(style_green(f"  Output format changed to: {format_name}"))
        except ValueError as e:
            print(style_red(f"  {e}"))

    def _show_history(self) -> None:
        """Show recent command history."""
        if not self.history_file:
            print(style_dim("  No history file configured."))
            return

        try:
            from pathlib import Path
            path = Path(self.history_file)
            if not path.exists():
                print(style_dim("  No history yet."))
                return

            lines = path.read_text(encoding="utf-8").strip().split("\n")
            # Show last 20 entries
            recent = lines[-20:]
            print(style_bold(f"  Recent history (last {len(recent)}):"))
            for i, line in enumerate(recent, 1):
                print(f"    {style_dim(str(i)):>4}: {line}")
            print()
        except Exception as e:
            print(style_red(f"  Error reading history: {e}"))
