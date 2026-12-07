"""Frahm Multiroom: __init__."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FrahmApi, format_mac
from .const import DOMAIN
from .coordinator import FrahmCoordinator

_LOGGER = logging.getLogger(__name__)

CARD_URL = f"/{DOMAIN}/frahm-player-card.js"
CARD_FILE = Path(__file__).parent / "frontend" / "frahm-player-card.js"

PLATFORMS: list[Platform] = [
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.BINARY_SENSOR,
]

type FrahmConfigEntry = ConfigEntry[FrahmCoordinator]


async def _async_register_card(hass: HomeAssistant) -> None:
    if hass.data.get(f"{DOMAIN}_card") or hass.http is None:
        return
    hass.data[f"{DOMAIN}_card"] = True
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    from .manifest_version import VERSION

    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(CARD_FILE), True)])
    digest = await hass.async_add_executor_job(_file_hash, CARD_FILE)
    add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}-{digest}")


def _file_hash(path: Path) -> str:
    import hashlib

    return hashlib.sha1(path.read_bytes()).hexdigest()[:8]


async def async_setup_entry(hass: HomeAssistant, entry: FrahmConfigEntry) -> bool:
    api = FrahmApi(entry.data[CONF_HOST], async_get_clientsession(hass), entry.data.get(CONF_PASSWORD))
    coordinator = FrahmCoordinator(hass, entry, api)
    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryNotReady:
        if entry.unique_id and (novo := await coordinator.async_rediscover(reload=False)):
            raise ConfigEntryNotReady(f"Multiroom encontrado no IP novo {novo}") from None
        raise

    if entry.unique_id and coordinator.info.unique_id != entry.unique_id:
        novo = await coordinator.async_rediscover(reload=False)
        raise ConfigEntryNotReady(
            f"Em {api.host} respondeu outro produto ({format_mac(coordinator.info.mac)}), "
            f"esperado {entry.unique_id}" + (f"; encontrado no IP novo {novo}" if novo else "")
        )

    entry.runtime_data = coordinator
    try:
        await _async_register_card(hass)
    except Exception:
        _LOGGER.warning("Não foi possível registrar o cartão frahm-player-card", exc_info=True)
    coordinator.start_socket()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FrahmConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop_socket()
    return unloaded
