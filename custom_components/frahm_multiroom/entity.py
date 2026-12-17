"""Frahm Multiroom: entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import FrahmOutput, format_mac
from .const import DOMAIN, MANUFACTURER
from .coordinator import FrahmCoordinator


def device_info(coordinator: FrahmCoordinator) -> DeviceInfo:
    info = coordinator.info
    connections = {(CONNECTION_NETWORK_MAC, format_mac(info.mac))}
    if info.mac_lan:
        connections.add((CONNECTION_NETWORK_MAC, format_mac(info.mac_lan)))
    return DeviceInfo(
        identifiers={(DOMAIN, info.unique_id)},
        connections=connections,
        manufacturer=MANUFACTURER,
        model=info.model,
        model_id=info.project,
        name=f"Frahm {info.model}",
        sw_version=f"{info.firmware} ({info.version})" if info.version else info.firmware,
        hw_version=f"Geração {info.generation} (hardware {info.hardware})" if info.hardware else f"Geração {info.generation}",
        serial_number=info.mac,
        configuration_url=coordinator.api.base_url,
    )


class FrahmEntity(CoordinatorEntity[FrahmCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: FrahmCoordinator, output: int | None, key: str) -> None:
        super().__init__(coordinator)
        self._output = output
        uid = coordinator.info.unique_id
        self._attr_unique_id = f"{uid}_{key}" if output is None else f"{uid}_{output}_{key}"
        self._attr_device_info = device_info(coordinator)

    @property
    def out(self) -> FrahmOutput:
        assert self._output is not None
        return self.coordinator.data.outputs[self._output]

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        return self._output is None or self._output in self.coordinator.data.outputs
