from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from raindance import speakers


@pytest.fixture
def receiver(monkeypatch):
    monkeypatch.setattr(speakers, "PLAYBACK_TIMEOUT", 0)
    device = Mock()
    controller = Mock()
    monkeypatch.setattr(speakers, "DefaultMediaReceiverController", lambda: controller)
    passage = SimpleNamespace(connected={"mp3": Event(), "flac": Event()})
    calls = []

    def play(url, mime, *, title, stream_type, autoplay, callback_function):
        assert title == "Rain Dance" and stream_type == "LIVE" and autoplay
        listener = device.media_controller.register_status_listener.call_args.args[0]
        extension = url.split(".")[-1]
        assert url == f"http://lan/stream/abc.{extension}"
        calls.append(mime)
        on_load = actions[extension]
        if on_load == "unreachable":
            return
        if on_load == "rejected":
            callback_function(True, {"type": "LOAD_FAILED"})
            return
        if on_load == "no_bytes":
            on_load = "PLAYING"
        else:
            passage.connected[extension].set()
        listener.new_media_status(SimpleNamespace(content_id="other", player_state="PLAYING"))
        listener.new_media_status(
            SimpleNamespace(content_id=url, player_state=on_load, idle_reason=None)
        )

    actions = {"mp3": "PLAYING", "flac": "PLAYING"}
    controller.play_media.side_effect = play
    return actions, calls, lambda: speakers.start_playback(device, "http://lan", "abc", passage)


def test_confirm_mp3_playback(receiver):
    _, calls, start = receiver
    start()
    assert calls == ["audio/mpeg"]


@pytest.mark.parametrize("failure", ["BUFFERING", "rejected"])
def test_retry_with_flac(receiver, failure):
    actions, calls, start = receiver
    actions["mp3"] = failure
    start()
    assert calls == ["audio/mpeg", "audio/flac"]


def test_silent_stream_is_not_success(receiver):
    actions, _, start = receiver
    actions.update(mp3="BUFFERING", flac="BUFFERING")
    with pytest.raises(speakers.CastError, match="did not start playback"):
        start()


@pytest.mark.parametrize("failure", ["unreachable", "no_bytes"])
def test_speaker_cannot_fetch(receiver, failure):
    actions, calls, start = receiver
    actions["mp3"] = failure
    with pytest.raises(speakers.CastError, match="LAN stream URL"):
        start()
    assert calls == ["audio/mpeg"]


@pytest.mark.parametrize(("muted", "level"), [(True, 0.5), (False, 0)])
def test_muted_device_is_left_alone(monkeypatch, muted, level):
    info = SimpleNamespace(uuid="studio")
    browser = SimpleNamespace(devices={"studio": info}, zc=Mock())
    monkeypatch.setattr(speakers, "_browser", browser)
    device = Mock()
    device.status = SimpleNamespace(volume_muted=muted, volume_level=level)
    monkeypatch.setattr(
        speakers.pychromecast, "get_chromecast_from_cast_info", Mock(return_value=device)
    )
    with pytest.raises(speakers.CastError, match="muted"):
        speakers.cast("studio", "abc", None)
    device.register_handler.assert_not_called()
    device.disconnect.assert_called_once()
