"""Frahm Multiroom: number."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import FrahmConfigEntry
from .coordinator import FrahmCoordinator
from .entity import FrahmEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: FrahmConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[NumberEntity] = []
    for n in sorted(coordinator.data.outputs):
        entities.append(FrahmToneNumber(coordinator, n, "bass", "Grave"))
        entities.append(FrahmToneNumber(coordinator, n, "treble", "Agudo"))
    async_add_entities(entities)

    added: set[int] = set()

    @callback
    def _add_side_volumes() -> None:
        if coordinator.data is None:
            return
        new: list[NumberEntity] = []
        for n, out in coordinator.data.outputs.items():
            if out.stereo == 0 and n not in added:
                added.add(n)
                new.append(FrahmSideVolumeNumber(coordinator, n, "l"))
                new.append(FrahmSideVolumeNumber(coordinator, n, "r"))
        if new:
            async_add_entities(new)

    _add_side_volumes()
    entry.async_on_unload(coordinator.async_add_listener(_add_side_volumes))


class _FrahmPercentNumber(FrahmEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER


class FrahmToneNumber(_FrahmPercentNumber):
    def __init__(self, coordinator: FrahmCoordinator, output: int, param: str, label: str) -> None:
        super().__init__(coordinator, output, param)
        self._param = param
        self._label = label
        self._attr_icon = "mdi:equalizer"

    @property
    def name(self) -> str:
        return f"{self.out.name} {self._label}"

    @property
    def native_value(self) -> int:
        return getattr(self.out, self._param)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_command(self._output, **{self._param: int(round(value))})


class FrahmSideVolumeNumber(_FrahmPercentNumber):
    def __init__(self, coordinator: FrahmCoordinator, output: int, side: str) -> None:
        super().__init__(coordinator, output, f"volume_{side}")
        self._side = side
        self._param = "volume_esq" if side == "l" else "volume_dir"
        self._attr_icon = "mdi:speaker"
        self._last_name: str | None = None

    @property
    def name(self) -> str:
        out = self.out
        current = out.name_l if self._side == "l" else out.name_r
        if current:
            self._last_name = current
        return self._last_name or f"{out.name} {self._side.upper()}"

    @property
    def available(self) -> bool:
        return super().available and self.out.stereo == 0

    @property
    def native_value(self) -> int:
        return self.out.volume_l if self._side == "l" else self.out.volume_r

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_command(self._output, **{self._param: int(round(value))})
