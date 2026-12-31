import math
from dataclasses import dataclass
from random import Random
from time import monotonic

import lameenc
import numpy as np
from pydantic import BaseModel, Field
from scipy.signal import butter, sosfilt

RATE = 32000
FRAMES = 3200
STEP = FRAMES / RATE
T = np.arange(FRAMES) / RATE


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
    def arrival(self):
        miles = math.hypot(26 * (self.x - 0.5), 17 * (self.y - 0.5))
        return self.at + miles * 1609.344 / 343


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


class Weather:
    def __init__(self, seed=None):
        self.random = np.random.default_rng(seed)
        self.shower = Band(380, 6500)
        self.patter = Band(900, 3800)
        self.window = WindowFilter()
        self.gust = Band(75, 450)
        self.rumble = Band(32, 155)
        self.crack = Band(130, 1300)
        self.tail = np.zeros((FRAMES, 2))
        self.rolls = []
        self.time = 0
        self.breeze = 0
        self.previous = np.zeros(3)
        self.gain = np.zeros(2)

    def drops(self, density):
        # Each impact excites a short resonance that can carry across block boundaries.
        rng = self.random
        count = rng.poisson(4 + 44 * density)
        samples = np.arange(720)
        offsets = rng.integers(0, FRAMES, (count, 1))
        phases = rng.uniform(650, 3900, (count, 1)) * (2 * np.pi / RATE) * samples
        tones = np.sin(phases) * np.exp(-samples / rng.uniform(36, 180, (count, 1)))
        tones *= rng.uniform(0.015, 0.18, (count, 1))
        block = np.zeros((FRAMES + 720, 2))
        block[:FRAMES] = self.tail
        pans = rng.uniform(0, 1, (count, 1))
        for i, pan in enumerate((pans, 1 - pans)):
            np.add.at(block[:, i], offsets + samples, tones * (0.25 + pan))
        self.tail[:720] = block[FRAMES:]
        return block[:FRAMES]

    def thunder(self, near, arrivals):
        rng = self.random
        for _ in arrivals:
            duration = rng.uniform(6, 14)
            for delay in sorted([0, *rng.uniform(0.15, 4, rng.integers(3, 9))]):
                self.rolls.append(
                    (self.time + delay, duration * rng.uniform(0.24, 1), 1 / (1 + delay))
                )
        self.rolls = [r for r in self.rolls if self.time < r[0] + r[1]]
        if not self.rolls:
            return 0
        envelope = np.zeros(FRAMES)
        for start, length, power in self.rolls:
            age = np.maximum(0, self.time + T - start)
            envelope += (
                power
                * (1 - np.exp(-age * (5 + near * 25)))
                * np.maximum(0, 1 - age / length) ** 3
            )
        noise = rng.standard_normal((FRAMES, 2))
        noise += rng.standard_normal((FRAMES, 1))
        return (self.rumble(noise) * 1.4 + self.crack(noise) * 0.13 * near) * envelope[:, None]

    def block(self, storm, position, left, arrivals=()):
        rng = self.random
        near, x = storm.location(position)
        rain = storm.rain / 100 * (0.19 + near * 0.81)
        wind = storm.wind / 100 * (0.42 + near * 0.58)
        thunder = storm.thunder / 100 * (0.38 + near * 0.62)
        self.breeze = self.breeze * 0.976 + rng.normal(0, 0.055)
        target = np.array([rain, wind * np.clip(1 + self.breeze, 0.25, 1.7), thunder])
        levels = np.linspace(self.previous, target, FRAMES)
        self.previous = target
        bed = self.shower(rng.standard_normal((FRAMES, 2))) * 0.10
        impacts = self.patter(
            rng.standard_normal((FRAMES, 2)) * (rng.random((FRAMES, 2)) < 0.05)
        )
        mix = (bed + impacts * 0.21 + self.drops(rain)) * levels[:, :1]
        mix += self.gust(rng.standard_normal((FRAMES, 2))) * 0.44 * levels[:, 1:2]
        mix += self.thunder(near, arrivals) * levels[:, 2:]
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
