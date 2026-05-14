"""Database adapters package.

Provides adapter classes for different database backends:
- SQLiteAdapter: Built-in SQLite support (no external deps)
- MySQLAdapter: MySQL/MariaDB via pymysql
- PostgreSQLAdapter: PostgreSQL via psycopg/psycopg2
"""

from .base import (
    BaseAdapter,
    ColumnInfo,
    ForeignKeyInfo,
    IndexInfo,
    QueryResult,
    TableSchema,
)
from .sqlite import SQLiteAdapter
from .mysql import MySQLAdapter
from .postgres import PostgreSQLAdapter

__all__ = [
    "BaseAdapter",
    "ColumnInfo",
    "ForeignKeyInfo",
    "IndexInfo",
    "QueryResult",
    "TableSchema",
    "SQLiteAdapter",
    "MySQLAdapter",
    "PostgreSQLAdapter",
]
