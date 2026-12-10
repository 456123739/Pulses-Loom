"""Pulses Loom backend package.

The desktop UI is one client of this package; the same service can be used by
the local HTTP API, automation and future web clients.
"""
from .version import __version__

__all__ = ["__version__"]
