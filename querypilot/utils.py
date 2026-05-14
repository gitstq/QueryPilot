"""Utility functions for QueryPilot.

Provides common utilities including ANSI color output,
password encryption, and configuration file management.
"""

import json
import os
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# ANSI Color Support
# ---------------------------------------------------------------------------

class Colors:
    """ANSI color code constants for terminal output."""

    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    UNDERLINE = "\033[4m"

    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"

    BG_BLACK = "\033[40m"
    BG_RED = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_YELLOW = "\033[43m"
    BG_BLUE = "\033[44m"
    BG_MAGENTA = "\033[45m"
    BG_CYAN = "\033[46m"
    BG_WHITE = "\033[47m"


# Global flag to disable color output
_color_enabled: bool = True


def enable_color(enabled: bool) -> None:
    """Enable or disable ANSI color output globally.

    Args:
        enabled: True to enable colors, False to disable.
    """
    global _color_enabled
    _color_enabled = enabled


def colorize(text: str, color: str) -> str:
    """Apply an ANSI color code to text.

    If color output is disabled, returns the original text unchanged.

    Args:
        text: The text to colorize.
        color: ANSI color code string (e.g., Colors.RED).

    Returns:
        Colorized text if colors are enabled, otherwise plain text.
    """
    if not _color_enabled:
        return text
    return f"{color}{text}{Colors.RESET}"


def style_bold(text: str) -> str:
    """Apply bold styling to text.

    Args:
        text: The text to style.

    Returns:
        Bold-styled text.
    """
    return colorize(text, Colors.BOLD)


def style_dim(text: str) -> str:
    """Apply dim styling to text.

    Args:
        text: The text to style.

    Returns:
        Dim-styled text.
    """
    return colorize(text, Colors.DIM)


def style_red(text: str) -> str:
    """Apply red color to text.

    Args:
        text: The text to colorize.

    Returns:
        Red-colored text.
    """
    return colorize(text, Colors.RED)


def style_green(text: str) -> str:
    """Apply green color to text.

    Args:
        text: The text to colorize.

    Returns:
        Green-colored text.
    """
    return colorize(text, Colors.GREEN)


def style_yellow(text: str) -> str:
    """Apply yellow color to text.

    Args:
        text: The text to colorize.

    Returns:
        Yellow-colored text.
    """
    return colorize(text, Colors.YELLOW)


def style_blue(text: str) -> str:
    """Apply blue color to text.

    Args:
        text: The text to colorize.

    Returns:
        Blue-colored text.
    """
    return colorize(text, Colors.BLUE)


def style_cyan(text: str) -> str:
    """Apply cyan color to text.

    Args:
        text: The text to colorize.

    Returns:
        Cyan-colored text.
    """
    return colorize(text, Colors.CYAN)


def style_magenta(text: str) -> str:
    """Apply magenta color to text.

    Args:
        text: The text to colorize.

    Returns:
        Magenta-colored text.
    """
    return colorize(text, Colors.MAGENTA)


# ---------------------------------------------------------------------------
# SQL Syntax Highlighting
# ---------------------------------------------------------------------------

