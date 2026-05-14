"""SQL auto-completion module for QueryPilot.

Provides word and SQL-aware completion using prompt_toolkit.
Completes SQL keywords, table names, and column names.
"""

from typing import Any, Dict, List, Optional

from .adapters.base import BaseAdapter

try:
    from prompt_toolkit.completion import (
        Completer,
        Completion,
        WordCompleter,
        NestedCompleter,
    )
    from prompt_toolkit.document import Document
    _HAS_PROMPT_TOOLKIT = True
except ImportError:
    _HAS_PROMPT_TOOLKIT = False
    Completer = object  # type: ignore
    Completion = object  # type: ignore
    Document = object  # type: ignore


# SQL keywords for auto-completion
SQL_KEYWORDS = [
    "SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES", "UPDATE", "SET",
    "DELETE", "CREATE", "TABLE", "DROP", "ALTER", "ADD", "COLUMN", "INDEX",
    "VIEW", "JOIN", "INNER", "LEFT", "RIGHT", "OUTER", "FULL", "CROSS",
    "ON", "AND", "OR", "NOT", "IN", "IS", "NULL", "LIKE", "BETWEEN",
    "ORDER", "BY", "GROUP", "HAVING", "LIMIT", "OFFSET", "AS", "DISTINCT",
    "UNION", "ALL", "EXISTS", "CASE", "WHEN", "THEN", "ELSE", "END",
    "COUNT", "SUM", "AVG", "MIN", "MAX", "ASC", "DESC", "PRIMARY", "KEY",
    "FOREIGN", "REFERENCES", "CONSTRAINT", "DEFAULT", "CHECK", "UNIQUE",
    "BEGIN", "COMMIT", "ROLLBACK", "TRANSACTION", "GRANT", "REVOKE",
    "TRIGGER", "PROCEDURE", "FUNCTION", "RETURNS", "DECLARE", "CURSOR",
    "EXECUTE", "EXPLAIN", "ANALYZE", "WITH", "RECURSIVE", "OVER", "PARTITION",
    "ROW_NUMBER", "RANK", "DENSE_RANK", "LAG", "LEAD", "FIRST_VALUE",
    "LAST_VALUE", "COALESCE", "NULLIF", "CAST", "CONVERT", "TRUE", "FALSE",
    "INTEGER", "TEXT", "REAL", "BLOB", "VARCHAR", "CHAR", "BOOLEAN",
    "FLOAT", "DOUBLE", "DECIMAL", "NUMERIC", "DATE", "TIME", "TIMESTAMP",
    "SERIAL", "BIGINT", "SMALLINT", "INT", "SCHEMA", "DATABASE", "USE",
    "SHOW", "DESCRIBE", "TRUNCATE", "REPLACE", "IF", "AUTO_INCREMENT",
    "NOT", "TOP", "FETCH", "NEXT", "ROWS", "ONLY", "INTO", "OUT",
    "NATURAL", "USING", "LATERAL", "ANY", "SOME", "NO", "ACTION",
    "CASCADE", "RESTRICT", "DEFERRABLE", "DEFERRED", "IMMEDIATE",
    "INITIALLY", "GENERATED", "ALWAYS", "IDENTITY", "VIEWS", "MATERIALIZED",
    "TEMPORARY", "TEMP", "UNLOGGED", "LOGGED", "INHERIT", "OF",
    "ENABLE", "DISABLE", "REPLICA", "RULE", "POLICY", "FORCE",
    "CONCURRENTLY", "UNLESS", "OVERRIDING", "SYSTEM", "VALUE",
    "SEARCH", "CYCLE", "DEPTH", "BREADTH",
]

# SQL functions
SQL_FUNCTIONS = [
    "COUNT", "SUM", "AVG", "MIN", "MAX",
    "UPPER", "LOWER", "LENGTH", "SUBSTR", "SUBSTRING", "TRIM",
    "LTRIM", "RTRIM", "REPLACE", "INSTR", "POSITION", "LOCATE",
    "CONCAT", "COALESCE", "NULLIF", "IFNULL", "NVL",
    "ROUND", "FLOOR", "CEIL", "CEILING", "ABS", "MOD",
    "NOW", "CURRENT_TIMESTAMP", "CURRENT_DATE", "CURRENT_TIME",
    "DATE", "TIME", "DATETIME", "STRFTIME", "strftime",
    "TYPEOF", "TOTAL_CHANGES", "CHANGES", "LAST_INSERT_ROWID",
    "GROUP_CONCAT", "STRING_AGG", "ARRAY_AGG", "JSON_AGG",
    "CAST", "EXTRACT", "DATE_TRUNC", "DATE_PART",
    "ROW_NUMBER", "RANK", "DENSE_RANK", "NTILE",
    "LAG", "LEAD", "FIRST_VALUE", "LAST_VALUE",
    "NTH_VALUE", "PERCENT_RANK", "CUME_DIST",
]


