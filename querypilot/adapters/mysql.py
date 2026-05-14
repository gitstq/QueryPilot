"""MySQL database adapter.

Requires the `pymysql` package. Provides graceful fallback with
an informative error message if pymysql is not installed.
"""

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

try:
    import pymysql
    _HAS_PYMYSQL = True
except ImportError:
    _HAS_PYMYSQL = False


class MySQLAdapter(BaseAdapter):
    """Adapter for MySQL/MariaDB databases.

    Uses pymysql as the database driver. Connection parameters:
    - host (default: 'localhost')
    - port (default: 3306)
    - user (default: 'root')
    - password (default: '')
    - database (required)
    - charset (default: 'utf8mb4')
    """

    def connect(self) -> None:
        """Establish a connection to the MySQL database.

        Raises:
            ImportError: If pymysql is not installed.
            ConnectionError: If the connection cannot be established.
        """
        if not _HAS_PYMYSQL:
            raise ImportError(
                "pymysql is required for MySQL support. "
                "Install it with: pip install pymysql"
            )
        host = self.config.get("host", "localhost")
        port = int(self.config.get("port", 3306))
        user = self.config.get("user", "root")
        password = self.config.get("password", "")
        database = self.config.get("database", "")
        charset = self.config.get("charset", "utf8mb4")

        try:
            self._connection = pymysql.connect(
                host=host,
                port=port,
                user=user,
                password=password,
                database=database,
                charset=charset,
                cursorclass=pymysql.cursors.Cursor,
                autocommit=True,
            )
            self._connected = True
        except pymysql.Error as e:
            raise ConnectionError(
                f"Failed to connect to MySQL at {host}:{port}: {e}"
            ) from e

    def disconnect(self) -> None:
        """Close the MySQL database connection."""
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
            cursor.execute(sql, params)
            elapsed = time.monotonic() - start
            return QueryResult(
                rowcount=cursor.rowcount,
                description=cursor.description,
                execution_time=elapsed,
            )
        except pymysql.Error as e:
            raise RuntimeError(f"SQL execution error: {e}") from e
        finally:
            cursor.close()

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
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            elapsed = time.monotonic() - start
            return QueryResult(
                columns=columns,
                rows=rows,
                rowcount=len(rows),
                description=cursor.description,
                execution_time=elapsed,
            )
        except pymysql.Error as e:
            raise RuntimeError(f"Query error: {e}") from e
        finally:
            cursor.close()

    def get_tables(self) -> List[str]:
        """List all tables in the MySQL database.

        Returns:
            List of table names.
        """
        database = self.config.get("database", "")
        result = self.query(
            "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
            "WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME",
            (database,),
        )
        return [row[0] for row in result.rows]

    def get_columns(self, table: str) -> List[ColumnInfo]:
        """Get column information for a MySQL table.

        Args:
            table: Table name.

        Returns:
            List of ColumnInfo objects.
        """
        database = self.config.get("database", "")
        result = self.query(
            "SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, "
            "COLUMN_KEY, EXTRA "
            "FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s ORDER BY ORDINAL_POSITION",
            (database, table),
        )
        columns: List[ColumnInfo] = []
        for row in result.rows:
            col_name, col_type, is_nullable, col_default, col_key, extra = row
            columns.append(
                ColumnInfo(
                    name=str(col_name),
                    data_type=str(col_type),
                    nullable=is_nullable == "YES",
                    default=str(col_default) if col_default is not None else None,
                    is_primary_key=col_key == "PRI",
                    extra=str(extra) if extra else "",
                )
            )
        return columns

    def get_indexes(self, table: str) -> List[IndexInfo]:
        """Get index information for a MySQL table.

        Args:
            table: Table name.

        Returns:
            List of IndexInfo objects.
        """
        database = self.config.get("database", "")
        result = self.query(
            "SELECT INDEX_NAME, COLUMN_NAME, NON_UNIQUE, INDEX_TYPE "
            "FROM INFORMATION_SCHEMA.STATISTICS "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s "
            "ORDER BY INDEX_NAME, SEQ_IN_INDEX",
            (database, table),
        )
        index_map: Dict[str, IndexInfo] = {}
        for row in result.rows:
            idx_name, col_name, non_unique, idx_type = row
            if idx_name not in index_map:
                index_map[idx_name] = IndexInfo(
                    name=str(idx_name),
                    table_name=table,
                    columns=[],
                    is_unique=not bool(non_unique),
                    index_type=str(idx_type),
                )
            index_map[idx_name].columns.append(str(col_name))
        return list(index_map.values())

    def get_schema(self, table: str) -> TableSchema:
        """Get complete schema information for a MySQL table.

        Args:
            table: Table name.

        Returns:
            TableSchema with columns, indexes, foreign keys, and CREATE SQL.
        """
        columns = self.get_columns(table)
        indexes = self.get_indexes(table)
        foreign_keys = self._get_foreign_keys(table)
        create_sql_result = self.query(f"SHOW CREATE TABLE `{table}`")
        create_sql = ""
        if create_sql_result.rows:
            create_sql = str(create_sql_result.rows[0][1])
        return TableSchema(
            name=table,
            columns=columns,
            indexes=indexes,
            foreign_keys=foreign_keys,
            create_sql=create_sql,
        )

    def _get_foreign_keys(self, table: str) -> List[ForeignKeyInfo]:
        """Get foreign key information for a MySQL table.

        Args:
            table: Table name.

        Returns:
            List of ForeignKeyInfo objects.
        """
        database = self.config.get("database", "")
        result = self.query(
            "SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, "
            "REFERENCED_COLUMN_NAME "
            "FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s "
            "AND REFERENCED_TABLE_NAME IS NOT NULL",
            (database, table),
        )
        fks: List[ForeignKeyInfo] = []
        for row in result.rows:
            fk_name, col_name, ref_table, ref_col = row
            fks.append(
                ForeignKeyInfo(
                    name=str(fk_name),
                    table_name=table,
                    column=str(col_name),
                    ref_table=str(ref_table),
                    ref_column=str(ref_col),
                )
            )
        return fks

    def _ensure_connected(self) -> None:
        """Raise an error if not connected to the database."""
        if not self._connected or self._connection is None:
            raise ConnectionError("Not connected to database. Call connect() first.")
