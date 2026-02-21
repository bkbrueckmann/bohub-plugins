"""Core service logic for my-plugin.

Keep business logic here, away from route handlers.
"""
from __future__ import annotations


def get_plugin_info() -> dict:
    """Return basic plugin information – replace with your logic."""
    return {
        "name": "my-plugin",
        "version": "1.0.0",
    }
