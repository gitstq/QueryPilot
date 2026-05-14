"""Abstract base adapter for database connections.

All database adapters must inherit from BaseAdapter and implement
the required methods. This provides a uniform interface for
interacting with different database backends.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class ColumnInfo:
    """Information about a database column."""

    name: str
    data_type: str
    nullable: bool = True
    default: Optional[str] = None
    is_primary_key: bool = False
    extra: str = ""


@dataclass
class IndexInfo:
    """Information about a database index."""

    name: str
    table_name: str
    columns: List[str] = field(default_factory=list)
    is_unique: bool = False
    index_type: str = "BTREE"


@dataclass
class ForeignKeyInfo:
    """Information about a foreign key constraint."""

    name: str
    table_name: str
    column: str
    ref_table: str
    ref_column: str


@dataclass
class TableSchema:
    """Complete schema information for a database table."""

    name: str
    columns: List[ColumnInfo] = field(default_factory=list)
    indexes: List[IndexInfo] = field(default_factory=list)
    foreign_keys: List[ForeignKeyInfo] = field(default_factory=list)
    create_sql: str = ""


@dataclass
class QueryResult:
    """Result of a database query."""

    columns: List[str] = field(default_factory=list)
    rows: List[Tuple[Any, ...]] = field(default_factory=list)
    rowcount: int = 0
    description: Optional[str] = None
    execution_time: float = 0.0


class BaseAdapter(ABC):
    """Abstract base class for database adapters.

    Subclasses must implement all abstract methods to provide
    database-specific functionality.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        """Initialize the adapter with connection configuration.

        Args:
            config: Dictionary of connection parameters. Common keys include
                    'host', 'port', 'user', 'password', 'database'.
        """
        self.config = config
        self._connection: Any = None
        self._connected: bool = False

    @property
    def connected(self) -> bool:
        """Return whether the adapter is currently connected."""
        return self._connected

    @property
    def connection(self) -> Any:
        """Return the underlying database connection object."""
        return self._connection

    @abstractmethod
    def connect(self) -> None:
        """Establish a connection to the database.

        Raises:
            ConnectionError: If the connection cannot be established.
        """

    @abstractmethod
    def disconnect(self) -> None:
        """Close the database connection."""

    @abstractmethod
    def execute(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> QueryResult:
        """Execute a SQL statement and return the result.

        Args:
            sql: SQL statement to execute.
            params: Optional tuple of parameter values.

        Returns:
            QueryResult containing columns, rows, and metadata.
        """

    @abstractmethod
    def query(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> QueryResult:
        """Execute a SELECT query and return results.

        Args:
            sql: SELECT SQL statement.
            params: Optional tuple of parameter values.

        Returns:
            QueryResult containing columns, rows, and metadata.
        """

    @abstractmethod
    def get_tables(self) -> List[str]:
        """List all tables in the database.

        Returns:
            List of table names.
        """

    @abstractmethod
    def get_columns(self, table: str) -> List[ColumnInfo]:
        """Get column information for a specific table.

        Args:
            table: Table name.

        Returns:
            List of ColumnInfo objects.
        """

    @abstractmethod
    def get_indexes(self, table: str) -> List[IndexInfo]:
        """Get index information for a specific table.

        Args:
            table: Table name.

        Returns:
            List of IndexInfo objects.
        """

    @abstractmethod
    def get_schema(self, table: str) -> TableSchema:
        """Get complete schema information for a specific table.

        Args:
            table: Table name.

        Returns:
            TableSchema with columns, indexes, and foreign keys.
        """

    def get_all_schemas(self) -> Dict[str, TableSchema]:
        """Get schema information for all tables.

        Returns:
            Dictionary mapping table names to their TableSchema.
        """
        schemas: Dict[str, TableSchema] = {}
        for table in self.get_tables():
            schemas[table] = self.get_schema(table)
        return schemas

    def __enter__(self) -> "BaseAdapter":
        """Context manager entry - connect to the database."""
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit - disconnect from the database."""
        self.disconnect()
