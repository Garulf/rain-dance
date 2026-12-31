import os
import socket
from contextlib import suppress
from threading import Lock

import pychromecast

_lock = Lock()
_browser = None


def speakers():
    global _browser
    with _lock:
        if _browser is not None:
            _browser.stop_discovery()
        devices, _browser = pychromecast.discovery.discover_chromecasts(
            timeout=4, known_hosts=os.getenv("CAST_HOSTS", "").split() or None
        )
        return [{"id": str(d.uuid), "name": d.friendly_name or d.host} for d in devices]


def stream_base(host):
    if url := os.getenv("STREAM_BASE_URL"):
        return url.rstrip("/")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((host, 8009))
        address = sock.getsockname()[0]
    return f"http://{address}:{os.getenv('PORT', '8080')}"


def cast(device_id, key, passage):
    with _lock:
        if not _browser:
            raise ValueError("Discover speakers first")
        info = next(d for d in _browser.devices.values() if str(d.uuid) == device_id)
        device = pychromecast.get_chromecast_from_cast_info(
            info, _browser.zc, tries=1, timeout=6
        )
    try:
        device.wait(timeout=8)
        url = f"{stream_base(info.host)}/stream/{key}.mp3"
        device.media_controller.play_media(
            url, "audio/mpeg", title="Rain Dance", stream_type="LIVE"
        )
        if not passage.connected.wait(15):
            raise TimeoutError("Speaker could not reach the stream")
    finally:
        with suppress(Exception):
            device.disconnect(timeout=3)
