"""Advertisement-driven coordinator for YC01 / C600 BLE testers.

The testers are switched off most of the time and only power up for a minute
or two to take a measurement. Instead of polling on a fixed schedule, we wait
for the device to show up on the air, then connect and read it every
POLL_INTERVAL seconds for as long as it keeps advertising.

The last good reading is kept when the device goes away, so the entities never
become unavailable just because the tester was switched off.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any

from bleak import BleakClient
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .BLE_YC01 import YC01BluetoothDeviceData, YC01Device
from .const import (
    ADVERTISEMENT_MAX_AGE,
    CONF_LOCAL_NAME,
    DOMAIN,
    POLL_INTERVAL,
    READ_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)

LAST_MEASUREMENT = "last_measurement"


class YC01Coordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Read the tester whenever it is advertising.

    ``data`` holds the last successful reading: the parser's sensor values plus
    ``last_measurement``. It stays ``None`` until the first successful read.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise the coordinator; nothing touches the radio yet."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.unique_id}",
            # No timer-driven refresh: reads are triggered by advertisements.
            update_interval=None,
        )
        assert entry.unique_id is not None
        self.address: str = entry.unique_id
        self.local_name: str | None = entry.data.get(CONF_LOCAL_NAME)
        self._parser = YC01BluetoothDeviceData(_LOGGER)
        self._lock = asyncio.Lock()
        self._last_attempt: float = 0.0
        self._unsubs: list[CALLBACK_TYPE] = []

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Start listening for the device; return a function that stops it."""
        self._unsubs.append(
            bluetooth.async_register_callback(
                self.hass,
                self._async_handle_advertisement,
                bluetooth.BluetoothCallbackMatcher(address=self.address),
                bluetooth.BluetoothScanningMode.ACTIVE,
            )
        )
        # HA only calls the callback above when the advertisement content
        # changes, so a device that keeps sending identical packets would get
        # read just once. This tick looks at HA's advertisement history (no
        # radio traffic) and keeps reading while the device is on the air.
        self._unsubs.append(
            async_track_time_interval(
                self.hass,
                self._async_tick,
                timedelta(seconds=POLL_INTERVAL),
                name=f"{DOMAIN} {self.address} presence check",
            )
        )
        # The device may already be on when HA starts or the entry is set up.
        self._async_tick()
        return self._async_stop

    @callback
    def _async_stop(self) -> None:
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def _async_handle_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        """Device showed up (or changed what it advertises): read it now."""
        self._async_remember_local_name(service_info.name)
        self._async_schedule_read()

    @callback
    def _async_tick(self, _now: datetime | None = None) -> None:
        """Read again if the device is still advertising."""
        service_info = bluetooth.async_last_service_info(
            self.hass, self.address, connectable=True
        )
        if service_info is None:
            return
        if bluetooth.MONOTONIC_TIME() - service_info.time > ADVERTISEMENT_MAX_AGE:
            return
        self._async_remember_local_name(service_info.name)
        self._async_schedule_read()

    @callback
    def _async_remember_local_name(self, name: str | None) -> None:
        """Keep the advertised name, which tells the model apart."""
        if not name or name == self.address or name == self.local_name:
            return
        self.local_name = name
        entry = self.config_entry
        if entry.data.get(CONF_LOCAL_NAME) != name:
            self.hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_LOCAL_NAME: name}
            )

    @callback
    def _async_schedule_read(self) -> None:
        if self._lock.locked():
            return
        # The advertisement callback and the tick can fire close together;
        # measured from the start of the previous read, so the tick still
        # reads every POLL_INTERVAL.
        if bluetooth.MONOTONIC_TIME() - self._last_attempt < POLL_INTERVAL - 2:
            return
        self._last_attempt = bluetooth.MONOTONIC_TIME()
        self.config_entry.async_create_background_task(
            self.hass, self._async_read(), f"{DOMAIN} {self.address} read"
        )

    async def _async_read(self) -> None:
        """Connect, read one frame, disconnect. Never more than one at a time."""
        if self._lock.locked():
            return
        async with self._lock:
            self._last_attempt = bluetooth.MONOTONIC_TIME()
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if ble_device is None:
                _LOGGER.debug("%s: no connectable path to the device", self.address)
                return
            try:
                async with asyncio.timeout(READ_TIMEOUT):
                    sensors = await self._async_read_sensors(ble_device)
            except Exception as err:  # noqa: BLE001 - keep the last good value
                # Expected whenever the tester is switched off mid-session.
                _LOGGER.debug("%s: read failed: %r", self.address, err)
                return

            _LOGGER.debug("%s: read %s", self.address, sensors)
            self.async_set_updated_data(
                {**sensors, LAST_MEASUREMENT: dt_util.utcnow()}
            )

    async def _async_read_sensors(self, ble_device) -> dict[str, Any]:
        """Read and decode one frame, always releasing the connection.

        This is the parser's ``update_device`` with a ``finally`` around it: a
        failed read must not leave a BLE connection slot (often on an ESPHome
        proxy) occupied.
        """
        client = await establish_connection(
            BleakClient,
            ble_device,
            self.local_name or self.address,
            ble_device_callback=lambda: bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            or ble_device,
            max_attempts=2,
        )
        try:
            # pylint: disable-next=protected-access
            device = await self._parser._get_status(client, YC01Device())
        finally:
            await client.disconnect()
        return dict(device.sensors)
