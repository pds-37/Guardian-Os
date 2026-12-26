"""Compatibility entry point; use python -m app.cli init-db."""
import sys
from app.cli import main

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "init-db"]
    main()
