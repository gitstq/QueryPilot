"""Entry point for running QueryPilot as a module.

Usage: python -m querypilot [options]
"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
