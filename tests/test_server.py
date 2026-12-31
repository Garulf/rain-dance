import numpy as np
import pytest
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


def test_stream_and_controls():
    key = client.post("/api/play", json={"storm": settings}).json()["id"]
    path = f"/api/play/{key}"
    assert client.get(path).json()["speed"] == 30
    assert client.put(path, json={**settings, "speed": 0}).status_code == 422
    assert (
        client.put(path, json={**settings, "speed": 60, "sleep": 0.7}).json()["duration"] == 900
    )
    stream = client.get(f"/stream/{key}.mp3")
    assert stream.headers["content-type"] == "audio/mpeg"
    assert stream.content.startswith(b"\xff") and len(stream.content) > 1024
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
