"""
Minimal VIA raw-HID client focused on lighting.

The Zoom65 EE V2 (Bluetooth / tri-mode PCB) speaks the VIA protocol over USB.
VIA uses a vendor-defined HID interface (usage page 0xFF60, usage 0x61) and
fixed 32-byte reports. Lighting is exposed through the "qmk_rgblight" menu.

Two command dialects exist, depending on the firmware's VIA protocol version:

* protocol >= 11 ("VIA v3"): custom-menu commands with a channel byte
      set:  [0x07, channel, value_id, data...]
      get:  [0x08, channel, value_id]
      save: [0x09, channel]
* protocol <= 10 ("legacy / VIA v2"): lighting commands with a value id
      set:  [0x07, value_id, data...]
      get:  [0x08, value_id]
      save: [0x09]

The VIA desktop/web app picks v3 definitions when protocol >= 11, so this
client does the same, and falls back to the other dialect if the keyboard
answers "unhandled" (0xFF).
"""

from __future__ import annotations

from dataclasses import dataclass

try:
    import hid  # provided by the "hidapi" package on PyPI
except ImportError:  # pragma: no cover - handled by the GUI/CLI
    hid = None

REPORT_SIZE = 32
VIA_USAGE_PAGE = 0xFF60
VIA_USAGE = 0x61

# Known Zoom65 wireless PCB ids (from the VIA keyboards repo, meletrix/zoom65).
KNOWN_IDS = {(0x1EA7, 0x8888): "Meletrix Zoom65 (wireless PCB)"}

# VIA command ids
CMD_GET_PROTOCOL_VERSION = 0x01
CMD_SET_VALUE = 0x07
CMD_GET_VALUE = 0x08
CMD_SAVE = 0x09
CMD_UNHANDLED = 0xFF

# Lighting channels (VIA v3)
CHANNEL_RGBLIGHT = 2
CHANNEL_RGB_MATRIX = 3

# Logical lighting values -> (v3 value id, legacy value id, data length)
BRIGHTNESS = "brightness"
EFFECT = "effect"
SPEED = "speed"
COLOR = "color"
_VALUE_IDS = {
    BRIGHTNESS: (1, 0x80, 1),
    EFFECT: (2, 0x81, 1),
    SPEED: (3, 0x82, 1),
    COLOR: (4, 0x83, 2),  # hue, saturation
}

# Effect list VIA shows for "qmk_rgblight". The index is what is sent to the
# keyboard. The Zoom65 firmware is not stock QMK, so some indices may map to a
# different animation (or repeat) - use the preview to see what you get.
RGBLIGHT_EFFECTS = [
    "All Off", "Solid Color",
    "Breathing 1", "Breathing 2", "Breathing 3", "Breathing 4",
    "Rainbow Mood 1", "Rainbow Mood 2", "Rainbow Mood 3",
    "Rainbow Swirl 1", "Rainbow Swirl 2", "Rainbow Swirl 3",
    "Rainbow Swirl 4", "Rainbow Swirl 5", "Rainbow Swirl 6",
    "Snake 1", "Snake 2", "Snake 3", "Snake 4", "Snake 5", "Snake 6",
    "Knight 1", "Knight 2", "Knight 3",
    "Christmas",
    "Gradient 1", "Gradient 2", "Gradient 3", "Gradient 4", "Gradient 5",
    "Gradient 6", "Gradient 7", "Gradient 8", "Gradient 9", "Gradient 10",
    "RGB Test", "Alternating",
    "Twinkle 1", "Twinkle 2", "Twinkle 3", "Twinkle 4", "Twinkle 5", "Twinkle 6",
]

DIALECT_V3 = "v3"
DIALECT_LEGACY = "legacy"


class ViaError(Exception):
    pass


class UnhandledCommand(ViaError):
    pass


@dataclass
class DeviceInfo:
    path: bytes
    vendor_id: int
    product_id: int
    product: str
    manufacturer: str
    verified_via: bool  # True if the VIA usage page was reported

    @property
    def label(self) -> str:
        name = self.product or KNOWN_IDS.get((self.vendor_id, self.product_id), "Unknown keyboard")
        tag = "" if self.verified_via else "  [unverified]"
        return f"{name}  ({self.vendor_id:04X}:{self.product_id:04X}){tag}"


def _require_hid():
    if hid is None:
        raise ViaError(
            "The 'hidapi' Python package is missing. Install it with:\n"
            "    pip install -r requirements.txt"
        )