# SQL keywords for highlighting
_SQL_KEYWORDS = {
    "SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES", "UPDATE", "SET",
    "DELETE", "CREATE", "TABLE", "DROP", "ALTER", "ADD", "COLUMN", "INDEX",
    "VIEW", "JOIN", "INNER", "LEFT", "RIGHT", "OUTER", "FULL", "CROSS",
    "ON", "AND", "OR", "NOT", "IN", "IS", "NULL", "LIKE", "BETWEEN",
    "ORDER", "BY", "GROUP", "HAVING", "LIMIT", "OFFSET", "AS", "DISTINCT",
    "UNION", "ALL", "EXISTS", "CASE", "WHEN", "THEN", "ELSE", "END",
    "COUNT", "SUM", "AVG", "MIN", "MAX", "ASC", "DESC", "PRIMARY", "KEY",
    "FOREIGN", "REFERENCES", "CONSTRAINT", "DEFAULT", "CHECK", "UNIQUE",
    "IF", "BEGIN", "COMMIT", "ROLLBACK", "TRANSACTION", "GRANT", "REVOKE",
    "TRIGGER", "PROCEDURE", "FUNCTION", "RETURNS", "DECLARE", "CURSOR",
    "EXECUTE", "EXPLAIN", "ANALYZE", "WITH", "RECURSIVE", "OVER", "PARTITION",
    "ROW_NUMBER", "RANK", "DENSE_RANK", "LAG", "LEAD", "FIRST_VALUE",
    "LAST_VALUE", "COALESCE", "NULLIF", "CAST", "CONVERT", "TRUE", "FALSE",
    "INTEGER", "TEXT", "REAL", "BLOB", "VARCHAR", "CHAR", "BOOLEAN",
    "FLOAT", "DOUBLE", "DECIMAL", "NUMERIC", "DATE", "TIME", "TIMESTAMP",
    "SERIAL", "BIGINT", "SMALLINT", "INT", "AUTO_INCREMENT", "NOT NULL",
    "SCHEMA", "DATABASE", "USE", "SHOW", "DESCRIBE", "TRUNCATE", "REPLACE",
    "MERGE", "UPSERT", "CONFLICT", "DO", "NOTHING", "UPDATE",
}


def highlight_sql(sql: str) -> str:
    """Apply syntax highlighting to a SQL string using ANSI colors.

    Keywords are highlighted in blue, strings in green, numbers in magenta,
    and comments in dim gray.

    Args:
        sql: The SQL string to highlight.

    Returns:
        Syntax-highlighted SQL string with ANSI color codes.
    """
    if not _color_enabled:
        return sql

    import re

    result: List[str] = []
    i = 0
    length = len(sql)

    while i < length:
        # Single-line comment
        if sql[i:i + 2] == "--":
            end = sql.find("\n", i)
            if end == -1:
                end = length
            result.append(style_dim(sql[i:end]))
            i = end
            continue

        # Multi-line comment
        if sql[i:i + 2] == "/*":
            end = sql.find("*/", i + 2)
            if end == -1:
                end = length
            else:
                end += 2
            result.append(style_dim(sql[i:end]))
            i = end
            continue

        # String literal (single quotes)
        if sql[i] == "'":
            j = i + 1
            while j < length:
                if sql[j] == "'" and j + 1 < length and sql[j + 1] == "'":
                    j += 2  # escaped quote
                elif sql[j] == "'":
                    j += 1
                    break
                else:
                    j += 1
            result.append(style_green(sql[i:j]))
            i = j
            continue

        # String literal (double quotes - identifiers in SQL)
        if sql[i] == '"':
            j = i + 1
            while j < length and sql[j] != '"':
                j += 1
            if j < length:
                j += 1
            result.append(style_cyan(sql[i:j]))
            i = j
            continue

        # Number
        if sql[i].isdigit() or (sql[i] == '.' and i + 1 < length and sql[i + 1].isdigit()):
            j = i
            while j < length and (sql[j].isdigit() or sql[j] in '.eE+-'):
                if sql[j] in 'eE' and j + 1 < length and sql[j + 1] in '+-':
                    j += 2
                elif sql[j].isdigit() or sql[j] == '.':
                    j += 1
                else:
                    break
            result.append(style_magenta(sql[i:j]))
            i = j
            continue

        # Word (potential keyword)
        if sql[i].isalpha() or sql[i] == '_':
            j = i
            while j < length and (sql[j].isalnum() or sql[j] == '_'):
                j += 1
            word = sql[i:j]
            if word.upper() in _SQL_KEYWORDS:
                result.append(style_blue(word))
            else:
                result.append(word)
            i = j
            continue

        # Other characters
        result.append(sql[i])
        i += 1

    return "".join(result)


# ---------------------------------------------------------------------------
# Password Encryption (Base64 + XOR)
# ---------------------------------------------------------------------------

_XOR_KEY = "QueryPilot2024SecretKey"


