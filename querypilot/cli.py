"""Command-line interface for QueryPilot.

Parses command-line arguments and dispatches to the appropriate mode:
- Interactive REPL mode (default)
- Batch execution mode (-f flag)
- Schema comparison mode (--diff flag)
- Connection management (--save, --list-connections flags)
"""

import argparse
import sys
from typing import List, Optional

from . import __version__
from .connection import ConnectionManager
from .formatter import get_formatter
from .repl import REPL
from .schema_diff import SchemaDiff
from .utils import (
    Colors,
    enable_color,
    get_history_file,
    highlight_sql,
    is_terminal,
    read_sql_file,
    style_bold,
    style_cyan,
    style_dim,
    style_green,
    style_red,
    style_yellow,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for QueryPilot CLI.

    Returns:
        Configured ArgumentParser instance.
    """
    parser = argparse.ArgumentParser(
        prog="querypilot",
        description="QueryPilot - A lightweight terminal multi-database intelligent query engine.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  querypilot                              # Start interactive REPL with SQLite
  querypilot -d mydb.sqlite               # Connect to SQLite database
  querypilot -t mysql -n myconn           # Connect to saved MySQL connection
  querypilot -f query.sql                 # Execute SQL file
  querypilot -f query.sql --format json   # Execute SQL file, output as JSON
  querypilot --save myconn -t sqlite -d db.sqlite
  querypilot --list-connections
  querypilot --diff source_conn target_conn

Database Types: sqlite, mysql, postgresql
""",
    )

    parser.add_argument(
        "-v", "--version",
        action="version",
        version=f"QueryPilot {__version__}",
    )

    # Connection options
    parser.add_argument(
        "-t", "--type",
        dest="db_type",
        choices=["sqlite", "mysql", "postgresql"],
        default="sqlite",
        help="Database type (default: sqlite)",
    )

    parser.add_argument(
        "-n", "--name",
        dest="connection_name",
        help="Saved connection name to use",
    )

    parser.add_argument(
        "-d", "--database",
        help="Database name or file path (for SQLite)",
    )

    parser.add_argument(
        "--host",
        default="localhost",
        help="Database host (default: localhost)",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Database port (default: SQLite=0, MySQL=3306, PostgreSQL=5432)",
    )

    parser.add_argument(
        "-u", "--user",
        help="Database user",
    )

    parser.add_argument(
        "-p", "--password",
        help="Database password",
    )

    # Execution options
    parser.add_argument(
        "-f", "--file",
        dest="sql_file",
        help="SQL file to execute (batch mode)",
    )

    parser.add_argument(
        "--format",
        dest="output_format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format (default: table)",
    )

    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colored output",
    )

    # Connection management
    parser.add_argument(
        "--save",
        metavar="NAME",
        help="Save current connection with the given name",
    )

    parser.add_argument(
        "--list-connections",
        action="store_true",
        help="List all saved connections",
    )

    parser.add_argument(
        "--delete-connection",
        metavar="NAME",
        help="Delete a saved connection",
    )

    # Schema comparison
    parser.add_argument(
        "--diff",
        nargs=2,
        metavar=("SOURCE", "TARGET"),
        help="Compare schemas between two saved connections",
    )

    return parser


def _build_config(args: argparse.Namespace) -> dict:
    """Build a connection config dictionary from CLI arguments.

    Args:
        args: Parsed CLI arguments.

    Returns:
        Connection configuration dictionary.
    """
    config: dict = {}

    if args.database:
        config["database"] = args.database

    if args.host:
        config["host"] = args.host

    if args.port:
        config["port"] = args.port

    if args.user:
        config["user"] = args.user

    if args.password:
        config["password"] = args.password

    # Set default ports by database type
    if "port" not in config or config["port"] == 0:
        if args.db_type == "mysql":
            config["port"] = 3306
        elif args.db_type == "postgresql":
            config["port"] = 5432

    return config


