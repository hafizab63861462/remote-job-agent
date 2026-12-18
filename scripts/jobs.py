#!/usr/bin/env python3
"""Entry point: python3 scripts/jobs.py <command>. See `python3 scripts/jobs.py -h`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jobagent.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
