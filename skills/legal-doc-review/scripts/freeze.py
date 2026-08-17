#!/usr/bin/env python3
"""Compatibility entrypoint. Pass 0 is executed by mechanical_pipeline.py."""
from mechanical_pipeline import main

if __name__ == "__main__":
    raise SystemExit(main())
