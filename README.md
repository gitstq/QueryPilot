# QueryPilot

A lightweight terminal multi-database intelligent query engine.

## Features

- Multi-database support: SQLite (built-in), MySQL, PostgreSQL
- Interactive REPL with syntax highlighting and auto-completion
- Batch execution mode for SQL files
- Multiple output formats: Table, JSON, CSV
- Connection management with encrypted password storage
- Schema comparison and migration SQL generation

## Installation

```bash
pip install -e .
```

## Usage

```bash
# Start interactive REPL with SQLite
querypilot

# Connect to a SQLite database
querypilot -d mydb.sqlite

# Execute a SQL file
querypilot -f query.sql

# Execute with JSON output
querypilot -f query.sql --format json

# Save a connection
querypilot --save myconn -t mysql --host localhost --port 3306 -u root -p secret -d mydb

# Use a saved connection
querypilot -n myconn

# Compare schemas
querypilot --diff source_conn target_conn
```

## REPL Commands

| Command | Description |
|---------|-------------|
| `\d` | List all tables |
| `\d <table>` | Describe table structure |
| `\export <file>` | Export last result to file |
| `\format <fmt>` | Change output format (table/json/csv) |
| `\h` | Show help |
| `\q` | Quit |

## License

MIT
