"""Frahm Multiroom: switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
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
    entities: list[SwitchEntity] = [FrahmRelaySwitch(coordinator, n) for n in sorted(coordinator.data.outputs)]
    if coordinator.info.generation >= 2:
        entities.append(FrahmEcoSwitch(coordinator))
    async_add_entities(entities)


class FrahmRelaySwitch(FrahmEntity, SwitchEntity):
    _attr_icon = "mdi:electric-switch"

    def __init__(self, coordinator: FrahmCoordinator, output: int) -> None:
        super().__init__(coordinator, output, "relay")

    @property
    def name(self) -> str:
        return self.out.relay_name

    @property
    def is_on(self) -> bool:
        return self.out.relay == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(self._output, rele=1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(self._output, rele=0)


class FrahmEcoSwitch(FrahmEntity, SwitchEntity):
    _attr_name = "ECO"
    _attr_icon = "mdi:leaf"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: FrahmCoordinator) -> None:
        super().__init__(coordinator, None, "eco")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.eco == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(None, eco=1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(None, eco=0)
