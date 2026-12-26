"""Run before application imports in the windowed executable."""

import sys

from worker_stdio import configure_windowed_stdio

try:
    configure_windowed_stdio()
except OSError:
    # No valid pipe exists for reporting; the parent presents the failed exit.
    sys.exit(1)