class SQLCompleter(Completer if _HAS_PROMPT_TOOLKIT else object):  # type: ignore
    """SQL-aware auto-completer for the REPL.

    Provides completion for:
    - SQL keywords and functions
    - Table names (from the connected database)
    - Column names (context-aware based on the table being queried)
    """

    def __init__(self, adapter: Optional[BaseAdapter] = None) -> None:
        """Initialize the SQL completer.

        Args:
            adapter: Optional database adapter for table/column completion.
        """
        self.adapter = adapter
        self._table_names: List[str] = []
        self._table_columns: Dict[str, List[str]] = {}
        self._refresh_metadata()

        # Build word list for completion
        self._all_words = list(set(SQL_KEYWORDS + SQL_FUNCTIONS))

    def set_adapter(self, adapter: Optional[BaseAdapter]) -> None:
        """Set or update the database adapter.

        Args:
            adapter: Database adapter instance, or None to clear.
        """
        self.adapter = adapter
        self._refresh_metadata()

    def _refresh_metadata(self) -> None:
        """Refresh table and column metadata from the database."""
        self._table_names = []
        self._table_columns = {}
        if self.adapter and self.adapter.connected:
            try:
                self._table_names = self.adapter.get_tables()
                for table in self._table_names:
                    try:
                        cols = self.adapter.get_columns(table)
                        self._table_columns[table] = [c.name for c in cols]
                    except Exception:
                        self._table_columns[table] = []
            except Exception:
                pass

    def refresh(self) -> None:
        """Manually refresh metadata from the database."""
        self._refresh_metadata()

    def get_completions(
        self, document: Document, complete_event: Any
    ) -> Any:
        """Get completions for the current document position.

        Args:
            document: The current document being edited.
            complete_event: The completion event.

        Yields:
            Completion objects for matching completions.
        """
        if not _HAS_PROMPT_TOOLKIT:
            return

        text_before_cursor = document.text_before_cursor

        # Get the current word being typed
        word = self._get_current_word(text_before_cursor)

        if not word:
            return

        word_lower = word.lower()

        # Determine context for smarter completion
        context_tables = self._detect_table_context(text_before_cursor)

        # Generate completions
        seen: set = set()

        # SQL keywords and functions
        for kw in self._all_words:
            if kw.lower().startswith(word_lower) and kw.lower() not in seen:
                seen.add(kw.lower())
                yield Completion(
                    kw,
                    start_position=-len(word),
                    display=kw,
                    display_meta="keyword" if kw in SQL_KEYWORDS else "function",
                )

        # Table names
        for table in self._table_names:
            if table.lower().startswith(word_lower) and table.lower() not in seen:
                seen.add(table.lower())
                yield Completion(
                    table,
                    start_position=-len(word),
                    display=table,
                    display_meta="table",
                )

        # Column names (show columns from tables in context)
        tables_to_check = context_tables if context_tables else list(self._table_columns.keys())
        for table in tables_to_check:
            for col in self._table_columns.get(table, []):
                if col.lower().startswith(word_lower) and col.lower() not in seen:
                    seen.add(col.lower())
                    yield Completion(
                        col,
                        start_position=-len(word),
                        display=col,
                        display_meta=f"column ({table})",
                    )

    def _get_current_word(self, text: str) -> str:
        """Extract the current word being typed.

        Args:
            text: Text before the cursor.

        Returns:
            The current word string.
        """
        # Find the last word boundary
        i = len(text) - 1
        while i >= 0 and (text[i].isalnum() or text[i] == '_'):
            i -= 1
        return text[i + 1:]

    def _detect_table_context(self, text: str) -> List[str]:
        """Detect which tables are referenced in the current SQL.

        Looks for table names after FROM, JOIN, INTO, UPDATE keywords.

        Args:
            text: SQL text to analyze.

        Returns:
            List of detected table names.
        """
        import re
        tables: List[str] = []
        text_upper = text.upper()

        # Find table names after FROM, JOIN, INTO, UPDATE
        patterns = [
            r'\bFROM\s+([a-zA-Z_][a-zA-Z0-9_]*)',
            r'\bJOIN\s+([a-zA-Z_][a-zA-Z0-9_]*)',
            r'\bINTO\s+([a-zA-Z_][a-zA-Z0-9_]*)',
            r'\bUPDATE\s+([a-zA-Z_][a-zA-Z0-9_]*)',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                if match.upper() not in SQL_KEYWORDS and match not in tables:
                    tables.append(match)

        return tables
