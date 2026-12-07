"""Frahm Multiroom: binary_sensor."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import FrahmConfigEntry
from .coordinator import FrahmCoordinator
from .entity import FrahmEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: FrahmConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if coordinator.info.generation < 2:
        return
    async_add_entities(FrahmAudioSensor(coordinator, n) for n in sorted(coordinator.data.outputs))


class FrahmAudioSensor(FrahmEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.SOUND

    def __init__(self, coordinator: FrahmCoordinator, output: int) -> None:
        super().__init__(coordinator, output, "audio")

    @property
    def name(self) -> str:
        return f"{self.out.name} Áudio"

    @property
    def is_on(self) -> bool:
        return self.out.sensor == 1
