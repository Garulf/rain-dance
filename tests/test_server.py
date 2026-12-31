import io

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from raindance import speakers
from raindance.audio import Passage, Storm, Weather
from raindance.server import app, sessions

client = TestClient(app)
settings = {
    "start": {"x": 0.25, "y": 0.72},
    "end": {"x": 0.75, "y": 0.28},
    "speed": 30,
    "volume": 65,
    "rain": 75,
    "wind": 35,
    "thunder": 60,
    "position": 0,
    "sleep": 0,
    "repeat": False,
}


def test_passage():
    storm = Storm(**settings)
    passage = Passage(storm)
    _, start, _ = passage.timeline
    assert storm.duration == 1800
    assert passage.state(start + 900)[1:] == (0.5, 900)
    assert passage.state(start + 1801)[2] < 0
    assert storm.location(0.5) == (1, 0)
    assert storm.location(1)[1] > 0
    passage.update(storm.model_copy(update={"repeat": True, "sleep": 1900}))
    _, start, _ = passage.timeline
    assert passage.state(start + 1890)[1:] == pytest.approx((0.05, 10))


def test_distance_and_mute():
    storm = Storm(**settings)

    def rms(position, volume):
        engine = Weather(3)
        engine.time = 1
        for _ in range(2):
            block = engine.block(storm.model_copy(update={"volume": volume}), position, 120)
        return np.std(np.frombuffer(block, dtype="<i2").astype(float), axis=0)

    assert rms(0.5, 60) > 2 * rms(0, 60)
    assert rms(0, 0) == 0


def test_outside_filter_preserves_rumble_and_softens_rain():
    from raindance.audio import FRAMES, RATE, WindowFilter

    window = WindowFilter()
    t = np.arange(FRAMES) / RATE
    tones = np.sin(2 * np.pi * t[:, None] * [100, 5000])
    assert np.array_equal(window(tones, False), tones)
    for _ in range(4):
        filtered = window(tones, True)
    spectrum = np.abs(np.fft.rfft(filtered, axis=0)).sum(axis=1)
    bins = np.fft.rfftfreq(len(tones), 1 / RATE)
    assert spectrum[bins == 100].item() > len(tones) * 0.3
    assert spectrum[bins == 5000].item() < len(tones) * 0.1
    for _ in range(4):
        window(tones, False)
    assert not window(np.zeros_like(tones), True).any()


def test_outside_filter_fades_and_returns_to_original_mix():
    storm = Storm(**settings)
    assert not storm.outside
    reference, toggled = Weather(42), Weather(42)
    differences = []
    for enabled in [False] * 10 + [True] * 4 + [False] * 4:
        dry = reference.block(storm, 0.5, 60)
        mixed = toggled.block(storm.model_copy(update={"outside": enabled}), 0.5, 60)
        differences.append(
            np.std(np.frombuffer(mixed, "<i2").astype(float) - np.frombuffer(dry, "<i2"))
        )
    assert max(differences[:10]) == 0
    assert 0 < differences[10] < differences[11] < differences[12]
    assert differences[14] > differences[15] > differences[16] > differences[17] == 0


@pytest.mark.parametrize(("extension", "mime"), [("mp3", "audio/mpeg"), ("flac", "audio/flac")])
def test_stream_and_controls(extension, mime):
    key = client.post("/api/play", json={"storm": settings}).json()["id"]
    path = f"/api/play/{key}"
    assert client.get(path).json()["speed"] == 30
    assert client.put(path, json={**settings, "speed": 0}).status_code == 422
    url = f"/stream/{key}.{extension}"
    assert client.head(url).headers["content-type"] == mime
    assert client.options(url).headers["access-control-allow-origin"] == "*"
    assert not sessions[key].connected[extension].is_set()
    assert client.get(f"/stream/{key}.wav").status_code == 404
    assert (
        client.put(path, json={**settings, "speed": 60, "sleep": 0.7}).json()["duration"] == 900
    )
    stream = client.get(url, headers={"Range": "bytes=0-"})
    assert stream.headers["content-type"] == mime
    assert sessions[key].connected[extension].is_set()
    assert len(stream.content) > 1024
    if extension == "mp3":
        assert stream.content.startswith(b"\xff")
    else:
        assert stream.content.startswith(b"fLaC")
        with sf.SoundFile(io.BytesIO(stream.content)) as audio:
            assert audio.samplerate == 32000
            assert audio.channels == 2
            assert np.std(audio.read(9600)) > 0
    assert client.delete(path).is_success
    assert client.get(path).status_code == 404


def test_cast(monkeypatch):
    calls = []
    monkeypatch.setattr(speakers, "cast", lambda device, key, item: calls.append((device, key)))
    key = client.post("/api/play", json={"storm": settings, "speaker": "office"}).json()["id"]
    assert calls == [("office", key)]
    assert not sessions[key].stopped
    monkeypatch.setenv("STREAM_BASE_URL", "http://example.local:8080/")
    assert speakers.stream_base("speaker") == "http://example.local:8080"
    assert (
        client.delete(f"/api/play/{key}", headers={"sec-fetch-site": "cross-site"}).status_code
        == 403
    )


def test_strikes_reach_home_after_a_distance_delay():
    from raindance.audio import Strike

    storm = Storm(**settings)
    passage = Passage(storm)
    now = passage.next_strike
    passage.lightning(now, storm, 0)
    (strike,) = passage.strikes
    assert strike.at == now
    assert strike.arrival > now + 10
    assert Strike(10, 0.5, 0.5).arrival == 10
    assert passage.lightning(strike.arrival - 0.05, storm, 0)[0] == strike
    passage.lightning(now + 60, storm.model_copy(update={"thunder": 0}), 0)
    assert not passage.strikes


def test_rain_crossfades_several_minutes_without_dropouts():
    from raindance.audio import FRAMES, RainLayer

    for name in ("leaves", "drizzle"):
        layer = RainLayer(name, np.random.default_rng(90))
        for _ in range(1800):
            data = layer.block()
            assert data.shape == (FRAMES, 2)
            assert 0.01 < np.std(data) < 0.2


def test_thunder_varies_and_carries_on_smaller_speakers():
    from raindance.audio import RATE, THUNDER, Strike

    close, distant = Weather(24), Weather(24)
    assert not close.thunder([]).any()
    rolls = set()
    for _ in THUNDER:

        def render(engine, x):
            start = engine.thunder([Strike(0, x, 0.5)])
            return np.concatenate([start] + [engine.thunder([]) for _ in range(220)])

        nearby = render(close, 0.5)
        far = render(distant, 0.85)
        assert np.std(nearby) > 2 * np.std(far)
        assert not close.rolls
        rolls.add(close.last_roll)
        mono = nearby[: RATE * 6].mean(axis=1)
        bins = np.fft.rfftfreq(len(mono), 1 / RATE)
        spectrum = np.abs(np.fft.rfft(mono))
        assert np.linalg.norm(spectrum[(bins > 150) & (bins < 2500)]) / len(mono) > 0.003
    assert rolls == set(THUNDER)


def test_failed_cast_ends_stream(monkeypatch):
    def reject(device, key, item):
        raise speakers.CastError("Speaker is muted.")

    monkeypatch.setattr(speakers, "cast", reject)
    response = client.post("/api/play", json={"storm": settings, "speaker": "office"})
    assert response.status_code == 502
    assert response.json()["detail"] == "Speaker is muted."
    assert list(sessions.values())[-1].stopped
