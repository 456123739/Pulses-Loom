"""Pulses Loom entry point.

The v6 implementation lives in ``ntlg_lootgen.py`` during the migration window;
this wrapper gives the product a clean new name without breaking existing
imports, tests, and command lines.
"""
from ntlg_lootgen import main

if __name__ == "__main__":
    main()
