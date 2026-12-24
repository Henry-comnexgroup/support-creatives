"""Shared pytest configuration."""

import sys

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip tests marked `linux` anywhere but Linux (they run in the Docker test image)."""
    if sys.platform == "linux":
        return
    skip_linux = pytest.mark.skip(
        reason="needs Linux and the Camoucat browser; runs in the Docker test image"
    )
    for item in items:
        if "linux" in item.keywords:
            item.add_marker(skip_linux)