def find_keyboards() -> list[DeviceInfo]:
    """Return VIA-capable HID interfaces, best matches first."""
    _require_hid()
    found: dict[bytes, DeviceInfo] = {}
    fallback: dict[bytes, DeviceInfo] = {}
    for d in hid.enumerate():
        info = DeviceInfo(
            path=d["path"],
            vendor_id=d["vendor_id"],
            product_id=d["product_id"],
            product=(d.get("product_string") or "").strip(),
            manufacturer=(d.get("manufacturer_string") or "").strip(),
            verified_via=False,
        )
        if d.get("usage_page") == VIA_USAGE_PAGE and d.get("usage") == VIA_USAGE:
            info.verified_via = True
            found[info.path] = info
        elif (info.vendor_id, info.product_id) in KNOWN_IDS or "zoom" in info.product.lower():
            # Some platforms don't report usage pages; keep likely candidates.
            fallback[info.path] = info

    def rank(i: DeviceInfo):
        is_zoom = (i.vendor_id, i.product_id) in KNOWN_IDS or "zoom" in i.product.lower()
        return (not is_zoom, i.product.lower())

    result = sorted(found.values(), key=rank)
    if not result:
        result = sorted(fallback.values(), key=rank)
    return result


class ViaKeyboard:
    def __init__(self, transport):
        """`transport` needs write(list[int]) and read(n, timeout_ms)."""
        self.dev = transport
        self.protocol_version: int | None = None
        self.dialect: str = DIALECT_V3
        self.channel: int = CHANNEL_RGBLIGHT

    # ----------------------------------------------------------- connection
    @classmethod
    def open(cls, path: bytes) -> "ViaKeyboard":
        _require_hid()
        dev = hid.device()
        try:
            dev.open_path(path)
        except OSError as e:
            raise ViaError(
                f"Could not open the keyboard ({e}).\n"
                "Close VIA / other configurators and make sure the keyboard is "
                "connected with a USB cable in wired mode (FN + Space)."
            ) from e
        return cls(dev)

    def close(self):
        try:
            self.dev.close()
        except Exception:
            pass

    # ------------------------------------------------------------ transport
    def command(self, payload: list[int], timeout_ms: int = 600) -> list[int]:
        if len(payload) > REPORT_SIZE:
            raise ValueError("payload too long")
        report = [0x00] + list(payload) + [0] * (REPORT_SIZE - len(payload))
        written = self.dev.write(report)
        if written is not None and written < 0:
            raise ViaError("Write to keyboard failed")
        # Skip any unrelated reports until we see the echo of our command.
        for _ in range(8):
            resp = self.dev.read(REPORT_SIZE, timeout_ms)
            if not resp:
                raise ViaError("No response from keyboard (timeout). Is it connected by USB cable?")
            resp = list(resp)
            if resp[0] == CMD_UNHANDLED:
                raise UnhandledCommand(f"Keyboard does not handle command {payload[:3]}")
            if resp[0] == payload[0]:
                return resp
        raise ViaError("Unexpected responses from keyboard")

    # ------------------------------------------------------------- protocol
    def get_protocol_version(self) -> int:
        r = self.command([CMD_GET_PROTOCOL_VERSION])
        self.protocol_version = (r[1] << 8) | r[2]
        return self.protocol_version

    def detect_dialect(self, preferred: str | None = None) -> str:
        """Pick v3 or legacy commands and verify the keyboard answers."""
        if self.protocol_version is None:
            self.get_protocol_version()
        if preferred in (DIALECT_V3, DIALECT_LEGACY):
            order = [preferred]
        else:
            first = DIALECT_V3 if self.protocol_version >= 11 else DIALECT_LEGACY
            order = [first, DIALECT_LEGACY if first == DIALECT_V3 else DIALECT_V3]
        last_err: Exception | None = None
        for dialect in order:
            self.dialect = dialect
            try:
                self.get(BRIGHTNESS)
                return dialect
            except UnhandledCommand as e:
                last_err = e
        raise ViaError(f"Keyboard did not accept lighting commands ({last_err})")

    def _addr(self, key: str) -> list[int]:
        v3_id, legacy_id, _ = _VALUE_IDS[key]
        if self.dialect == DIALECT_V3:
            return [self.channel, v3_id]
        return [legacy_id]

    def get(self, key: str) -> list[int]:
        addr = self._addr(key)
        n = _VALUE_IDS[key][2]
        r = self.command([CMD_GET_VALUE, *addr])
        start = 1 + len(addr)
        return r[start:start + n]

    def set(self, key: str, *values: int):
        addr = self._addr(key)
        vals = [max(0, min(255, int(v))) for v in values]
        self.command([CMD_SET_VALUE, *addr, *vals])

    def save(self):
        if self.dialect == DIALECT_V3:
            self.command([CMD_SAVE, self.channel])
        else:
            self.command([CMD_SAVE])

    # ------------------------------------------------------------- helpers
    def read_all(self) -> dict:
        return {
            BRIGHTNESS: self.get(BRIGHTNESS)[0],
            EFFECT: self.get(EFFECT)[0],
            SPEED: self.get(SPEED)[0],
            COLOR: tuple(self.get(COLOR)),
        }

    def write_all(self, state: dict):
        self.set(EFFECT, state[EFFECT])
        self.set(BRIGHTNESS, state[BRIGHTNESS])
        self.set(SPEED, state[SPEED])
        self.set(COLOR, *state[COLOR])
