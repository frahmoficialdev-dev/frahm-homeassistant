"""Frahm Multiroom: api."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
import html
import json
import logging
import re
import socket
from typing import Any
from xml.etree import ElementTree

import aiohttp

_LOGGER = logging.getLogger(__name__)

HTTP_PORT = 80
SOCKET_PORT = 8899
DESCRIPTION_PORT = 59152
SSDP_ADDR = "239.255.255.250"
SSDP_PORT = 1900
SSDP_ST = "urn:schemas-upnp-org:device:Frahm_multiroom:1"

REQUEST_TIMEOUT = 10
RETRY_DELAYS = (0.5, 1.5)
NUM_INPUTS = 4


class FrahmError(Exception):
    """Erro genérico de comunicação com o produto."""


class FrahmConnectionError(FrahmError):
    """O produto não respondeu (rede, timeout)."""


class FrahmAuthError(FrahmError):
    """O produto tem senha e ela não foi enviada ou está errada."""


class FrahmCommandError(FrahmError):
    """O produto recusou o comando."""


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


@dataclass
class FrahmOutput:
    number: int
    name: str = ""
    name_l: str | None = None
    name_r: str | None = None
    relay_name: str = ""
    input: int = 1
    signal: int = 0
    volume: int = 0
    volume_l: int = 100
    volume_r: int = 100
    stereo: int = 1
    mute: int = 0
    mute_l: int = 0
    mute_r: int = 0
    bass: int = 50
    treble: int = 50
    stby: int = 0
    lim: int = 100
    relay: int = 0
    relay_group: int = 0
    group: int = 0
    sensor: int = 0

    @property
    def is_on(self) -> bool:
        return self.stby == 0


@dataclass
class FrahmInput:
    number: int
    source: int
    names: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        if 0 <= self.source < len(self.names) and self.names[self.source]:
            return self.names[self.source]
        return f"Entrada {self.number}"


@dataclass
class FrahmInfo:
    project: str
    generation: int
    firmware: str
    version: str
    mac: str
    mac_lan: str
    ip: str
    has_password: bool
    num_outputs: int
    audio_link_id: int = 0
    hardware: str = ""

    @property
    def unique_id(self) -> str:
        return format_mac(self.mac)

    @property
    def model(self) -> str:
        return self.project.removeprefix("FRAHM_")


@dataclass
class FrahmStreaming:
    id: int
    ip: str
    mac: str = ""
    input: int = 0
    https: bool = False
    off: bool = False

    @property
    def base_url(self) -> str:
        return ("https://" if self.https else "http://") + self.ip


def streaming_input(stream_id: int, num_outputs: int) -> int:
    if num_outputs >= 6:
        return 2 + stream_id
    return 4 if stream_id == 1 else 0


@dataclass
class FrahmState:
    info: FrahmInfo
    eco: int
    outputs: dict[int, FrahmOutput]
    inputs: list[FrahmInput]
    streamings: dict[int, FrahmStreaming] = field(default_factory=dict)

    @property
    def num_outputs(self) -> int:
        return len(self.outputs)

    def input(self, number: int) -> FrahmInput | None:
        for i in self.inputs:
            if i.number == number:
                return i
        return None

    def streaming_for(self, output: int) -> FrahmStreaming | None:
        out = self.outputs.get(output)
        if out is None:
            return None
        entrada = self.input(out.input)
        if entrada is None or entrada.source != 1:
            return None
        for s in self.streamings.values():
            if s.input == out.input and not s.off:
                return s
        return None

    def master_of(self, output: int) -> int | None:
        out = self.outputs.get(output)
        if out is None or out.group == 0:
            return None
        aid = self.info.audio_link_id
        m = out.group - aid
        if out.group // 10 * 10 != aid or m == output or m not in self.outputs:
            return None
        return m

    def slaves_of(self, master: int) -> list[int]:
        return [n for n in sorted(self.outputs) if n != master and self.master_of(n) == master]

    def group_of(self, output: int) -> list[int]:
        master = self.master_of(output) or output
        slaves = self.slaves_of(master)
        return [master, *slaves] if slaves else []

    def group_value(self, master: int) -> int:
        return self.info.audio_link_id + master

    @property
    def source_list(self) -> list[str]:
        return [i.name for i in self.inputs]

    def input_name(self, number: int) -> str | None:
        for i in self.inputs:
            if i.number == number:
                return i.name
        return None

    def input_number(self, name: str) -> int | None:
        for i in self.inputs:
            if i.name == name:
                return i.number
        return None


def format_mac(mac: str) -> str:
    hexa = re.sub(r"[^0-9a-fA-F]", "", mac or "").lower()
    if len(hexa) != 12:
        return (mac or "").lower()
    return ":".join(hexa[i : i + 2] for i in range(0, 12, 2))


def parse_info(status_ex: dict[str, Any], num_outputs: int | None = None) -> FrahmInfo:
    ip = status_ex.get("eth2") or status_ex.get("apcli0") or ""
    if num_outputs is None:
        num_outputs = len(status_ex.get("channels") or [])
    return FrahmInfo(
        project=str(status_ex.get("project", "FRAHM")),
        generation=_int(status_ex.get("generation"), 1),
        firmware=str(status_ex.get("firmware", "")),
        version=str(status_ex.get("version", "")),
        mac=str(status_ex.get("mac", "")),
        mac_lan=str(status_ex.get("mac_lan", "")),
        ip=str(ip),
        has_password=str(status_ex.get("senha", "0")) == "1",
        num_outputs=num_outputs,
        audio_link_id=_int(status_ex.get("audio_link_id")),
        hardware=str(status_ex.get("hardware") or ""),
    )


def parse_streamings(status_ex: dict[str, Any], num_outputs: int) -> dict[int, FrahmStreaming]:
    https = str(status_ex.get("protocolo_stream", "")).lower().startswith("https")
    result: dict[int, FrahmStreaming] = {}
    for item in status_ex.get("streaming") or []:
        sid = _int(item.get("id"))
        ip = str(item.get("ip") or "").strip()
        entrada = streaming_input(sid, num_outputs)
        if sid <= 0 or not ip or entrada == 0:
            continue
        result[sid] = FrahmStreaming(
            id=sid,
            ip=ip,
            mac=str(item.get("mac") or ""),
            input=entrada,
            https=https,
            off=str(item.get("stby", "0")) == "1",
        )
    return result


def parse_inputs(status_ex: dict[str, Any]) -> list[FrahmInput]:
    result: list[FrahmInput] = []
    for pos, item in enumerate(status_ex.get("inputs") or [], start=1):
        values = item.get("values") or []
        names = ["", ""]
        for v in values:
            idx = _int(v.get("id"), -1)
            if idx in (0, 1):
                names[idx] = str(v.get("value") or v.get("name") or "")
        result.append(
            FrahmInput(number=_int(item.get("input"), pos), source=_int(item.get("source")), names=names)
        )
    return result


def parse_state(status_ex: dict[str, Any], player: dict[str, Any]) -> FrahmState:
    names = {_int(c.get("channel")): c for c in status_ex.get("channels") or []}
    relays = {_int(r.get("relay")): r for r in status_ex.get("relays") or []}
    outputs: dict[int, FrahmOutput] = {}
    for c in player.get("channels") or []:
        n = _int(c.get("channel"))
        if n <= 0:
            continue
        nm = names.get(n, {})
        outputs[n] = FrahmOutput(
            number=n,
            name=str(nm.get("DeviceName") or f"Saída {n}"),
            name_l=nm.get("DeviceName_L"),
            name_r=nm.get("DeviceName_R"),
            relay_name=str(relays.get(n, {}).get("name") or f"Relé {n}"),
            input=_int(c.get("input"), 1),
            signal=_int(c.get("signal")),
            volume=_int(c.get("volume")),
            volume_l=_int(c.get("volume_l"), 100),
            volume_r=_int(c.get("volume_r"), 100),
            stereo=_int(c.get("stereo"), 1),
            mute=_int(c.get("mute")),
            mute_l=_int(c.get("mute_l")),
            mute_r=_int(c.get("mute_r")),
            bass=_int(c.get("bass"), 50),
            treble=_int(c.get("treble"), 50),
            stby=_int(c.get("stby")),
            lim=_int(c.get("lim"), 100),
            relay=_int(c.get("relay")),
            relay_group=_int(c.get("relay_group")),
            group=_int(c.get("group")),
            sensor=_int(c.get("sensor")),
        )
    return FrahmState(
        info=parse_info(status_ex, len(outputs)),
        eco=_int(status_ex.get("eco")),
        outputs=outputs,
        inputs=parse_inputs(status_ex),
        streamings=parse_streamings(status_ex, len(outputs)),
    )


def channel_mask_of(outputs: Iterable[int], num_outputs: int) -> str:
    sel = set(outputs)
    return "".join("1" if num_outputs - i in sel else "0" for i in range(num_outputs))


def channel_mask(output: int, num_outputs: int) -> str:
    if not 1 <= output <= num_outputs:
        raise ValueError(f"saída {output} fora de 1..{num_outputs}")
    return "".join("1" if num_outputs - i == output else "0" for i in range(num_outputs))


def outputs_from_mask(mask: str) -> list[int]:
    n = len(mask)
    return [n - i for i, ch in enumerate(mask) if ch == "1"]


SOCKET_FIELDS: dict[str, str] = {
    "VOL": "volume",
    "VOLL": "volume_l",
    "VOLR": "volume_r",
    "VLL": "volume_l",
    "VLR": "volume_r",
    "MUT": "mute",
    "MUTL": "mute_l",
    "MUTR": "mute_r",
    "MUL": "mute_l",
    "MUR": "mute_r",
    "SBY": "stby",
    "INP": "input",
    "BAS": "bass",
    "TRE": "treble",
    "LIM": "lim",
    "SEN": "sensor",
}


@dataclass
class SocketMessage:
    raw: str
    command: str
    attr: str | None = None
    value: int | None = None
    outputs: list[int] = field(default_factory=list)

    @property
    def is_keepalive(self) -> bool:
        return self.command == "KEE"

    @property
    def needs_full_refresh(self) -> bool:
        return self.attr is None and not self.is_keepalive


def parse_socket_line(line: str, num_outputs: int) -> SocketMessage | None:
    line = line.strip()
    if not (line.startswith("[AXX") and line.endswith("]")):
        return None
    parts = line[1:-1].split("+")
    if len(parts) < 2:
        return None
    msg = SocketMessage(raw=line, command=parts[1])
    attr = SOCKET_FIELDS.get(msg.command)
    if attr and len(parts) == 4:
        value, mask = parts[2], parts[3]
        if value.isdigit() and len(mask) == num_outputs and set(mask) <= {"0", "1"}:
            msg.attr = attr
            msg.value = int(value)
            msg.outputs = outputs_from_mask(mask)
    elif len(parts) >= 3:
        mask = parts[-1]
        if len(mask) == num_outputs and set(mask) <= {"0", "1"}:
            msg.outputs = outputs_from_mask(mask)
    return msg


def apply_values(state: FrahmState, outputs: Iterable[int], values: dict[str, int]) -> bool:
    changed = False
    for n in outputs:
        out = state.outputs.get(n)
        if out is None:
            continue
        for attr, value in values.items():
            if getattr(out, attr, None) != value:
                setattr(out, attr, value)
                changed = True
    return changed


RESPONSE_FIELDS: dict[str, str] = {
    "volume": "volume",
    "volume_esq": "volume_l",
    "volume_dir": "volume_r",
    "mute": "mute",
    "mute_esq": "mute_l",
    "mute_dir": "mute_r",
    "stby": "stby",
    "input": "input",
    "bass": "bass",
    "treble": "treble",
    "rele": "relay",
    "stereo": "stereo",
    "lim": "lim",
}


def apply_command_response(state: FrahmState, response: dict[str, Any]) -> bool:
    mask = str(response.get("channel", ""))
    if len(mask) != state.num_outputs:
        return False
    values = {attr: _int(response[key]) for key, attr in RESPONSE_FIELDS.items() if key in response}
    changed = apply_values(state, outputs_from_mask(mask), values)
    if "eco" in response:
        eco = _int(response["eco"])
        if state.eco != eco:
            state.eco = eco
            changed = True
    return changed


class FrahmApi:
    def __init__(
        self,
        host: str,
        session: aiohttp.ClientSession,
        password: str | None = None,
        port: int = HTTP_PORT,
    ) -> None:
        m = re.fullmatch(r"\s*([^:\s]+):(\d{1,5})\s*", host or "")
        if m and port == HTTP_PORT:
            host, port = m.group(1), int(m.group(2))
        self.host = host.strip()
        self.port = port
        self.password = password or None
        self._session = session
        self._lock = asyncio.Lock()

    @property
    def session(self) -> aiohttp.ClientSession:
        return self._session

    @property
    def base_url(self) -> str:
        return f"http://{self.host}" if self.port == HTTP_PORT else f"http://{self.host}:{self.port}"

    async def _get(self, path: str, params: dict[str, str] | None = None) -> tuple[int, Any]:
        url = self.base_url + path
        for attempt, delay in enumerate((*RETRY_DELAYS, None)):
            try:
                async with self._lock:
                    async with self._session.get(
                        url, params=params, timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
                    ) as resp:
                        body = await resp.read()
                        status = resp.status
            except (aiohttp.ClientConnectorError, asyncio.TimeoutError) as err:
                raise FrahmConnectionError(f"{self.host}: {err!r}") from err
            except (aiohttp.ClientError, OSError) as err:
                if delay is None:
                    raise FrahmConnectionError(f"{self.host}: {err!r}") from err
                _LOGGER.debug("%s fechou a conexão (tentativa %d): %r", self.host, attempt + 1, err)
                await asyncio.sleep(delay)
                continue
            if status == 503:
                if delay is None:
                    raise FrahmConnectionError(f"{self.host}: ocupado (HTTP 503)")
                _LOGGER.debug("%s ocupado (tentativa %d)", self.host, attempt + 1)
                await asyncio.sleep(delay)
                continue
            break
        text = body.decode("utf-8", errors="replace")
        try:
            data: Any = json.loads(text)
        except ValueError:
            data = text
        return status, data

    async def get_status_ex(self) -> dict[str, Any]:
        status, data = await self._get("/httpapi.asp", {"command": "getStatusEx"})
        if status != 200 or not isinstance(data, dict):
            raise FrahmError(f"getStatusEx inválido (HTTP {status})")
        return data

    async def get_player_status(self) -> dict[str, Any]:
        status, data = await self._get("/httpapi.asp", {"command": "getPlayerStatus"})
        if status != 200 or not isinstance(data, dict) or "channels" not in data:
            raise FrahmError(f"getPlayerStatus inválido (HTTP {status})")
        return data

    async def get_state(self) -> FrahmState:
        status_ex = await self.get_status_ex()
        player = await self.get_player_status()
        return parse_state(status_ex, player)

    async def command(self, channel: str, **params: Any) -> dict[str, Any]:
        query: dict[str, str] = {"channel": channel}
        query.update({k: str(v) for k, v in params.items()})
        if self.password:
            query["senha"] = self.password
        status, data = await self._get("/frahm", query)
        if isinstance(data, dict) and "ERRO" in data:
            erro = str(data["ERRO"])
            if "senha" in erro.lower():
                raise FrahmAuthError(erro)
            raise FrahmCommandError(erro)
        if status != 200 or not isinstance(data, dict):
            raise FrahmCommandError(f"resposta inesperada (HTTP {status}): {data!r}")
        return data

    async def check_password(self, num_outputs: int) -> None:
        await self.command("0" * num_outputs)


UPNP_PORT = 49152
UPNP_AVTRANSPORT = "/upnp/control/rendertransport1"

LINKPLAY_MODES: dict[int, str] = {
    1: "AirPlay",
    2: "DLNA",
    10: "Rede",
    11: "USB",
    20: "Rede",
    31: "Spotify",
    32: "TIDAL",
    36: "Qobuz",
    40: "Linha",
    41: "Bluetooth",
    43: "Óptico",
    47: "Linha 2",
    99: "Multiroom",
}

LINKPLAY_NO_CONTROLS = {40, 43, 47}

LINKPLAY_COMMANDS = {"play", "pause", "resume", "onepause", "stop", "next", "prev"}


def _linkplay_text(value: Any) -> str | None:
    text = str(value or "").strip()
    if text and len(text) % 2 == 0 and re.fullmatch(r"[0-9A-Fa-f]+", text):
        try:
            text = bytes.fromhex(text).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            pass
    text = text.strip()
    if not text or text.lower() in ("unknown", "un_known", "null"):
        return None
    return text


@dataclass
class StreamingStatus:
    state: str = "none"
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    mode: int = -1
    position: float | None = None
    duration: float | None = None
    volume: int | None = None
    image_url: str | None = None

    @property
    def app_name(self) -> str | None:
        return LINKPLAY_MODES.get(self.mode)

    @property
    def has_controls(self) -> bool:
        return self.state in ("play", "pause", "load") and self.mode not in LINKPLAY_NO_CONTROLS


def parse_linkplay_status(data: dict[str, Any]) -> StreamingStatus:
    totlen = _int(data.get("totlen"))
    return StreamingStatus(
        state=str(data.get("status") or "none").lower(),
        title=_linkplay_text(data.get("Title")),
        artist=_linkplay_text(data.get("Artist")),
        album=_linkplay_text(data.get("Album")),
        mode=_int(data.get("mode"), -1),
        position=_int(data.get("curpos")) / 1000 if totlen else None,
        duration=totlen / 1000 if totlen else None,
        volume=_int(data.get("vol"), -1) if "vol" in data else None,
    )


def parse_track_metadata(soap: str) -> dict[str, str]:
    m = re.search(r"<TrackMetaData>(.*?)</TrackMetaData>", soap, re.S)
    if not m or not m.group(1).strip():
        return {}
    didl = html.unescape(m.group(1).strip())
    try:
        root = ElementTree.fromstring(didl)
    except ElementTree.ParseError:
        return {}
    found: dict[str, str] = {}
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag in ("albumArtURI", "title", "artist", "album") and el.text and el.text.strip():
            found.setdefault(tag, el.text.strip())
    art = found.get("albumArtURI", "")
    if not art.lower().startswith(("http://", "https://")) or art.lower() in ("un_known", "unknown"):
        found.pop("albumArtURI", None)
    return found


GET_POSITION_INFO = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
    's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
    '<u:GetPositionInfo xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">'
    "<InstanceID>0</InstanceID></u:GetPositionInfo></s:Body></s:Envelope>"
)


class LinkPlayClient:
    def __init__(self, streaming: FrahmStreaming, session: aiohttp.ClientSession) -> None:
        self.streaming = streaming
        self._session = session

    @property
    def _upnp_url(self) -> str:
        ip = self.streaming.ip
        host = ip if ":" in ip else f"{ip}:{UPNP_PORT}"
        return f"http://{host}{UPNP_AVTRANSPORT}"

    async def _get(self, command: str) -> str:
        url = f"{self.streaming.base_url}/httpapi.asp?command={command}"
        try:
            async with self._session.get(
                url, ssl=False, timeout=aiohttp.ClientTimeout(total=5)
            ) as resp:
                body = await resp.read()
                if resp.status != 200:
                    raise FrahmError(f"streaming {self.streaming.ip}: HTTP {resp.status}")
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
            raise FrahmConnectionError(f"streaming {self.streaming.ip}: {err!r}") from err
        return body.decode("utf-8", errors="replace")

    async def get_status(self) -> StreamingStatus:
        text = await self._get("getPlayerStatus")
        try:
            data = json.loads(text)
        except ValueError as err:
            raise FrahmError(f"streaming {self.streaming.ip}: resposta inválida") from err
        return parse_linkplay_status(data)

    async def get_track_metadata(self) -> dict[str, str]:
        try:
            async with self._session.post(
                self._upnp_url,
                data=GET_POSITION_INFO,
                headers={
                    "Content-Type": 'text/xml; charset="utf-8"',
                    "SOAPACTION": '"urn:schemas-upnp-org:service:AVTransport:1#GetPositionInfo"',
                },
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status != 200:
                    return {}
                return parse_track_metadata(await resp.text(errors="replace"))
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return {}

    async def player_command(self, command: str) -> None:
        if command not in LINKPLAY_COMMANDS:
            raise ValueError(command)
        await self._get(f"setPlayerCmd:{command}")


class FrahmSocketListener:
    def __init__(
        self,
        host: str,
        on_line: Callable[[str], None],
        on_connect: Callable[[], None] | None = None,
        on_disconnect: Callable[[], None] | None = None,
        port: int = SOCKET_PORT,
        idle_timeout: float = 200,
        retry_min: float = 5,
        retry_max: float = 60,
    ) -> None:
        self.host = host
        self.port = port
        self._on_line = on_line
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        self._idle_timeout = idle_timeout
        self._retry_min = retry_min
        self._retry_max = retry_max
        self._task: asyncio.Task | None = None
        self.connected = False

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run(), name=f"frahm_socket_{self.host}")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        delay = self._retry_min
        while True:
            writer = None
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=REQUEST_TIMEOUT
                )
                self.connected = True
                delay = self._retry_min
                _LOGGER.debug("Socket %s:%s conectado", self.host, self.port)
                if self._on_connect:
                    self._on_connect()
                while True:
                    raw = await asyncio.wait_for(reader.readline(), timeout=self._idle_timeout)
                    if not raw:
                        raise ConnectionResetError("conexão fechada pelo produto")
                    line = raw.decode("utf-8", errors="replace").strip()
                    if line:
                        self._on_line(line)
            except asyncio.CancelledError:
                raise
            except (OSError, asyncio.TimeoutError, ConnectionError) as err:
                _LOGGER.debug("Socket %s:%s caiu (%r), nova tentativa em %ss", self.host, self.port, err, delay)
            finally:
                if writer is not None:
                    writer.close()
                if self.connected:
                    self.connected = False
                    if self._on_disconnect:
                        self._on_disconnect()
            await asyncio.sleep(delay)
            delay = min(delay * 2, self._retry_max)


M_SEARCH = (
    "M-SEARCH * HTTP/1.1\r\n"
    f"HOST: {SSDP_ADDR}:{SSDP_PORT}\r\n"
    'MAN: "ssdp:discover"\r\n'
    "MX: 2\r\n"
    f"ST: {SSDP_ST}\r\n"
    "\r\n"
)


def parse_ssdp_response(data: str) -> dict[str, str] | None:
    headers: dict[str, str] = {}
    for line in data.replace("\r\n", "\n").split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().upper()] = v.strip()
    if headers.get("ST") != SSDP_ST:
        return None
    m = re.match(r"https?://([^:/]+)", headers.get("LOCATION", ""))
    if not m:
        return None
    return {"host": m.group(1), "mac": headers.get("MAC", ""), "location": headers["LOCATION"]}


class _SsdpProtocol(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.found: dict[str, dict[str, str]] = {}

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        found = parse_ssdp_response(data.decode("utf-8", errors="replace"))
        if found:
            self.found[found["host"]] = found


async def discover(timeout: float = 3.0) -> list[dict[str, str]]:
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    sock.bind(("", 0))
    transport, protocol = await loop.create_datagram_endpoint(_SsdpProtocol, sock=sock)
    try:
        for _ in range(2):
            transport.sendto(M_SEARCH.encode(), (SSDP_ADDR, SSDP_PORT))
            await asyncio.sleep(timeout / 2)
    finally:
        transport.close()
    return sorted(protocol.found.values(), key=lambda d: d["host"])
