"""Allow running the package as ``python -m damsafe``."""

from damsafe.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
