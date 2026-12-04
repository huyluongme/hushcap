"""Entry point for frozen builds (PyInstaller)."""

import sys

from hushcap.cli import main

if __name__ == "__main__":
    sys.exit(main())
