"""Connection manager for QueryPilot.

Handles saving, loading, and managing named database connections.
Passwords are stored using XOR + Base64 encryption.
"""

import json
from typing import Any, Dict, List, Optional

from .adapters.base import BaseAdapter
from .adapters.sqlite import SQLiteAdapter
from .adapters.mysql import MySQLAdapter
from .adapters.postgres import PostgreSQLAdapter
from .utils import (
    decrypt_password,
    encrypt_password,
    get_connections_file,
    load_json_config,
    save_json_config,
    style_bold,
    style_green,
    style_red,
    style_yellow,
)


# Mapping of database type to adapter class
ADAPTER_MAP: Dict[str, type] = {
    "sqlite": SQLiteAdapter,
    "mysql": MySQLAdapter,
    "postgresql": PostgreSQLAdapter,
    "postgres": PostgreSQLAdapter,
}


class ConnectionManager:
    """Manages named database connections.

    Connections are saved to ~/.querypilot/connections.json with
    encrypted passwords. Supports listing, saving, loading, and
    deleting named connections.
    """

    def __init__(self) -> None:
        """Initialize the connection manager."""
        self._connections: Dict[str, Dict[str, Any]] = {}
        self._load_connections()

    def _load_connections(self) -> None:
        """Load saved connections from the config file."""
        try:
            data = load_json_config(str(get_connections_file()))
            self._connections = data.get("connections", {})
        except (json.JSONDecodeError, OSError):
            self._connections = {}

    def _save_connections(self) -> None:
        """Save connections to the config file."""
        save_json_config(
            str(get_connections_file()),
            {"connections": self._connections},
        )

    def list_connections(self) -> List[str]:
        """List all saved connection names.

        Returns:
            Sorted list of connection names.
        """
        return sorted(self._connections.keys())

    def get_connection(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a saved connection configuration.

        Args:
            name: Connection name.

        Returns:
            Connection config dictionary, or None if not found.
        """
        conn = self._connections.get(name)
        if conn is None:
            return None
        # Decrypt password
        config = dict(conn)
        if "password" in config and config["password"]:
            config["password"] = decrypt_password(config["password"])
        return config

    def save_connection(
        self,
        name: str,
        db_type: str,
        config: Dict[str, Any],
        overwrite: bool = False,
    ) -> bool:
        """Save a named connection.

        Args:
            name: Connection name.
            db_type: Database type ('sqlite', 'mysql', 'postgresql').
            config: Connection parameters (host, port, user, password, database).
            overwrite: Whether to overwrite an existing connection.

        Returns:
            True if saved successfully, False if name already exists and
            overwrite is False.
        """
        if name in self._connections and not overwrite:
            return False

        # Encrypt password before saving
        save_config = dict(config)
        if "password" in save_config and save_config["password"]:
            save_config["password"] = encrypt_password(save_config["password"])

        self._connections[name] = {
            "type": db_type,
            **save_config,
        }
        self._save_connections()
        return True

    def delete_connection(self, name: str) -> bool:
        """Delete a saved connection.

        Args:
            name: Connection name.

        Returns:
            True if deleted, False if not found.
        """
        if name not in self._connections:
            return False
        del self._connections[name]
        self._save_connections()
        return True

    def create_adapter(
        self, name: str, db_type: Optional[str] = None, config: Optional[Dict[str, Any]] = None
    ) -> BaseAdapter:
        """Create a database adapter from a saved or direct connection.

        Args:
            name: Connection name (for saved connections), or identifier.
            db_type: Database type (for direct connections).
            config: Connection config (for direct connections).

        Returns:
            Connected database adapter instance.

        Raises:
            ValueError: If connection name not found or db_type is invalid.
        """
        if config and db_type:
            adapter_config = config
            adapter_type = db_type
        else:
            conn_config = self.get_connection(name)
            if conn_config is None:
                raise ValueError(f"Connection '{name}' not found.")
            adapter_type = conn_config.pop("type", "sqlite")
            adapter_config = conn_config

        adapter_class = ADAPTER_MAP.get(adapter_type.lower())
        if adapter_class is None:
            raise ValueError(
                f"Unsupported database type '{adapter_type}'. "
                f"Supported types: {', '.join(ADAPTER_MAP.keys())}"
            )

        adapter = adapter_class(adapter_config)
        adapter.connect()
        return adapter

    def print_connections(self) -> None:
        """Print all saved connections in a formatted table."""
        connections = self.list_connections()
        if not connections:
            print(style_yellow("No saved connections."))
            return

        print(style_bold("Saved Connections:"))
        print("-" * 60)
        for name in connections:
            conn = self._connections[name]
            db_type = conn.get("type", "unknown")
            database = conn.get("database", "N/A")
            host = conn.get("host", "N/A")
            if db_type == "sqlite":
                print(f"  {style_green(name):<20} [{db_type}] {database}")
            else:
                port = conn.get("port", "")
                host_str = f"{host}:{port}" if port else host
                print(f"  {style_green(name):<20} [{db_type}] {host_str}/{database}")
        print()
