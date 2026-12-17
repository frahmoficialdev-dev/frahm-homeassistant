"""Frahm Multiroom: media_player."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import FrahmConfigEntry
from .coordinator import FrahmCoordinator
from .api import FrahmStreaming, StreamingStatus
from .entity import FrahmEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: FrahmConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(FrahmMediaPlayer(coordinator, n) for n in sorted(coordinator.data.outputs))


class FrahmMediaPlayer(FrahmEntity, MediaPlayerEntity):
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_volume_step = 0.05

    BASE_FEATURES = (
        MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.GROUPING
    )
    STREAMING_FEATURES = (
        MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
    )

    def __init__(self, coordinator: FrahmCoordinator, output: int) -> None:
        super().__init__(coordinator, output, "player")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.coordinator.player_entities[self._output] = self.entity_id

    async def async_will_remove_from_hass(self) -> None:
        self.coordinator.player_entities.pop(self._output, None)
        await super().async_will_remove_from_hass()

    @property
    def name(self) -> str:
        return self.out.name

    @property
    def _streaming(self) -> FrahmStreaming | None:
        return self.coordinator.data.streaming_for(self._output)

    @property
    def _stream_status(self) -> StreamingStatus | None:
        s = self._streaming
        return self.coordinator.streaming_status.get(s.id) if s else None

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        st = self._playing_status()
        if st is not None and st.has_controls:
            return self.BASE_FEATURES | self.STREAMING_FEATURES
        return self.BASE_FEATURES

    @property
    def state(self) -> MediaPlayerState:
        if not self.out.is_on:
            return MediaPlayerState.OFF
        st = self._stream_status
        if self._streaming is not None and st is not None:
            return {
                "play": MediaPlayerState.PLAYING,
                "load": MediaPlayerState.BUFFERING,
                "pause": MediaPlayerState.PAUSED,
            }.get(st.state, MediaPlayerState.IDLE)
        return MediaPlayerState.PLAYING

    def _playing_status(self) -> StreamingStatus | None:
        st = self._stream_status
        if st is None or not self.out.is_on or st.state not in ("play", "pause", "load"):
            return None
        return st

    @property
    def media_content_type(self) -> MediaType | None:
        return MediaType.MUSIC if self._playing_status() else None

    @property
    def media_title(self) -> str | None:
        st = self._playing_status()
        return st.title if st else None

    @property
    def media_artist(self) -> str | None:
        st = self._playing_status()
        return st.artist if st else None

    @property
    def media_album_name(self) -> str | None:
        st = self._playing_status()
        return st.album if st else None

    @property
    def media_image_url(self) -> str | None:
        st = self._playing_status()
        return st.image_url if st else None

    @property
    def media_duration(self) -> float | None:
        st = self._playing_status()
        return st.duration if st else None

    @property
    def media_position(self) -> float | None:
        st = self._playing_status()
        return st.position if st else None

    @property
    def media_position_updated_at(self) -> datetime | None:
        s = self._streaming
        return self.coordinator.streaming_updated.get(s.id) if s and self._playing_status() else None

    @property
    def app_name(self) -> str | None:
        st = self._playing_status()
        return st.app_name if st else None

    async def _stream_cmd(self, command: str) -> None:
        s = self._streaming
        if s is None:
            raise ServiceValidationError(
                f"{self.out.name} não está numa entrada de streaming: use a entrada do streaming"
            )
        await self.coordinator.async_streaming_command(s, command)

    async def async_media_play(self) -> None:
        st = self._stream_status
        await self._stream_cmd("resume" if st and st.state == "pause" else "play")

    async def async_media_pause(self) -> None:
        await self._stream_cmd("pause")

    async def async_media_stop(self) -> None:
        await self._stream_cmd("stop")

    async def async_media_next_track(self) -> None:
        await self._stream_cmd("next")

    async def async_media_previous_track(self) -> None:
        await self._stream_cmd("prev")

    @property
    def group_members(self) -> list[str]:
        ents = self.coordinator.player_entities
        return [ents[n] for n in self.coordinator.data.group_of(self._output) if n in ents]

    def _outputs_of(self, entity_ids: list[str]) -> list[int]:
        by_entity = {e: n for n, e in self.coordinator.player_entities.items()}
        outros = [e for e in entity_ids if e not in by_entity]
        if outros:
            raise ServiceValidationError(
                "Só dá para agrupar ambientes do mesmo multiroom: " + ", ".join(outros)
            )
        return [by_entity[e] for e in entity_ids]

    async def async_join_players(self, group_members: list[str]) -> None:
        members = self._outputs_of(group_members)
        master = self.coordinator.data.master_of(self._output) or self._output
        await self.coordinator.async_join(master, members)

    async def async_unjoin_player(self) -> None:
        await self.coordinator.async_unjoin(self._output)

    @property
    def volume_level(self) -> float:
        out = self.out
        if out.stereo == 0:
            return max(out.volume_l, out.volume_r) / 100
        return out.volume / 100

    @property
    def is_volume_muted(self) -> bool:
        return self.out.mute == 1

    @property
    def source(self) -> str | None:
        return self.coordinator.data.input_name(self.out.input)

    @property
    def source_list(self) -> list[str]:
        return self.coordinator.data.source_list

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        out = self.out
        data = self.coordinator.data
        attrs: dict[str, Any] = {
            "saida": out.number,
            "entrada": out.input,
            "estereo": out.stereo == 1,
            "grave": out.bass,
            "agudo": out.treble,
            "grupo": out.group,
        }
        master = data.master_of(self._output)
        if master is not None:
            attrs["mestre"] = self.coordinator.player_entities.get(master)
            attrs["multiroom"] = f"Segue {data.outputs[master].name}"
        elif slaves := data.slaves_of(self._output):
            attrs["multiroom"] = f"Mestre de {len(slaves)}"
        s = self._streaming
        if s is not None:
            attrs["streaming"] = s.id
            attrs["streaming_ip"] = s.ip
        return attrs

    async def async_turn_on(self) -> None:
        await self.coordinator.async_group_command(self._output, stby=0)

    async def async_turn_off(self) -> None:
        await self.coordinator.async_group_command(self._output, stby=1)

    async def async_set_volume_level(self, volume: float) -> None:
        await self.coordinator.async_set_volume(self._output, round(volume * 100))

    async def async_mute_volume(self, mute: bool) -> None:
        await self.coordinator.async_group_command(self._output, mute=1 if mute else 0)

    async def async_select_source(self, source: str) -> None:
        number = self.coordinator.data.input_number(source)
        if number is None:
            raise ServiceValidationError(
                f"Entrada '{source}' não existe. Opções: {', '.join(self.source_list)}"
            )
        await self.coordinator.async_group_command(self._output, input=number)
