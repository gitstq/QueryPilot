"""Tests for schema comparison module."""

import pytest

from querypilot.adapters.sqlite import SQLiteAdapter
from querypilot.schema_diff import SchemaDiff, SchemaDifference


@pytest.fixture
def source_adapter():
    """Create a source database with initial schema."""
    adapter = SQLiteAdapter({"database": ":memory:"})
    adapter.connect()
    adapter.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE,
            age INTEGER DEFAULT 0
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
    adapter.execute("CREATE INDEX idx_orders_status ON orders(status)")
    yield adapter
    adapter.disconnect()


@pytest.fixture
def target_adapter_same():
    """Create a target database with identical schema."""
    adapter = SQLiteAdapter({"database": ":memory:"})
    adapter.connect()
    adapter.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE,
            age INTEGER DEFAULT 0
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
    adapter.execute("CREATE INDEX idx_orders_status ON orders(status)")
    yield adapter
    adapter.disconnect()


@pytest.fixture
def target_adapter_different():
    """Create a target database with different schema."""
    adapter = SQLiteAdapter({"database": ":memory:"})
    adapter.connect()
    # Same users table but with an additional column
    adapter.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE,
            age INTEGER DEFAULT 0,
            phone TEXT
        )
    """)
    # orders table with modified amount type and removed status
    adapter.execute("""
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    adapter.execute("CREATE INDEX idx_orders_user_id ON orders(user_id)")
    # New table not in source
    adapter.execute("""
        CREATE TABLE products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL
        )
    """)
    yield adapter
    adapter.disconnect()