def encrypt_password(password: str) -> str:
    """Encrypt a password using XOR cipher + Base64 encoding.

    This is a simple obfuscation method, NOT cryptographically secure.
    It prevents passwords from being stored in plain text in config files.

    Args:
        password: Plain text password.

    Returns:
        Base64-encoded encrypted string prefixed with 'enc:'.
    """
    import base64
    key = _XOR_KEY
    encrypted = bytearray()
    for i, ch in enumerate(password.encode("utf-8")):
        encrypted.append(ch ^ ord(key[i % len(key)]))
    return "enc:" + base64.b64encode(bytes(encrypted)).decode("ascii")


def decrypt_password(encrypted: str) -> str:
    """Decrypt a password that was encrypted with encrypt_password().

    Args:
        encrypted: Encrypted password string (prefixed with 'enc:').

    Returns:
        Decrypted plain text password.
    """
    import base64
    key = _XOR_KEY
    if not encrypted.startswith("enc:"):
        return encrypted  # Not encrypted, return as-is
    data = base64.b64decode(encrypted[4:])
    decrypted = bytearray()
    for i, byte in enumerate(data):
        decrypted.append(byte ^ ord(key[i % len(key)]))
    return decrypted.decode("utf-8")


# ---------------------------------------------------------------------------
# Configuration / Data Directory
# ---------------------------------------------------------------------------

def get_config_dir() -> Path:
    """Get the QueryPilot configuration directory.

    Creates the directory if it does not exist.

    Returns:
        Path to ~/.querypilot/ directory.
    """
    config_dir = Path.home() / ".querypilot"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def get_connections_file() -> Path:
    """Get the path to the connections configuration file.

    Returns:
        Path to ~/.querypilot/connections.json.
    """
    return get_config_dir() / "connections.json"


def get_history_file() -> Path:
    """Get the path to the query history file.

    Returns:
        Path to ~/.querypilot/history.txt.
    """
    return get_config_dir() / "history.txt"


# ---------------------------------------------------------------------------
# Unicode Width Calculation
# ---------------------------------------------------------------------------

def get_display_width(text: str) -> int:
    """Calculate the display width of a string, accounting for Unicode.

    East Asian characters (CJK) typically occupy 2 columns in a terminal.

    Args:
        text: The input string.

    Returns:
        Display width in terminal columns.
    """
    width = 0
    for ch in text:
        if unicodedata.east_asian_width(ch) in ('F', 'W'):
            width += 2
        else:
            width += 1
    return width


def pad_string(text: str, width: int, align: str = "left") -> str:
    """Pad a string to a specific display width.

    Args:
        text: The input string.
        width: Target display width.
        align: 'left', 'right', or 'center'.

    Returns:
        Padded string.
    """
    current_width = get_display_width(text)
    padding = max(0, width - current_width)
    if align == "right":
        return " " * padding + text
    elif align == "center":
        left_pad = padding // 2
        right_pad = padding - left_pad
        return " " * left_pad + text + " " * right_pad
    else:
        return text + " " * padding


# ---------------------------------------------------------------------------
# File I/O Helpers
# ---------------------------------------------------------------------------

def read_sql_file(filepath: str) -> str:
    """Read a SQL file and return its contents.

    Args:
        filepath: Path to the SQL file.

    Returns:
        File contents as a string.

    Raises:
        FileNotFoundError: If the file does not exist.
        IOError: If the file cannot be read.
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"SQL file not found: {filepath}")
    return path.read_text(encoding="utf-8")


def load_json_config(filepath: str) -> Dict[str, Any]:
    """Load a JSON configuration file.

    Args:
        filepath: Path to the JSON file.

    Returns:
        Parsed JSON as a dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.
    """
    path = Path(filepath)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_json_config(filepath: str, data: Dict[str, Any]) -> None:
    """Save data to a JSON configuration file.

    Args:
        filepath: Path to the JSON file.
        data: Dictionary to save.
    """
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def is_terminal() -> bool:
    """Check if stdout is connected to a terminal.

    Returns:
        True if stdout is a TTY, False otherwise.
    """
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
