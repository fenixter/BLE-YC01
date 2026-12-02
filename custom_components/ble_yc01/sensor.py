"""Sensors for YC01 / C600 BLE testers."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfConductivity,
    UnitOfElectricPotential,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import YC01ConfigEntry
from .const import MODEL_C600, MODEL_YC01, SUPPORTED_NAME_PREFIXES
from .coordinator import LAST_MEASUREMENT, YC01Coordinator

try:
    from homeassistant.const import UnitOfRatio

    PARTS_PER_MILLION = UnitOfRatio.PARTS_PER_MILLION
except ImportError:  # Home Assistant before UnitOfRatio
    from homeassistant.const import CONCENTRATION_PARTS_PER_MILLION as PARTS_PER_MILLION

_LOGGER = logging.getLogger(__name__)

SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="EC",
        name="Electrical Conductivity",
        native_unit_of_measurement=UnitOfConductivity.MICROSIEMENS_PER_CM,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:flash-triangle-outline",
    ),
    SensorEntityDescription(
        key="salt",
        name="Salt",
        native_unit_of_measurement=PARTS_PER_MILLION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:shaker-outline",
    ),
    SensorEntityDescription(
        key="ORP",
        name="Oxidation-Reduction Potential",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.VOLTAGE,
        icon="mdi:alpha-v-circle",
    ),
    SensorEntityDescription(
        key="TDS",
        name="Total Dissolved Solids",
        native_unit_of_measurement=PARTS_PER_MILLION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:dots-grid",
    ),
    SensorEntityDescription(
        key="pH",
        name="pH",
        device_class=SensorDeviceClass.PH,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:ph",
    ),
    SensorEntityDescription(
        key="battery",
        name="Battery",
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
    ),
    SensorEntityDescription(
        key="cloro",
        name="Free Chlorine",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PARTS_PER_MILLION,
        icon="mdi:chemical-weapon",
    ),
    SensorEntityDescription(
        key="temperature",
        name="Temperature",
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:pool-thermometer",
    ),
    SensorEntityDescription(
        key=LAST_MEASUREMENT,
        name="Last measurement",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:clock-check-outline",
    ),
)

# Sensors that make no sense for a given model (C600 is used for nutrient
# solutions, not pools, so free chlorine is meaningless there).
EXCLUDED_KEYS: dict[str, frozenset[str]] = {
    MODEL_C600: frozenset({"cloro"}),
}


def _model(coordinator: YC01Coordinator) -> str:
    """Model from the advertised local name, e.g. ``BLE-C600``."""
    name = coordinator.local_name
    if name:
        for prefix in SUPPORTED_NAME_PREFIXES:
            if name.startswith(prefix):
                return prefix
        return name
    # Entries made before the name was stored could only be YC01.
    return MODEL_YC01


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YC01ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensors; they do not wait for the device to be on."""
    coordinator = entry.runtime_data
    model = _model(coordinator)
    excluded = EXCLUDED_KEYS.get(model, frozenset())
    async_add_entities(
        YC01Sensor(coordinator, description, model)
        for description in SENSOR_DESCRIPTIONS
        if description.key not in excluded
    )


class YC01Sensor(CoordinatorEntity[YC01Coordinator], RestoreSensor):
    """A tester reading that keeps its last valid value."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: YC01Coordinator,
        description: SensorEntityDescription,
        model: str,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        address = coordinator.address
        # Same unique_id as earlier versions ("<address> <identifier>_<key>",
        # where identifier was always empty), so existing entities and their
        # history carry over.
        self._attr_unique_id = f"{address} _{description.key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, address)},
            name=coordinator.config_entry.title,
            manufacturer="Yieryi",
            model=model,
        )

    @property
    def available(self) -> bool:
        """Always available: a switched-off tester still has a last reading."""
        return True

    async def async_added_to_hass(self) -> None:
        """Restore the last value, then follow the coordinator."""
        await super().async_added_to_hass()
        if self.coordinator.data is not None:
            self._async_take_value()
        elif (last := await self.async_get_last_sensor_data()) is not None:
            self._attr_native_value = last.native_value

    @callback
    def _handle_coordinator_update(self) -> None:
        self._async_take_value()
        super()._handle_coordinator_update()

    @callback
    def _async_take_value(self) -> None:
        value: StateType | datetime = (self.coordinator.data or {}).get(
            self.entity_description.key
        )
        # Keep the previous value rather than replacing it with nothing.
        if value is not None:
            self._attr_native_value = value
