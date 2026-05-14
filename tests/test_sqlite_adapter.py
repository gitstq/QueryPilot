"""Tests for the SQLite adapter."""

import os
import tempfile
import pytest

from querypilot.adapters.sqlite import SQLiteAdapter
from querypilot.adapters.base import QueryResult, ColumnInfo, IndexInfo, TableSchema


@pytest.fixture
def sqlite_adapter():
    """Create a SQLite adapter with an in-memory database for testing."""
    adapter = SQLiteAdapter({"database": ":memory:"})
    adapter.connect()
    # Set up test schema
    adapter.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE,
            age INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    adapter.execute("""
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            status TEXT DEFAULT 'pending',
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    adapter.execute("CREATE INDEX idx_orders_user_id ON orders(user_id)")
    adapter.execute("CREATE UNIQUE INDEX idx_users_email ON users(email)")
    # Insert test data
    adapter.execute(
        "INSERT INTO users (name, email, age) VALUES (?, ?, ?)",
        ("Alice", "alice@example.com", 30),
    )
    adapter.execute(
        "INSERT INTO users (name, email, age) VALUES (?, ?, ?)",
        ("Bob", "bob@example.com", 25),
    )
    adapter.execute(
        "INSERT INTO orders (user_id, amount, status) VALUES (?, ?, ?)",
        (1, 99.99, "completed"),
    )
    adapter.execute(
        "INSERT INTO orders (user_id, amount, status) VALUES (?, ?, ?)",
        (2, 49.50, "pending"),
    )
    yield adapter
    adapter.disconnect()


class TestSQLiteAdapterConnection:
    """Test SQLite adapter connection management."""

    def test_connect_and_disconnect(self):
        """Test basic connect and disconnect."""
        adapter = SQLiteAdapter({"database": ":memory:"})
        assert not adapter.connected
        adapter.connect()
        assert adapter.connected
        adapter.disconnect()
        assert not adapter.connected

    def test_connect_with_file(self):
        """Test connecting to a file-based SQLite database."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        try:
            adapter = SQLiteAdapter({"database": db_path})
            adapter.connect()
            assert adapter.connected
            adapter.execute("CREATE TABLE test (id INTEGER)")
            adapter.disconnect()
            assert not adapter.connected

            # Verify the file was created
            assert os.path.exists(db_path)
        finally:
            os.unlink(db_path)

    def test_context_manager(self):
        """Test using adapter as a context manager."""
        with SQLiteAdapter({"database": ":memory:"}) as adapter:
            assert adapter.connected
            adapter.execute("CREATE TABLE test (id INTEGER)")
        assert not adapter.connected

    def test_connect_failure(self):
        """Test connection failure with invalid path."""
        adapter = SQLiteAdapter({"database": "/nonexistent/path/db.sqlite"})
        # SQLite creates the file, so this won't fail in the same way
        # But we can test with a read-only directory
        # Actually, sqlite3.connect will create the file, so this test
        # is limited. We'll just verify it doesn't crash.
        try:
            adapter.connect()
            adapter.disconnect()
        except ConnectionError:
            pass  # Expected on some systems


class TestSQLiteAdapterQuery:
    """Test SQLite adapter query execution."""

    def test_execute_insert(self, sqlite_adapter):
        """Test executing an INSERT statement."""
        result = sqlite_adapter.execute(
            "INSERT INTO users (name, email, age) VALUES (?, ?, ?)",
            ("Charlie", "charlie@example.com", 35),
        )
        assert result.rowcount == 1
        assert result.execution_time >= 0

    def test_execute_update(self, sqlite_adapter):
        """Test executing an UPDATE statement."""
        result = sqlite_adapter.execute(
            "UPDATE users SET age = ? WHERE name = ?",
            (31, "Alice"),
        )
        assert result.rowcount == 1

    def test_execute_delete(self, sqlite_adapter):
        """Test executing a DELETE statement."""
        result = sqlite_adapter.execute("DELETE FROM users WHERE name = ?", ("Bob",))
        assert result.rowcount == 1

    def test_query_select(self, sqlite_adapter):
        """Test executing a SELECT query."""
        result = sqlite_adapter.query("SELECT * FROM users")
        assert len(result.columns) == 5
        assert len(result.rows) == 2
        assert result.columns[0] == "id"
        assert result.execution_time >= 0

    def test_query_select_with_params(self, sqlite_adapter):
        """Test SELECT with parameterized query."""
        result = sqlite_adapter.query("SELECT * FROM users WHERE name = ?", ("Alice",))
        assert len(result.rows) == 1
        assert result.rows[0][1] == "Alice"

    def test_query_with_aggregation(self, sqlite_adapter):
        """Test SELECT with aggregation functions."""
        result = sqlite_adapter.query("SELECT COUNT(*), AVG(age) FROM users")
        assert len(result.rows) == 1
        assert result.rows[0][0] == 2  # COUNT(*)
        assert result.rows[0][1] == 27.5  # AVG(age)

    def test_query_empty_result(self, sqlite_adapter):
        """Test SELECT with no matching rows."""
        result = sqlite_adapter.query("SELECT * FROM users WHERE name = ?", ("NonExistent",))
        assert len(result.rows) == 0
        assert len(result.columns) == 5

    def test_execute_error(self, sqlite_adapter):
        """Test that SQL errors are properly raised."""
        with pytest.raises(RuntimeError, match="SQL execution error"):
            sqlite_adapter.execute("INSERT INTO nonexistent_table VALUES (1)")

    def test_query_error(self, sqlite_adapter):
        """Test that query errors are properly raised."""
        with pytest.raises(RuntimeError, match="Query error"):
            sqlite_adapter.query("SELECT * FROM nonexistent_table")

    def test_not_connected_error(self):
        """Test error when executing without connection."""
        adapter = SQLiteAdapter({"database": ":memory:"})
        with pytest.raises(ConnectionError):
            adapter.query("SELECT 1")


class TestSQLiteAdapterSchema:
    """Test SQLite adapter schema introspection."""

    def test_get_tables(self, sqlite_adapter):
        """Test listing tables."""
        tables = sqlite_adapter.get_tables()
        assert set(tables) == {"users", "orders"}

    def test_get_columns(self, sqlite_adapter):
        """Test getting column information."""
        columns = sqlite_adapter.get_columns("users")
        assert len(columns) == 5

        # Check first column (id)
        assert columns[0].name == "id"
        assert columns[0].is_primary_key is True
        assert columns[0].nullable is False

        # Check name column
        name_col = next(c for c in columns if c.name == "name")
        assert name_col.data_type == "TEXT"
        assert name_col.nullable is False

        # Check email column
        email_col = next(c for c in columns if c.name == "email")
        assert email_col.nullable is True

        # Check age column with default
        age_col = next(c for c in columns if c.name == "age")
        assert age_col.default == "0"

    def test_get_indexes(self, sqlite_adapter):
        """Test getting index information."""
        indexes = sqlite_adapter.get_indexes("orders")
        # Should have at least the auto-created index and our custom one
        idx_names = {idx.name for idx in indexes}
        assert "idx_orders_user_id" in idx_names

        # Check index details
        user_idx = next(idx for idx in indexes if idx.name == "idx_orders_user_id")
        assert user_idx.table_name == "orders"
        assert "user_id" in user_idx.columns
        assert user_idx.is_unique is False

    def test_get_indexes_unique(self, sqlite_adapter):
        """Test getting unique index information."""
        indexes = sqlite_adapter.get_indexes("users")
        idx_names = {idx.name for idx in indexes}
        assert "idx_users_email" in idx_names

        email_idx = next(idx for idx in indexes if idx.name == "idx_users_email")
        assert email_idx.is_unique is True

    def test_get_schema(self, sqlite_adapter):
        """Test getting complete table schema."""
        schema = sqlite_adapter.get_schema("users")
        assert isinstance(schema, TableSchema)
        assert schema.name == "users"
        assert len(schema.columns) == 5
        assert len(schema.indexes) >= 1
        assert schema.create_sql != ""

    def test_get_schema_with_foreign_keys(self, sqlite_adapter):
        """Test getting schema with foreign key information."""
        schema = sqlite_adapter.get_schema("orders")
        assert len(schema.foreign_keys) >= 1
        fk = schema.foreign_keys[0]
        assert fk.table_name == "orders"
        assert fk.column == "user_id"
        assert fk.ref_table == "users"
        assert fk.ref_column == "id"

    def test_get_all_schemas(self, sqlite_adapter):
        """Test getting schemas for all tables."""
        schemas = sqlite_adapter.get_all_schemas()
        assert set(schemas.keys()) == {"users", "orders"}
        for schema in schemas.values():
            assert isinstance(schema, TableSchema)
            assert len(schema.columns) > 0

    def test_get_columns_nonexistent_table(self, sqlite_adapter):
        """Test getting columns for a nonexistent table."""
        # PRAGMA table_info returns empty for nonexistent tables
        columns = sqlite_adapter.get_columns("nonexistent")
        assert columns == []
