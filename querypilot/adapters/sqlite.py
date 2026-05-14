"""SQLite database adapter.

Uses Python's built-in sqlite3 module. No external dependencies required.
"""

import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

from .base import (
    BaseAdapter,
    ColumnInfo,
    ForeignKeyInfo,
    IndexInfo,
    QueryResult,
    TableSchema,
)


class SQLiteAdapter(BaseAdapter):
    """Adapter for SQLite databases.

    Supports all features of the BaseAdapter interface using the
    built-in sqlite3 module.
    """

    def connect(self) -> None:
        """Establish a connection to the SQLite database.

        The database path is taken from config['database'].
        If the database does not exist, it will be created.
        Uses ':memory:' for in-memory databases.
        """
        db_path = self.config.get("database", ":memory:")
        try:
            self._connection = sqlite3.connect(db_path)
            self._connection.row_factory = sqlite3.Row
            self._connected = True
        except sqlite3.Error as e:
            raise ConnectionError(
                f"Failed to connect to SQLite database '{db_path}': {e}"
            ) from e

    def disconnect(self) -> None:
        """Close the SQLite database connection."""
        if self._connection:
            self._connection.close()
            self._connection = None
            self._connected = False

    def execute(
        self, sql: str, params: Optional[Tuple[Any, ...]] = None
    ) -> QueryResult:
        """Execute a SQL statement.

        Args:
            sql: SQL statement to execute.
            params: Optional parameter tuple.

        Returns:
            QueryResult with execution metadata.
        """
        self._ensure_connected()
        start = time.monotonic()
        cursor = self._connection.cursor()
        try:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            self._connection.commit()
            elapsed = time.monotonic() - start
            return QueryResult(
                rowcount=cursor.rowcount,
                description=cursor.description,
                execution_time=elapsed,
            )
        except sqlite3.Error as e:
            self._connection.rollback()
            raise RuntimeError(f"SQL execution error: {e}") from e

    def query(
        self, sql: str, params: Optional[Tuple[Any, ...]] = None
    ) -> QueryResult:
        """Execute a SELECT query.

        Args:
            sql: SELECT SQL statement.
            params: Optional parameter tuple.

        Returns:
            QueryResult with columns and rows.
        """
        self._ensure_connected()
        start = time.monotonic()
        cursor = self._connection.cursor()
        try:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            elapsed = time.monotonic() - start
            return QueryResult(
                columns=columns,
                rows=[tuple(row) for row in rows],
                rowcount=len(rows),
                description=cursor.description,
                execution_time=elapsed,
            )
        except sqlite3.Error as e:
            raise RuntimeError(f"Query error: {e}") from e

    def get_tables(self) -> List[str]:
        """List all user tables in the SQLite database.

        Returns:
            List of table names.
        """
        result = self.query(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return [row[0] for row in result.rows]

    def get_columns(self, table: str) -> List[ColumnInfo]:
        """Get column information for a SQLite table.

        Args:
            table: Table name.

        Returns:
            List of ColumnInfo objects.
        """
        result = self.query(f'PRAGMA table_info("{table}")')
        columns: List[ColumnInfo] = []
        for row in result.rows:
            cid, name, data_type, notnull, default, pk = row
            is_pk = bool(pk)
            # SQLite returns notnull=0 for INTEGER PRIMARY KEY (auto-managed),
            # but such columns are implicitly NOT NULL
            is_nullable = not int(notnull) if notnull else (not is_pk)
            columns.append(
                ColumnInfo(
                    name=str(name),
                    data_type=str(data_type) if data_type else "",
                    nullable=is_nullable,
                    default=str(default) if default is not None else None,
                    is_primary_key=is_pk,
                )
            )
        return columns

    def get_indexes(self, table: str) -> List[IndexInfo]:
        """Get index information for a SQLite table.

        Args:
            table: Table name.

        Returns:
            List of IndexInfo objects.
        """
        result = self.query(f'PRAGMA index_list("{table}")')
        indexes: List[IndexInfo] = []
        for row in result.rows:
            # PRAGMA index_list returns: (seq, name, unique, origin, partial)
            idx_name = str(row[1])
            is_unique = bool(row[2])
            origin = row[3] if len(row) > 3 else ""
            # Get columns in this index
            idx_cols = self.query(f'PRAGMA index_info("{idx_name}")')
            col_names = [str(r[2]) for r in idx_cols.rows]
            indexes.append(
                IndexInfo(
                    name=str(idx_name),
                    table_name=table,
                    columns=col_names,
                    is_unique=is_unique,
                    index_type="BTREE",
                )
            )
        return indexes

    def get_schema(self, table: str) -> TableSchema:
        """Get complete schema information for a SQLite table.

        Args:
            table: Table name.

        Returns:
            TableSchema with columns, indexes, foreign keys, and CREATE SQL.
        """
        columns = self.get_columns(table)
        indexes = self.get_indexes(table)
        foreign_keys = self._get_foreign_keys(table)
        create_sql_result = self.query(
            f"SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        )
        create_sql = (
            str(create_sql_result.rows[0][0])
            if create_sql_result.rows and create_sql_result.rows[0][0]
            else ""
        )
        return TableSchema(
            name=table,
            columns=columns,
            indexes=indexes,
            foreign_keys=foreign_keys,
            create_sql=create_sql,
        )

    def _get_foreign_keys(self, table: str) -> List[ForeignKeyInfo]:
        """Get foreign key information for a SQLite table.

        Args:
            table: Table name.

        Returns:
            List of ForeignKeyInfo objects.
        """
        try:
            result = self.query(f'PRAGMA foreign_key_list("{table}")')
        except RuntimeError:
            return []
        fks: List[ForeignKeyInfo] = []
        for row in result.rows:
            fk_id, seq, ref_table, from_col, to_col, on_update, on_delete, match = row
            fks.append(
                ForeignKeyInfo(
                    name=f"fk_{table}_{from_col}_{ref_table}_{to_col}",
                    table_name=table,
                    column=str(from_col),
                    ref_table=str(ref_table),
                    ref_column=str(to_col),
                )
            )
        return fks

    def _ensure_connected(self) -> None:
        """Raise an error if not connected to the database."""
        if not self._connected or self._connection is None:
            raise ConnectionError("Not connected to database. Call connect() first.")
