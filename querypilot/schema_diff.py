"""Schema comparison module for QueryPilot.

Compares schemas between two databases and generates migration SQL
to transform the source schema to match the target schema.
"""

from typing import Any, Dict, List, Optional, Tuple

from .adapters.base import (
    BaseAdapter,
    ColumnInfo,
    ForeignKeyInfo,
    IndexInfo,
    TableSchema,
)


class SchemaDifference:
    """Represents a single schema difference."""

    def __init__(
        self,
        diff_type: str,
        table: str,
        description: str,
        migration_sql: str = "",
    ) -> None:
        """Initialize a schema difference.

        Args:
            diff_type: Type of difference ('table_add', 'table_drop',
                       'column_add', 'column_drop', 'column_modify',
                       'index_add', 'index_drop',
                       'fk_add', 'fk_drop').
            table: Table name.
            description: Human-readable description of the difference.
            migration_sql: SQL statement to apply the change.
        """
        self.diff_type = diff_type
        self.table = table
        self.description = description
        self.migration_sql = migration_sql

    def __repr__(self) -> str:
        return f"SchemaDifference({self.diff_type}, {self.table}, {self.description!r})"


class SchemaDiff:
    """Compare schemas between two database adapters.

    Generates a list of differences and corresponding migration SQL
    statements to transform the source schema to match the target.
    """

    def __init__(self, source: BaseAdapter, target: BaseAdapter) -> None:
        """Initialize the schema diff engine.

        Args:
            source: Source database adapter (current state).
            target: Target database adapter (desired state).
        """
        self.source = source
        self.target = target

    def compare(self) -> List[SchemaDifference]:
        """Compare schemas and return a list of differences.

        Returns:
            List of SchemaDifference objects, ordered by type
            (tables first, then columns, indexes, foreign keys).
        """
        differences: List[SchemaDifference] = []

        source_tables = set(self.source.get_tables())
        target_tables = set(self.target.get_tables())

        # Tables to add (in target but not in source)
        for table in sorted(target_tables - source_tables):
            target_schema = self.target.get_schema(table)
            differences.append(
                SchemaDifference(
                    diff_type="table_add",
                    table=table,
                    description=f"Table '{table}' needs to be created",
                    migration_sql=target_schema.create_sql,
                )
            )

        # Tables to drop (in source but not in target)
        for table in sorted(source_tables - target_tables):
            differences.append(
                SchemaDifference(
                    diff_type="table_drop",
                    table=table,
                    description=f"Table '{table}' needs to be dropped",
                    migration_sql=f'DROP TABLE IF EXISTS "{table}";',
                )
            )

        # Compare common tables
        for table in sorted(source_tables & target_tables):
            differences.extend(self._compare_table(table))

        return differences

    def generate_migration(self, differences: Optional[List[SchemaDifference]] = None) -> str:
        """Generate a complete migration SQL script.

        Args:
            differences: Optional pre-computed differences. If None,
                        differences are computed automatically.

        Returns:
            SQL migration script as a string.
        """
        if differences is None:
            differences = self.compare()

        if not differences:
            return "-- No schema differences found.\n"

        lines: List[str] = [
            "-- QueryPilot Schema Migration Script",
            "-- Auto-generated migration to align source with target schema",
            f"-- Total changes: {len(differences)}",
            "",
        ]

        # Group by type for ordered execution
        order = [
            "table_add",
            "table_drop",
            "column_add",
            "column_drop",
            "column_modify",
            "index_add",
            "index_drop",
            "fk_add",
            "fk_drop",
        ]
        grouped: Dict[str, List[SchemaDifference]] = {}
        for diff in differences:
            grouped.setdefault(diff.diff_type, []).append(diff)

        for diff_type in order:
            if diff_type not in grouped:
                continue
            lines.append(f"-- === {diff_type.upper()} ===")
            for diff in grouped[diff_type]:
                lines.append(f"-- {diff.description}")
                if diff.migration_sql:
                    for sql_line in diff.migration_sql.split("\n"):
                        lines.append(sql_line)
                    lines.append("")
            lines.append("")

        return "\n".join(lines)

    def _compare_table(self, table: str) -> List[SchemaDifference]:
        """Compare the schema of a single table between source and target.

        Args:
            table: Table name to compare.

        Returns:
            List of SchemaDifference objects for this table.
        """
        differences: List[SchemaDifference] = []
        source_schema = self.source.get_schema(table)
        target_schema = self.target.get_schema(table)

        # Compare columns
        differences.extend(self._compare_columns(table, source_schema, target_schema))

        # Compare indexes
        differences.extend(self._compare_indexes(table, source_schema, target_schema))

        # Compare foreign keys
        differences.extend(self._compare_foreign_keys(table, source_schema, target_schema))

        return differences

    def _compare_columns(
        self,
        table: str,
        source: TableSchema,
        target: TableSchema,
    ) -> List[SchemaDifference]:
        """Compare columns between source and target table schemas.

        Args:
            table: Table name.
            source: Source table schema.
            target: Target table schema.

        Returns:
            List of column-related SchemaDifference objects.
        """
        differences: List[SchemaDifference] = []

        source_cols = {col.name: col for col in source.columns}
        target_cols = {col.name: col for col in target.columns}

        source_col_names = set(source_cols.keys())
        target_col_names = set(target_cols.keys())

        # Columns to add
        for col_name in sorted(target_col_names - source_col_names):
            col = target_cols[col_name]
            col_def = self._column_to_sql(col)
            differences.append(
                SchemaDifference(
                    diff_type="column_add",
                    table=table,
                    description=f"Column '{col_name}' needs to be added to '{table}'",
                    migration_sql=f'ALTER TABLE "{table}" ADD COLUMN {col_def};',
                )
            )

        # Columns to drop
        for col_name in sorted(source_col_names - target_col_names):
            differences.append(
                SchemaDifference(
                    diff_type="column_drop",
                    table=table,
                    description=f"Column '{col_name}' needs to be dropped from '{table}'",
                    migration_sql=f'ALTER TABLE "{table}" DROP COLUMN "{col_name}";',
                )
            )

        # Columns to modify
        for col_name in sorted(source_col_names & target_col_names):
            src_col = source_cols[col_name]
            tgt_col = target_cols[col_name]
            if self._columns_differ(src_col, tgt_col):
                col_def = self._column_to_sql(tgt_col)
                differences.append(
                    SchemaDifference(
                        diff_type="column_modify",
                        table=table,
                        description=(
                            f"Column '{col_name}' in '{table}' differs: "
                            f"type {src_col.data_type} -> {tgt_col.data_type}, "
                            f"nullable {src_col.nullable} -> {tgt_col.nullable}"
                        ),
                        migration_sql=f'ALTER TABLE "{table}" ALTER COLUMN "{col_name}" TYPE {tgt_col.data_type};',
                    )
                )

        return differences

    def _compare_indexes(
        self,
        table: str,
        source: TableSchema,
        target: TableSchema,
    ) -> List[SchemaDifference]:
        """Compare indexes between source and target table schemas.

        Args:
            table: Table name.
            source: Source table schema.
            target: Target table schema.

        Returns:
            List of index-related SchemaDifference objects.
        """
        differences: List[SchemaDifference] = []

        source_idxs = {idx.name: idx for idx in source.indexes}
        target_idxs = {idx.name: idx for idx in target.indexes}

        source_idx_names = set(source_idxs.keys())
        target_idx_names = set(target_idxs.keys())

        # Indexes to add
        for idx_name in sorted(target_idx_names - source_idx_names):
            idx = target_idxs[idx_name]
            sql = self._index_to_sql(table, idx)
            differences.append(
                SchemaDifference(
                    diff_type="index_add",
                    table=table,
                    description=f"Index '{idx_name}' needs to be created on '{table}'",
                    migration_sql=sql,
                )
            )

        # Indexes to drop
        for idx_name in sorted(source_idx_names - target_idx_names):
            differences.append(
                SchemaDifference(
                    diff_type="index_drop",
                    table=table,
                    description=f"Index '{idx_name}' needs to be dropped from '{table}'",
                    migration_sql=f'DROP INDEX IF EXISTS "{idx_name}";',
                )
            )

        return differences

    def _compare_foreign_keys(
        self,
        table: str,
        source: TableSchema,
        target: TableSchema,
    ) -> List[SchemaDifference]:
        """Compare foreign keys between source and target table schemas.

        Args:
            table: Table name.
            source: Source table schema.
            target: Target table schema.

        Returns:
            List of foreign key-related SchemaDifference objects.
        """
        differences: List[SchemaDifference] = []

        source_fks = {fk.name: fk for fk in source.foreign_keys}
        target_fks = {fk.name: fk for fk in target.foreign_keys}

        source_fk_names = set(source_fks.keys())
        target_fk_names = set(target_fks.keys())

        # Foreign keys to add
        for fk_name in sorted(target_fk_names - source_fk_names):
            fk = target_fks[fk_name]
            sql = (
                f'ALTER TABLE "{table}" ADD CONSTRAINT "{fk_name}" '
                f'FOREIGN KEY ("{fk.column}") REFERENCES "{fk.ref_table}"("{fk.ref_column}");'
            )
            differences.append(
                SchemaDifference(
                    diff_type="fk_add",
                    table=table,
                    description=(
                        f"Foreign key '{fk_name}' needs to be added to '{table}' "
                        f"({fk.column} -> {fk.ref_table}.{fk.ref_column})"
                    ),
                    migration_sql=sql,
                )
            )

        # Foreign keys to drop
        for fk_name in sorted(source_fk_names - target_fk_names):
            differences.append(
                SchemaDifference(
                    diff_type="fk_drop",
                    table=table,
                    description=f"Foreign key '{fk_name}' needs to be dropped from '{table}'",
                    migration_sql=f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{fk_name}";',
                )
            )

        return differences

    @staticmethod
    def _columns_differ(source: ColumnInfo, target: ColumnInfo) -> bool:
        """Check if two columns have different definitions.

        Args:
            source: Source column info.
            target: Target column info.

        Returns:
            True if columns differ significantly.
        """
        # Normalize type comparison (case-insensitive)
        src_type = source.data_type.upper().strip()
        tgt_type = target.data_type.upper().strip()

        if src_type != tgt_type:
            return True
        if source.nullable != target.nullable:
            return True
        # Compare defaults (both None or equal)
        if source.default != target.default:
            return True
        return False

    @staticmethod
    def _column_to_sql(col: ColumnInfo) -> str:
        """Convert a ColumnInfo to a SQL column definition.

        Args:
            col: Column information.

        Returns:
            SQL column definition string.
        """
        parts = [f'"{col.name}"', col.data_type]
        if not col.nullable:
            parts.append("NOT NULL")
        if col.default is not None:
            parts.append(f"DEFAULT {col.default}")
        if col.is_primary_key:
            parts.append("PRIMARY KEY")
        return " ".join(parts)

    @staticmethod
    def _index_to_sql(table: str, idx: IndexInfo) -> str:
        """Convert an IndexInfo to a SQL CREATE INDEX statement.

        Args:
            table: Table name.
            idx: Index information.

        Returns:
            SQL CREATE INDEX statement.
        """
        unique = "UNIQUE " if idx.is_unique else ""
        cols = ", ".join(f'"{c}"' for c in idx.columns)
        return f'CREATE {unique}INDEX IF NOT EXISTS "{idx.name}" ON "{table}" ({cols});'
