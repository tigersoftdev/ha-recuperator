"""HA-specific fixtures (scoped to tests/ha/)."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):  # noqa: ARG001
    """Enable loading custom_components during HA-backed tests."""
    yield
