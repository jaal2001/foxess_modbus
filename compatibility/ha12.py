"""Small registry fixture for the HA 2026.12 subset, independent of the pinned 2025 harness."""

import asyncio
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from homeassistant import bootstrap
from homeassistant import config_entries
from homeassistant import loader
from homeassistant.core import HomeAssistant


@pytest.fixture
async def hass(tmp_path: Path) -> HomeAssistant:
    """Load real empty registries without starting external integrations."""
    instance = HomeAssistant(str(tmp_path))
    instance.auth = MagicMock()
    instance.config_entries = config_entries.ConfigEntries(instance, {})
    loader.async_setup(instance)
    await asyncio.wait_for(bootstrap.async_load_base_functionality(instance), 15)
    return instance
