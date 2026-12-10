"""Pulses Loom entry point.

The v6 implementation lives in ``ntlg_lootgen.py`` during the migration window;
this wrapper gives the product a clean new name without breaking existing
imports, tests, and command lines.

Use ``pulses_loom.py --serve`` to start the UI-independent local API.  The
desktop and API share the same application service boundary.
"""
import sys

from ntlg_lootgen import main


if __name__ == "__main__":
    if "--serve" in sys.argv[1:]:
        from tlg.api.server import run_cli

        raise SystemExit(run_cli([arg for arg in sys.argv[1:] if arg != "--serve"]))
    main()