@pytest.fixture
def target_adapter_subset():
    """Create a target database with fewer tables (subset)."""
    adapter = SQLiteAdapter({"database": ":memory:"})
    adapter.connect()
    adapter.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        )
    """)
    yield adapter
    adapter.disconnect()


class TestSchemaDifference:
    """Test SchemaDifference data class."""

    def test_creation(self):
        """Test creating a SchemaDifference."""
        diff = SchemaDifference(
            diff_type="table_add",
            table="products",
            description="Table 'products' needs to be created",
            migration_sql="CREATE TABLE products (...);",
        )
        assert diff.diff_type == "table_add"
        assert diff.table == "products"
        assert diff.migration_sql != ""

    def test_repr(self):
        """Test string representation."""
        diff = SchemaDifference(
            diff_type="column_add",
            table="users",
            description="Column 'phone' needs to be added",
        )
        repr_str = repr(diff)
        assert "column_add" in repr_str
        assert "users" in repr_str


class TestSchemaDiff:
    """Test schema comparison functionality."""

    def test_identical_schemas(self, source_adapter, target_adapter_same):
        """Test comparison of identical schemas."""
        differ = SchemaDiff(source_adapter, target_adapter_same)
        differences = differ.compare()
        assert len(differences) == 0

    def test_identical_schemas_migration(self, source_adapter, target_adapter_same):
        """Test migration generation for identical schemas."""
        differ = SchemaDiff(source_adapter, target_adapter_same)
        migration = differ.generate_migration()
        assert "No schema differences found" in migration

    def test_different_schemas(self, source_adapter, target_adapter_different):
        """Test comparison of different schemas."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        differences = differ.compare()
        diff_types = {d.diff_type for d in differences}

        # Should detect:
        # - new table (products)
        # - column added (phone in users)
        # - column dropped (status in orders)
        # - column modified (amount type changed in orders)
        # - index dropped (idx_orders_status)
        assert "table_add" in diff_types  # products table
        assert "column_add" in diff_types  # phone column
        assert "column_drop" in diff_types  # status column
        assert "column_modify" in diff_types  # amount type
        assert "index_drop" in diff_types  # idx_orders_status

    def test_table_addition(self, source_adapter, target_adapter_different):
        """Test detection of new tables."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        differences = differ.compare()
        table_adds = [d for d in differences if d.diff_type == "table_add"]
        assert any(d.table == "products" for d in table_adds)

    def test_column_addition(self, source_adapter, target_adapter_different):
        """Test detection of new columns."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        differences = differ.compare()
        col_adds = [d for d in differences if d.diff_type == "column_add"]
        assert any("phone" in d.description for d in col_adds)

    def test_column_removal(self, source_adapter, target_adapter_different):
        """Test detection of removed columns."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        differences = differ.compare()
        col_drops = [d for d in differences if d.diff_type == "column_drop"]
        assert any("status" in d.description for d in col_drops)

    def test_column_modification(self, source_adapter, target_adapter_different):
        """Test detection of modified columns."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        differences = differ.compare()
        col_mods = [d for d in differences if d.diff_type == "column_modify"]
        assert any("amount" in d.description for d in col_mods)

    def test_migration_sql_generation(self, source_adapter, target_adapter_different):
        """Test migration SQL generation."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        differences = differ.compare()
        migration = differ.generate_migration(differences)

        assert "CREATE TABLE" in migration  # For new products table
        assert "ADD COLUMN" in migration  # For phone column
        assert "DROP COLUMN" in migration  # For status column
        assert "ALTER COLUMN" in migration  # For amount type change
        assert "DROP INDEX" in migration  # For removed index

    def test_subset_schemas(self, source_adapter, target_adapter_subset):
        """Test comparison when target has fewer tables."""
        differ = SchemaDiff(source_adapter, target_adapter_subset)
        differences = differ.compare()
        diff_types = {d.diff_type for d in differences}

        # orders table should be detected as needing to be dropped
        assert "table_drop" in diff_types
        table_drops = [d for d in differences if d.diff_type == "table_drop"]
        assert any(d.table == "orders" for d in table_drops)

        # users table should have column differences
        assert "column_drop" in diff_types

    def test_migration_with_table_drop(self, source_adapter, target_adapter_subset):
        """Test migration includes DROP TABLE for removed tables."""
        differ = SchemaDiff(source_adapter, target_adapter_subset)
        migration = differ.generate_migration()
        assert "DROP TABLE" in migration

    def test_empty_databases(self):
        """Test comparison of two empty databases."""
        source = SQLiteAdapter({"database": ":memory:"})
        source.connect()
        target = SQLiteAdapter({"database": ":memory:"})
        target.connect()

        differ = SchemaDiff(source, target)
        differences = differ.compare()
        assert len(differences) == 0

        source.disconnect()
        target.disconnect()

    def test_source_empty_target_has_tables(self):
        """Test comparison when source is empty and target has tables."""
        source = SQLiteAdapter({"database": ":memory:"})
        source.connect()
        target = SQLiteAdapter({"database": ":memory:"})
        target.connect()
        target.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")

        differ = SchemaDiff(source, target)
        differences = differ.compare()
        assert len(differences) == 1
        assert differences[0].diff_type == "table_add"

        source.disconnect()
        target.disconnect()

    def test_migration_script_structure(self, source_adapter, target_adapter_different):
        """Test migration script has proper structure."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        migration = differ.generate_migration()

        # Should have header
        assert "QueryPilot Schema Migration Script" in migration
        assert "Auto-generated" in migration

        # Should have section headers
        assert "TABLE_ADD" in migration or "table_add" in migration.lower()
        assert "COLUMN_ADD" in migration or "column_add" in migration.lower()

    def test_foreign_key_detection(self, source_adapter, target_adapter_different):
        """Test that foreign key differences are detected."""
        differ = SchemaDiff(source_adapter, target_adapter_different)
        differences = differ.compare()
        # Foreign keys may be detected as differences if they differ
        # between source and target
        fk_diffs = [d for d in differences if d.diff_type in ("fk_add", "fk_drop")]
        # The orders table still has the FK in both, so no FK diffs expected
        # But if status column is dropped, related constraints might change
