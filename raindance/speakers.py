import os
import socket
from contextlib import suppress
from threading import Event, Lock
from time import monotonic

import pychromecast
from pychromecast.controllers.media import DefaultMediaReceiverController, MediaStatusListener

PLAYBACK_TIMEOUT = 15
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


class CastError(Exception):
    pass


class Playback(MediaStatusListener):
    def __init__(self, url):
        self.url = url
        self.done = Event()
        self.playing = False
        self.error = None

    def new_media_status(self, status):
        if status.content_id != self.url:
            return
        if status.player_state == "PLAYING":
            self.playing = True
            self.done.set()
        elif status.idle_reason == "ERROR":
            self.error = "The speaker could not play this stream."
            self.done.set()

    def load_media_failed(self, queue_item_id, error_code):
        self.error = f"The speaker rejected the stream (Cast code {error_code})."
        self.done.set()

    def response(self, sent, data):
        if not sent or (
            data and data.get("type") in {"LOAD_FAILED", "INVALID_REQUEST", "LOAD_CANCELLED"}
        ):
            self.error = "The speaker rejected the playback request."
            self.done.set()


def start_playback(device, base, key, passage):
    receiver = DefaultMediaReceiverController()
    device.register_handler(receiver)
    for extension, mime in (("mp3", "audio/mpeg"), ("flac", "audio/flac")):
        url = f"{base}/stream/{key}.{extension}"
        playback = Playback(url)
        device.media_controller.register_status_listener(playback)
        receiver.play_media(
            url,
            mime,
            title="Rain Dance",
            stream_type="LIVE",
            autoplay=True,
            callback_function=playback.response,
        )
        connected = passage.connected[extension]
        deadline = monotonic() + PLAYBACK_TIMEOUT
        playback.done.wait(PLAYBACK_TIMEOUT)
        if playback.playing and connected.wait(max(0, deadline - monotonic())):
            return
        if extension == "mp3" and (connected.is_set() or playback.error):
            continue
        if playback.error:
            raise CastError(playback.error)
        if not connected.is_set():
            raise CastError(
                f"The speaker did not fetch the {extension.upper()} stream. Check the LAN stream URL and firewall."
            )
        raise CastError("The speaker fetched the stream but did not start playback.")


def cast(device_id, key, passage):
    with _lock:
        devices = list(_browser.devices.values()) if _browser else []
        info = next((d for d in devices if str(d.uuid) == device_id), None)
        if not info:
            raise CastError("Speaker unavailable. Open Cast to speaker and search again.")
        device = pychromecast.get_chromecast_from_cast_info(
            info, _browser.zc, tries=2, retry_wait=1, timeout=5
        )
    try:
        try:
            device.wait(timeout=10)
        except Exception as error:
            raise CastError("Could not reach the speaker. Check that it is online.") from error
        if device.status and (device.status.volume_muted or device.status.volume_level == 0):
            raise CastError(
                "Speaker is muted or its volume is zero. Raise the speaker volume and retry."
            )
        start_playback(device, stream_base(info.host), key, passage)
    finally:
        with suppress(Exception):
            device.disconnect(timeout=3)
