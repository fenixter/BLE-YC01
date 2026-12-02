"""Config flow for YC01 / C600 BLE testers."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS

from .const import CONF_LOCAL_NAME, DOMAIN, SUPPORTED_NAME_PREFIXES

_LOGGER = logging.getLogger(__name__)


def _is_supported(service_info: BluetoothServiceInfoBleak) -> bool:
    name = service_info.advertisement.local_name
    return bool(name) and name.startswith(SUPPORTED_NAME_PREFIXES)


def _title(service_info: BluetoothServiceInfoBleak) -> str:
    return f"{service_info.advertisement.local_name} {service_info.address}"


class YC01ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for YC01 / C600 BLE testers.

    The flow does not connect to the device: the tester switches itself off
    after a minute or two, so a connection attempt here would often fail. The
    advertisement is enough to identify it; readings come once it is set up.
    """

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovery: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}

    def _create_entry(self, service_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        return self.async_create_entry(
            title=_title(service_info),
            data={CONF_LOCAL_NAME: service_info.advertisement.local_name},
        )

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle the bluetooth discovery step."""
        _LOGGER.debug("Discovered BT device: %s", discovery_info)
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if not _is_supported(discovery_info):
            return self.async_abort(reason="not_supported")

        self._discovery = discovery_info
        self.context["title_placeholders"] = {"name": _title(discovery_info)}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm discovery."""
        assert self._discovery is not None
        if user_input is not None:
            return self._create_entry(self._discovery)

        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders=self.context["title_placeholders"],
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step to pick a discovered device."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self._create_entry(self._discovered[address])

        current_addresses = self._async_current_ids(include_ignore=False)
        for service_info in async_discovered_service_info(self.hass):
            address = service_info.address
            if address in current_addresses or address in self._discovered:
                continue
            if _is_supported(service_info):
                self._discovered[address] = service_info

        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(
                        {
                            address: _title(info)
                            for address, info in self._discovered.items()
                        }
                    ),
                },
            ),
        )
