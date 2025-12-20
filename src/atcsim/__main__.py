"""
Entry point for running atcsim as a module.

Usage:
    python -m atcsim
"""

import sys
from atcsim.main import main

if __name__ == "__main__":
    sys.exit(main())
