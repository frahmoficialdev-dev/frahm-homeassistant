"""Frahm Multiroom: config_flow."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any
from urllib.parse import urlparse

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

try:
    from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo
except ImportError:
    from homeassistant.components.ssdp import SsdpServiceInfo

from . import api as frahm
from .api import FrahmApi, FrahmAuthError, FrahmError, FrahmInfo, parse_info
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PASSWORD_SCHEMA = vol.Schema(
    {vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


class FrahmConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._host: str | None = None
        self._info: FrahmInfo | None = None
        self._discovered: list[dict[str, str]] | None = None

    async def _read_info(self, host: str) -> FrahmInfo:
        api = FrahmApi(host, async_get_clientsession(self.hass))
        return parse_info(await api.get_status_ex())

    async def _check_password(self, password: str) -> None:
        assert self._host and self._info
        api = FrahmApi(self._host, async_get_clientsession(self.hass), password)
        await api.check_password(self._info.num_outputs)

    def _create(self, password: str | None = None) -> ConfigFlowResult:
        assert self._host and self._info
        data: dict[str, Any] = {CONF_HOST: self._host}
        if password:
            data[CONF_PASSWORD] = password
        return self.async_create_entry(title=f"Frahm {self._info.model}", data=data)

    async def _after_identified(self) -> ConfigFlowResult:
        assert self._info
        if self._info.has_password:
            return await self.async_step_password()
        return self._create()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            try:
                info = await self._read_info(host)
            except FrahmError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(info.unique_id)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                self._host, self._info = host, info
                return await self._after_identified()

        if self._discovered is None:
            try:
                self._discovered = await frahm.discover()
            except OSError as err:
                _LOGGER.debug("Busca SSDP falhou: %r", err)
                self._discovered = []
        configured = {e.data.get(CONF_HOST) for e in self._async_current_entries()}
        options = [
            SelectOptionDict(value=d["host"], label=f"{d['host']} ({d['mac']})" if d["mac"] else d["host"])
            for d in self._discovered
            if d["host"] not in configured
        ]
        if options:
            field: Any = SelectSelector(
                SelectSelectorConfig(options=options, custom_value=True, mode=SelectSelectorMode.DROPDOWN)
            )
            schema = vol.Schema({vol.Required(CONF_HOST, default=options[0]["value"]): field})
        else:
            schema = vol.Schema({vol.Required(CONF_HOST): str})
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"found": str(len(options))},
        )

    async def async_step_password(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            try:
                await self._check_password(password)
            except FrahmAuthError:
                errors["base"] = "invalid_auth"
            except FrahmError:
                errors["base"] = "cannot_connect"
            else:
                return self._create(password)
        return self.async_show_form(
            step_id="password",
            data_schema=PASSWORD_SCHEMA,
            errors=errors,
            description_placeholders={"host": self._host or ""},
        )

    async def async_step_ssdp(self, discovery_info: SsdpServiceInfo) -> ConfigFlowResult:
        host = urlparse(discovery_info.ssdp_location or "").hostname
        if not host:
            return self.async_abort(reason="cannot_connect")
        try:
            info = await self._read_info(host)
        except FrahmError:
            return self.async_abort(reason="cannot_connect")
        await self.async_set_unique_id(info.unique_id)
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        self._host, self._info = host, info
        self.context["title_placeholders"] = {"name": f"Frahm {info.model}", "host": host}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._info
        if user_input is not None:
            return await self._after_identified()
        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"name": f"Frahm {self._info.model}", "host": self._host or ""},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._host = entry_data[CONF_HOST]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            try:
                self._info = await self._read_info(self._host or "")
                await self._check_password(password)
            except FrahmAuthError:
                errors["base"] = "invalid_auth"
            except FrahmError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_PASSWORD: password}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=PASSWORD_SCHEMA,
            errors=errors,
            description_placeholders={"host": self._host or ""},
        )
