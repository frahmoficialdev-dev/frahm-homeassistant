"""Frahm Multiroom: coordinator."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import api as frahm_api
from .api import (
    FrahmApi,
    FrahmAuthError,
    FrahmConnectionError,
    FrahmError,
    FrahmInfo,
    FrahmSocketListener,
    FrahmState,
    FrahmStreaming,
    LinkPlayClient,
    StreamingStatus,
    apply_command_response,
    apply_values,
    channel_mask,
    channel_mask_of,
    format_mac,
    parse_socket_line,
)
from .const import DOMAIN, SCAN_INTERVAL, SOCKET_REFRESH_DELAY, STREAMING_SCAN_INTERVAL

GROUP_PARAMS = {"stby", "volume", "mute", "input"}

REDISCOVER_COOLDOWN = 120

_LOGGER = logging.getLogger(__name__)


class FrahmCoordinator(DataUpdateCoordinator[FrahmState]):
    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: FrahmApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {api.host}",
            update_interval=SCAN_INTERVAL,
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=SOCKET_REFRESH_DELAY, immediate=False
            ),
        )
        self.api = api
        self.listener = FrahmSocketListener(
            api.host, self._socket_line, on_connect=self._socket_connected
        )
        self.streaming_status: dict[int, StreamingStatus] = {}
        self.streaming_updated: dict[int, datetime] = {}
        self._linkplay: dict[int, LinkPlayClient] = {}
        self._last_title: dict[int, tuple] = {}
        self._unsub_streaming = None
        self._streaming_lock = asyncio.Lock()
        self.player_entities: dict[int, str] = {}
        self._last_rediscover = -REDISCOVER_COOLDOWN
        self._rediscovering = False
        self._failures = 0

    @property
    def info(self) -> FrahmInfo:
        return self.data.info

    async def _async_update_data(self) -> FrahmState:
        try:
            state = await self.api.get_state()
        except FrahmConnectionError as err:
            self._failures += 1
            if self.data is not None and self._failures == 1:
                _LOGGER.debug("Falha temporária em %s, mantendo o último estado: %s", self.api.host, err)
                return self.data
            if self.data is not None:
                self.hass.async_create_task(self.async_rediscover(reload=True))
            raise UpdateFailed(f"Sem resposta do multiroom em {self.api.host}: {err}") from err
        except FrahmError as err:
            raise UpdateFailed(f"Sem resposta do multiroom em {self.api.host}: {err}") from err
        self._failures = 0
        return state

    async def async_rediscover(self, reload: bool) -> str | None:
        if self._rediscovering or time.monotonic() - self._last_rediscover < REDISCOVER_COOLDOWN:
            return None
        self._rediscovering = True
        self._last_rediscover = time.monotonic()
        entry = self.config_entry
        try:
            try:
                found = await frahm_api.discover()
            except OSError as err:
                _LOGGER.debug("Busca na rede falhou: %s", err)
                return None
            for item in found:
                host = item["host"]
                if host == entry.data.get(CONF_HOST):
                    continue
                candidate = FrahmApi(host, self.api.session, self.api.password, port=self.api.port)
                try:
                    status_ex = await candidate.get_status_ex()
                except FrahmError:
                    continue
                if format_mac(str(status_ex.get("mac", ""))) != entry.unique_id:
                    continue
                _LOGGER.warning(
                    "Multiroom %s mudou de IP: %s -> %s", entry.unique_id, entry.data.get(CONF_HOST), host
                )
                self.hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HOST: host})
                if reload:
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return host
            _LOGGER.debug("Multiroom %s não encontrado na rede", entry.unique_id)
            return None
        finally:
            self._rediscovering = False

    def start_socket(self) -> None:
        self.listener.start()
        self._unsub_streaming = async_track_time_interval(
            self.hass, self._streaming_tick, STREAMING_SCAN_INTERVAL, name="frahm streaming"
        )
        self.hass.async_create_task(self.async_refresh_streaming())

    async def async_stop_socket(self) -> None:
        if self._unsub_streaming:
            self._unsub_streaming()
            self._unsub_streaming = None
        await self.listener.stop()

    @callback
    def _socket_connected(self) -> None:
        if self.data is not None:
            self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _socket_line(self, line: str) -> None:
        if self.data is None:
            return
        msg = parse_socket_line(line, self.data.num_outputs)
        if msg is None or msg.is_keepalive:
            return
        _LOGGER.debug("Aviso de %s: %s", self.api.host, line)
        if msg.attr is not None and msg.value is not None:
            if apply_values(self.data, msg.outputs, {msg.attr: msg.value}):
                self.async_update_listeners()
            if msg.attr == "sensor":
                return
        self.hass.async_create_task(self.async_request_refresh())

    def linkplay(self, streaming: FrahmStreaming) -> LinkPlayClient:
        client = self._linkplay.get(streaming.id)
        if client is None or client.streaming != streaming:
            client = LinkPlayClient(streaming, async_get_clientsession(self.hass, verify_ssl=False))
            self._linkplay[streaming.id] = client
        return client

    def streamings_in_use(self) -> list[FrahmStreaming]:
        if self.data is None:
            return []
        used: dict[int, FrahmStreaming] = {}
        for n, out in self.data.outputs.items():
            s = self.data.streaming_for(n)
            if s is not None and out.is_on:
                used[s.id] = s
        return list(used.values())

    async def _streaming_tick(self, _now: datetime) -> None:
        await self.async_refresh_streaming()

    async def async_refresh_streaming(self, only: int | None = None) -> None:
        if self._streaming_lock.locked() and only is None:
            return
        async with self._streaming_lock:
            changed = False
            for s in self.streamings_in_use():
                if only is not None and s.id != only:
                    continue
                client = self.linkplay(s)
                try:
                    status = await client.get_status()
                except FrahmError as err:
                    _LOGGER.debug("Streaming %s sem resposta: %s", s.ip, err)
                    if self.streaming_status.pop(s.id, None) is not None:
                        changed = True
                    continue
                key = (status.title, status.artist, status.album)
                old = self.streaming_status.get(s.id)
                if key != self._last_title.get(s.id) or (old and old.image_url is None and status.state == "play"):
                    meta = await client.get_track_metadata() if status.state in ("play", "pause", "load") else {}
                    status.image_url = meta.get("albumArtURI")
                    status.title = status.title or meta.get("title")
                    status.artist = status.artist or meta.get("artist")
                    status.album = status.album or meta.get("album")
                    self._last_title[s.id] = key
                elif old is not None:
                    status.image_url = old.image_url
                if old != status:
                    changed = True
                    self.streaming_status[s.id] = status
                    self.streaming_updated[s.id] = dt_util.utcnow()
            if changed:
                self.async_update_listeners()

    async def async_streaming_command(self, streaming: FrahmStreaming, command: str) -> None:
        try:
            await self.linkplay(streaming).player_command(command)
        except FrahmError as err:
            raise HomeAssistantError(f"O streaming {streaming.ip} não respondeu: {err}") from err
        await asyncio.sleep(0.5)
        await self.async_refresh_streaming(only=streaming.id)

    async def async_group_command(self, output: int, **params: Any) -> None:
        slaves = self.data.slaves_of(output)
        if not slaves or not set(params) <= GROUP_PARAMS:
            await self.async_command(output, **params)
            return
        await self.async_command([output, *slaves], **params)

    async def async_set_volume(self, output: int, volume: int) -> None:
        volume = max(0, min(100, volume))
        targets = [output, *self.data.slaves_of(output)]
        stereo = [t for t in targets if self.data.outputs[t].stereo != 0]
        if stereo:
            await self.async_command(stereo if len(stereo) > 1 else stereo[0], volume=volume)
        for t in targets:
            out = self.data.outputs[t]
            if out.stereo != 0:
                continue
            top = max(out.volume_l, out.volume_r)
            if top > 0:
                left, right = round(volume * out.volume_l / top), round(volume * out.volume_r / top)
            else:
                left = right = volume
            await self.async_command(t, volume_esq=left, volume_dir=right)

    async def async_join(self, master: int, members: list[int]) -> None:
        members = [m for m in members if m != master]
        if not members:
            return
        for m in list(members):
            members += [s for s in self.data.slaves_of(m) if s not in members and s != master]
        out = self.data.outputs[master]
        await self.async_command(members, group=self.data.group_value(master))
        await self.async_command(members, input=out.input, stby=out.stby)

    async def async_unjoin(self, output: int) -> None:
        if self.data.master_of(output) is not None:
            await self.async_command(output, group=0)
            return
        slaves = self.data.slaves_of(output)
        if slaves:
            await self.async_command(slaves, group=0)

    async def async_command(self, output: int | list[int] | None, **params: Any) -> None:
        n = self.data.num_outputs
        if isinstance(output, list):
            channel = channel_mask_of(output, n)
        else:
            channel = channel_mask(output, n) if output else "0" * n
        try:
            response = await self.api.command(channel, **params)
        except FrahmAuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(f"Senha do multiroom recusada: {err}") from err
        except FrahmError as err:
            raise HomeAssistantError(f"Comando recusado pelo multiroom: {err}") from err
        changed = apply_command_response(self.data, response)
        if "group" in params:
            g = int(params["group"])
            targets = output if isinstance(output, list) else [output] if output else []
            for t in targets:
                o = self.data.outputs.get(t)
                if o is not None and g != self.data.group_value(t) and o.group != g:
                    o.group = g
                    changed = True
        if changed:
            self.async_update_listeners()
        await self.async_request_refresh()
        if {"input", "stby"} & set(params):
            self.hass.async_create_task(self.async_refresh_streaming())
