"""PostgreSQL database adapter.

Requires `psycopg2` or `psycopg3` (psycopg). Provides graceful
fallback with an informative error message if neither is installed.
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
    import psycopg
    _HAS_PSYCOPG = True
    _PSYCOPG_VERSION = 3
except ImportError:
    try:
        import psycopg2
        _HAS_PSYCOPG = True
        _PSYCOPG_VERSION = 2
    except ImportError:
        _HAS_PSYCOPG = False
        _PSYCOPG_VERSION = 0


class PostgreSQLAdapter(BaseAdapter):
    """Adapter for PostgreSQL databases.

    Uses psycopg (v3) or psycopg2 as the database driver.
    Connection parameters:
    - host (default: 'localhost')
    - port (default: 5432)
    - user (default: 'postgres')
    - password (default: '')
    - database (required)
    """

    def connect(self) -> None:
        """Establish a connection to the PostgreSQL database.

        Raises:
            ImportError: If neither psycopg nor psycopg2 is installed.
            ConnectionError: If the connection cannot be established.
        """
        if not _HAS_PSYCOPG:
            raise ImportError(
                "psycopg (or psycopg2) is required for PostgreSQL support. "
                "Install it with: pip install psycopg[binary]"
            )
        host = self.config.get("host", "localhost")
        port = int(self.config.get("port", 5432))
        user = self.config.get("user", "postgres")
        password = self.config.get("password", "")
        database = self.config.get("database", "")

        try:
            if _PSYCOPG_VERSION == 3:
                self._connection = psycopg.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    dbname=database,
                    autocommit=True,
                )
            else:
                self._connection = psycopg2.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    database=database,
                )
                self._connection.autocommit = True
            self._connected = True
        except Exception as e:
            raise ConnectionError(
                f"Failed to connect to PostgreSQL at {host}:{port}: {e}"
            ) from e

    def disconnect(self) -> None:
        """Close the PostgreSQL database connection."""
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
        except Exception as e:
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
        except Exception as e:
            raise RuntimeError(f"Query error: {e}") from e
        finally:
            cursor.close()

    def get_tables(self) -> List[str]:
        """List all tables in the PostgreSQL database.

        Returns:
            List of table names (user tables only, excluding system catalogs).
        """
        result = self.query(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
            "ORDER BY table_name"
        )
        return [row[0] for row in result.rows]

    def get_columns(self, table: str) -> List[ColumnInfo]:
        """Get column information for a PostgreSQL table.

        Args:
            table: Table name.

        Returns:
            List of ColumnInfo objects.
        """
        result = self.query(
            "SELECT column_name, data_type, is_nullable, column_default, "
            "character_maximum_length, numeric_precision, numeric_scale "
            "FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s "
            "ORDER BY ordinal_position",
            (table,),
        )
        columns: List[ColumnInfo] = []
        for row in result.rows:
            col_name, data_type, is_nullable, col_default, char_len, num_prec, num_scale = row
            # Build a full type string
            full_type = str(data_type)
            if char_len:
                full_type = f"{data_type}({char_len})"
            elif num_prec is not None and data_type in (
                "numeric", "decimal", "real", "double precision"
            ):
                if num_scale and int(num_scale) > 0:
                    full_type = f"{data_type}({num_prec},{num_scale})"
                elif num_prec:
                    full_type = f"{data_type}({num_prec})"

            # Check if primary key
            pk_result = self.query(
                "SELECT a.attname FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
                "WHERE i.indrelid = %s::regclass AND i.indisprimary",
                (table,),
            )
            pk_columns = {r[0] for r in pk_result.rows}

            columns.append(
                ColumnInfo(
                    name=str(col_name),
                    data_type=full_type,
                    nullable=is_nullable == "YES",
                    default=str(col_default) if col_default is not None else None,
                    is_primary_key=col_name in pk_columns,
                )
            )
        return columns

    def get_indexes(self, table: str) -> List[IndexInfo]:
        """Get index information for a PostgreSQL table.

        Args:
            table: Table name.

        Returns:
            List of IndexInfo objects.
        """
        result = self.query(
            "SELECT i.relname as index_name, "
            "array_agg(a.attname ORDER BY k.n) as columns, "
            "ix.indisunique as is_unique, "
            "am.amname as index_type "
            "FROM pg_index ix "
            "JOIN pg_class t ON t.oid = ix.indrelid "
            "JOIN pg_class i ON i.oid = ix.indexrelid "
            "JOIN pg_am am ON am.oid = i.relam "
            "CROSS JOIN LATERAL unnest(ix.indkey) WITH ORDINALITY AS k(attnum, n) "
            "JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum "
            "WHERE t.relname = %s AND t.relnamespace = 'public'::regnamespace "
            "GROUP BY i.relname, ix.indisunique, am.amname "
            "ORDER BY i.relname",
            (table,),
        )
        indexes: List[IndexInfo] = []
        for row in result.rows:
            idx_name, columns, is_unique, idx_type = row
            indexes.append(
                IndexInfo(
                    name=str(idx_name),
                    table_name=table,
                    columns=list(columns) if columns else [],
                    is_unique=bool(is_unique),
                    index_type=str(idx_type) if idx_type else "BTREE",
                )
            )
        return indexes

    def get_schema(self, table: str) -> TableSchema:
        """Get complete schema information for a PostgreSQL table.

        Args:
            table: Table name.

        Returns:
            TableSchema with columns, indexes, foreign keys, and CREATE SQL.
        """
        columns = self.get_columns(table)
        indexes = self.get_indexes(table)
        foreign_keys = self._get_foreign_keys(table)
        create_sql = self._get_create_sql(table)
        return TableSchema(
            name=table,
            columns=columns,
            indexes=indexes,
            foreign_keys=foreign_keys,
            create_sql=create_sql,
        )

    def _get_foreign_keys(self, table: str) -> List[ForeignKeyInfo]:
        """Get foreign key information for a PostgreSQL table.

        Args:
            table: Table name.

        Returns:
            List of ForeignKeyInfo objects.
        """
        result = self.query(
            "SELECT tc.constraint_name, kcu.column_name, "
            "ccu.table_name AS foreign_table_name, "
            "ccu.column_name AS foreign_column_name "
            "FROM information_schema.table_constraints AS tc "
            "JOIN information_schema.key_column_usage AS kcu "
            "ON tc.constraint_name = kcu.constraint_name "
            "AND tc.table_schema = kcu.table_schema "
            "JOIN information_schema.constraint_column_usage AS ccu "
            "ON ccu.constraint_name = tc.constraint_name "
            "AND ccu.table_schema = tc.table_schema "
            "WHERE tc.constraint_type = 'FOREIGN KEY' "
            "AND tc.table_schema = 'public' "
            "AND tc.table_name = %s",
            (table,),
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

    def _get_create_sql(self, table: str) -> str:
        """Generate CREATE TABLE statement for a PostgreSQL table.

        Args:
            table: Table name.

        Returns:
            CREATE TABLE SQL string.
        """
        columns = self.get_columns(table)
        if not columns:
            return ""
        lines: List[str] = [f'CREATE TABLE "{table}" (']
        col_defs: List[str] = []
        for col in columns:
            col_def = f'    "{col.name}" {col.data_type}'
            if not col.nullable:
                col_def += " NOT NULL"
            if col.default is not None:
                col_def += f" DEFAULT {col.default}"
            if col.is_primary_key:
                col_def += " PRIMARY KEY"
            col_defs.append(col_def)
        lines.append(",\n".join(col_defs))
        lines.append(");")
        return "\n".join(lines)

    def _ensure_connected(self) -> None:
        """Raise an error if not connected to the database."""
        if not self._connected or self._connection is None:
            raise ConnectionError("Not connected to database. Call connect() first.")