def _execute_batch(adapter, sql_content: str, formatter) -> bool:
    """Execute SQL content in batch mode.

    Splits SQL by semicolons and executes each statement.

    Args:
        adapter: Connected database adapter.
        sql_content: SQL content to execute.
        formatter: Output formatter.

    Returns:
        True if all statements executed successfully.
    """
    import re
    # Split by semicolons, but be careful with strings
    statements = re.split(r';\s*\n', sql_content)
    statements = [s.strip() for s in statements if s.strip()]

    success = True
    for i, sql in enumerate(statements, 1):
        # Skip comments
        if sql.startswith("--") or sql.startswith("/*"):
            continue

        print(style_dim(f"-- Statement {i}/{len(statements)}"))
        print(highlight_sql(sql))
        print()

        try:
            upper_sql = sql.upper().strip()
            is_query = any(
                upper_sql.startswith(kw)
                for kw in ("SELECT", "EXPLAIN", "WITH", "SHOW", "DESCRIBE", "PRAGMA")
            )

            if is_query:
                result = adapter.query(sql)
            else:
                result = adapter.execute(sql)

            output = formatter.format(result)
            print(output)

            stats = formatter.format_stats(result)
            if stats:
                print(style_dim(f"  {stats}"))
            print()

        except Exception as e:
            print(style_red(f"  Error executing statement {i}: {e}"))
            print()
            success = False

    return success


def main(argv: Optional[List[str]] = None) -> int:
    """Main entry point for the QueryPilot CLI.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Exit code (0 for success, non-zero for errors).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    # Handle color settings
    if args.no_color or not is_terminal():
        enable_color(False)

    # Handle --version (already handled by argparse, but just in case)
    # Handle --list-connections
    if args.list_connections:
        manager = ConnectionManager()
        manager.print_connections()
        return 0

    # Handle --delete-connection
    if args.delete_connection:
        manager = ConnectionManager()
        if manager.delete_connection(args.delete_connection):
            print(style_green(f"Connection '{args.delete_connection}' deleted."))
        else:
            print(style_red(f"Connection '{args.delete_connection}' not found."))
        return 0

    # Handle --diff (schema comparison)
    if args.diff:
        source_name, target_name = args.diff
        manager = ConnectionManager()
        try:
            source_adapter = manager.create_adapter(source_name)
            target_adapter = manager.create_adapter(target_name)
        except (ValueError, ConnectionError) as e:
            print(style_red(f"Error: {e}"))
            return 1

        differ = SchemaDiff(source_adapter, target_adapter)
        differences = differ.compare()

        if not differences:
            print(style_green("No schema differences found."))
            return 0

        print(style_bold(f"Schema differences ({len(differences)}):"))
        print()
        for diff in differences:
            icon = {
                "table_add": "+",
                "table_drop": "-",
                "column_add": "+",
                "column_drop": "-",
                "column_modify": "~",
                "index_add": "+",
                "index_drop": "-",
                "fk_add": "+",
                "fk_drop": "-",
            }.get(diff.diff_type, "?")

            color = style_green if icon == "+" else style_red if icon == "-" else style_yellow
            print(f"  {color(f'[{icon}]')} {diff.description}")

        print()
        migration = differ.generate_migration(differences)
        print(style_bold("Migration SQL:"))
        print(style_dim("-" * 40))
        print(migration)

        source_adapter.disconnect()
        target_adapter.disconnect()
        return 0

    # Build connection config
    manager = ConnectionManager()
    config = _build_config(args)

    # Use saved connection if name is provided
    if args.connection_name:
        saved_config = manager.get_connection(args.connection_name)
        if saved_config is None:
            print(style_red(f"Connection '{args.connection_name}' not found."))
            print(style_dim("Use --list-connections to see available connections."))
            return 1
        db_type = saved_config.pop("type", args.db_type)
        config = saved_config
    else:
        db_type = args.db_type

    # Save connection if requested
    if args.save:
        if manager.save_connection(args.save, db_type, config, overwrite=True):
            print(style_green(f"Connection '{args.save}' saved."))
        else:
            print(style_red(f"Failed to save connection '{args.save}'."))
            return 1

    # Ensure we have at least a database name for SQLite
    if db_type == "sqlite" and not config.get("database"):
        config["database"] = ":memory:"

    # Create adapter and connect
    try:
        adapter = manager.create_adapter(name="", db_type=db_type, config=config)
    except (ValueError, ConnectionError, ImportError) as e:
        print(style_red(f"Connection error: {e}"))
        return 1

    # Create formatter
    formatter = get_formatter(args.output_format)

    # Batch mode: execute SQL file
    if args.sql_file:
        try:
            sql_content = read_sql_file(args.sql_file)
        except (FileNotFoundError, IOError) as e:
            print(style_red(str(e)))
            adapter.disconnect()
            return 1

        success = _execute_batch(adapter, sql_content, formatter)
        adapter.disconnect()
        return 0 if success else 1

    # Interactive REPL mode
    history_file = str(get_history_file())
    repl = REPL(adapter, formatter, history_file=history_file)
    repl.run()

    adapter.disconnect()
    return 0
