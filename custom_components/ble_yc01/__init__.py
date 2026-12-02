"""The YC01 / C600 BLE integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import YC01Coordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]

type YC01ConfigEntry = ConfigEntry[YC01Coordinator]


async def async_setup_entry(hass: HomeAssistant, entry: YC01ConfigEntry) -> bool:
    """Set up a tester from a config entry.

    The device is usually switched off, so setup does not try to reach it: the
    coordinator waits for its advertisements and the sensors restore their last
    values meanwhile.
    """
    coordinator = YC01Coordinator(hass, entry)
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(coordinator.async_start())
    return True


async def async_unload_entry(hass: HomeAssistant, entry: YC01ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
