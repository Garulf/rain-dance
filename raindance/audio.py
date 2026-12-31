import io
import math
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from random import Random
from time import monotonic

import lameenc
import numpy as np
import soundfile as sf
from pydantic import BaseModel, Field
from scipy.signal import butter, sosfilt

RATE = 32000
FRAMES = 3200
STEP = FRAMES / RATE
SOUNDS = Path(__file__).parent / "sounds"
THUNDER = ("crack", "double", "echo", "hollow", "rumble", "deep", "rolling")


class Point(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class Storm(BaseModel):
    start: Point
    end: Point
    speed: int = Field(ge=5, le=80)
    rain: int = Field(ge=0, le=100)
    wind: int = Field(ge=0, le=100)
    thunder: int = Field(ge=0, le=100)
    volume: int = Field(ge=0, le=100)
    repeat: bool
    outside: bool = False
    position: float = Field(ge=0, le=1)
    sleep: float = Field(ge=0, le=43200)

    @property
    def duration(self):
        miles = math.hypot(26 * (self.start.x - self.end.x), 17 * (self.start.y - self.end.y))
        return max(60, round(3600 * miles / self.speed))

    def location(self, position):
        x = self.start.x + (self.end.x - self.start.x) * position - 0.5
        y = self.start.y + (self.end.y - self.start.y) * position - 0.5
        return math.exp(-((x / 0.21) ** 2 + (y / 0.30) ** 2)), x


@dataclass(frozen=True)
class Strike:
    at: float
    x: float
    y: float

    @property
    def miles(self):
        return math.hypot(26 * (self.x - 0.5), 17 * (self.y - 0.5))

    @property
    def arrival(self):
        return self.at + self.miles * 1609.344 / 343


class Passage:
    def __init__(self, storm):
        self.update(storm)
        self.stopped = False
        self.listeners = 0
        self.last_seen = monotonic()
        self.random = Random()
        self.next_strike = self.last_seen + 2
        self.strikes = []

    def lightning(self, now, storm, position):
        if not storm.thunder:
            self.strikes.clear()
            self.next_strike = now + 2
        if now >= self.next_strike:
            center_x = storm.start.x + (storm.end.x - storm.start.x) * position
            center_y = storm.start.y + (storm.end.y - storm.start.y) * position
            angle = self.random.uniform(0, math.tau)
            radius = self.random.uniform(0.066, 0.135)
            x = center_x + radius * math.cos(angle)
            y = center_y + radius * math.sin(angle) * 1.3
            self.strikes.append(Strike(now, min(0.98, max(0.02, x)), min(0.97, max(0.03, y))))
            self.next_strike = now + 5 + self.random.expovariate(storm.thunder / 850)
            self.strikes = [strike for strike in self.strikes if now - strike.at < 100]
        return [s for s in self.strikes if now <= s.arrival < now + STEP]

    def update(self, storm):
        now = monotonic()
        self.timeline = (storm, now - storm.position * storm.duration, now + storm.sleep)

    def state(self, now):
        storm, start, deadline = self.timeline
        elapsed = now - start
        left = deadline - now if storm.sleep else math.inf
        if not storm.repeat:
            left = min(left, storm.duration - elapsed)
        return storm, (elapsed / storm.duration) % 1, left


class Band:
    def __init__(self, low, high):
        self.sos = butter(2, (low, high), btype="bandpass", fs=RATE, output="sos")
        self.memory = np.zeros((len(self.sos), 2, 2))

    def __call__(self, samples):
        out, self.memory = sosfilt(self.sos, samples, axis=0, zi=self.memory)
        return out


class WindowFilter:
    def __init__(self):
        self.lowpass = butter(2, 1250, fs=RATE, output="sos")
        self.memory = np.zeros((len(self.lowpass), 2, 2))
        self.reflections = np.zeros((int(0.023 * RATE), 2))
        self.blend = 0.0

    def __call__(self, samples, enabled):
        if not enabled and self.blend == 0:
            return samples

        muffled, self.memory = sosfilt(self.lowpass, samples, axis=0, zi=self.memory)
        history = np.concatenate((self.reflections, muffled))
        self.reflections[:] = history[-len(self.reflections) :]
        room = 0.72 * muffled + 0.10 * samples
        for channel, delay in enumerate((int(0.013 * RATE), int(0.023 * RATE))):
            room[:, channel] += 0.09 * history[-FRAMES - delay : -delay, 1 - channel]

        target = float(enabled)
        end = self.blend + np.clip(target - self.blend, -STEP / 0.3, STEP / 0.3)
        blend = np.linspace(self.blend, end, FRAMES)[:, None]
        self.blend = end
        if end == 0:
            self.memory.fill(0)
            self.reflections.fill(0)
        return samples + blend * (room - samples)


@cache
def recording(name):
    samples, rate = sf.read(SOUNDS / f"{name}.ogg", dtype="float32")
    if rate != RATE or samples.shape[1:] != (2,):
        raise ValueError(f"Expected stereo {RATE} Hz recording: {name}")
    samples.flags.writeable = False
    return samples


class RainLayer:
    fade = np.linspace(0, np.pi / 2, 2 * RATE, dtype="float32").reshape(-1, FRAMES, 1)
    fade_in = np.sin(fade)
    fade_out = np.cos(fade)

    def __init__(self, name, rng):
        self.blocks = recording(name).reshape(-1, FRAMES, 2)
        self.rng = rng
        self.cursor = rng.integers(len(self.blocks) - len(self.fade))
        self.end = len(self.blocks)

    def block(self):
        current = self.blocks[self.cursor]
        i = self.cursor - (self.end - len(self.fade))
        self.cursor += 1
        if i < 0:
            return current
        # Vary both splice points so individual drops do not repeat on a fixed beat.
        if i == 0:
            self.start = self.rng.integers(int(6 / STEP))
        mixed = current * self.fade_out[i] + self.blocks[self.start + i] * self.fade_in[i]
        if self.cursor == self.end:
            self.cursor = self.start + len(self.fade)
            self.end = len(self.blocks) - self.rng.integers(int(6 / STEP))
        return mixed


class Weather:
    def __init__(self, seed=None):
        self.random = np.random.default_rng(seed)
        self.drizzle = RainLayer("drizzle", self.random)
        self.leaves = RainLayer("leaves", self.random)
        self.window = WindowFilter()
        self.gust = Band(75, 450)
        self.rolls = []
        self.order = []
        self.last_roll = None
        self.time = 0
        self.breeze = 0
        self.previous = np.zeros(3)
        self.gain = np.zeros(2)

    def thunder(self, arrivals):
        for strike in arrivals:
            if not self.order:
                self.order = list(self.random.permutation(THUNDER))
                if self.order[-1] == self.last_roll:
                    self.order.reverse()
            self.last_roll = self.order.pop()
            roll = recording(self.last_roll)
            if self.random.random() < 0.5:
                roll = roll[:, ::-1]
            gain = self.random.uniform(0.94, 1.12) / (1 + 0.16 * strike.miles)
            self.rolls.append((roll, gain))

        output = np.zeros((FRAMES, 2))
        active = []
        for roll, gain in self.rolls:
            part = roll[:FRAMES]
            output[: len(part)] += part * gain
            if len(roll) > FRAMES:
                active.append((roll[FRAMES:], gain))
        self.rolls = active
        return output

    def block(self, storm, position, left, arrivals=()):
        rng = self.random
        near, x = storm.location(position)
        rain = storm.rain / 100 * (0.19 + near * 0.81)
        wind = storm.wind / 100 * (0.42 + near * 0.58)
        thunder = storm.thunder / 100
        self.breeze = self.breeze * 0.976 + rng.normal(0, 0.055)
        target = np.array([rain, wind * np.clip(1 + self.breeze, 0.25, 1.7), thunder])
        levels = np.linspace(self.previous, target, FRAMES)
        self.previous = target
        intensity = levels[:, :1]
        mix = self.drizzle.block() * (0.78 - 0.34 * intensity)
        mix += self.leaves.block() * (0.27 + 0.41 * intensity)
        mix *= intensity
        mix += self.gust(rng.standard_normal((FRAMES, 2))) * 0.28 * levels[:, 1:2]
        mix += self.thunder(arrivals) * levels[:, 2:] * 1.55
        mix = self.window(mix, storm.outside)
        pan = 0.42 * x
        gain = np.array([1 - pan, 1 + pan]) * storm.volume / 100
        gain *= min(1, self.time + STEP, max(0, left - STEP) / 6)
        mix *= np.linspace(self.gain, gain, FRAMES)
        self.gain = gain
        self.time += STEP
        return (np.tanh(mix * 1.75) * 31000).astype("<i2").tobytes()


def encoder():
    codec = lameenc.Encoder()
    codec.set_channels(2)
    codec.set_in_sample_rate(RATE)
    codec.set_bit_rate(128)
    codec.set_quality(3)
    return codec


class FlacEncoder:
    def __init__(self):
        self.buffer = io.BytesIO()
        self.writer = sf.SoundFile(self.buffer, "w", RATE, 2, format="FLAC", subtype="PCM_16")
        self.offset = 0

    def encode(self, pcm):
        self.writer.buffer_write(pcm, "int16")
        chunk = self.buffer.getvalue()[self.offset :]
        # libsndfile seeks back into STREAMINFO on close. Reserve its header space
        # while draining audio frames so the final frame isn't overwritten.
        self.offset = 42
        self.buffer.seek(self.offset)
        self.buffer.truncate()
        return chunk

    def flush(self):
        self.writer.close()
        return self.buffer.getvalue()[self.offset :]
