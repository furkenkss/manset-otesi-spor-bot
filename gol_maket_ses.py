"""Gol maketinin sesi: tribün, vuruşlar ve marimba tıngırtısı. Hepsi sentez; hazır müzik ya da kayıt yok."""
from __future__ import annotations

import wave

import numpy as np

SR = 44100


def _at(knots, s):
    """Sahne anının videodaki yeri; o parçada yoksa None."""
    for (a, x), (b, y) in zip(knots, knots[1:]):
        if y > x and x <= s <= y:
            return a + (b - a) * (s - x) / (y - x)
    return None


def write(path, dur: float, v_goal: float, v_replay: float, v_end: float, knots: tuple, kicks: list, seed: int = 4) -> None:
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros((2, n))

    def T(d):
        return np.arange(int(d * SR)) / SR

    def add(v, x, g=1.0, pan=0.0):
        i = int(v * SR)
        if 0 <= i < n:
            x = x[:n - i]
            out[0, i:i + len(x)] += x * g * (1 - max(0, pan))
            out[1, i:i + len(x)] += x * g * (1 + min(0, pan))

    def low(x, w):
        c = np.cumsum(x, axis=-1)
        return (c[..., w:] - c[..., :-w]) / w

    def freq(m):
        return 440 * 2 ** ((m - 69) / 12)

    def kick(p):
        k = T(.16)
        f = 95 + 190 * np.exp(-k * 55)
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-k * 28) + .35 * rng.standard_normal(len(k)) * np.exp(-k * 190)) * p

    def marimba(m, a, d=.5):
        k = T(d)
        f = freq(m)
        return a * (np.sin(2*np.pi*f*k) * np.exp(-k*7) + .35 * np.sin(2*np.pi*f*3.93*k) * np.exp(-k*22)) * np.minimum(1, k / .002)

    def pluck(m, a, d):
        p = int(SR / freq(m))
        b = rng.uniform(-1, 1, p)
        y = np.empty(int(d * SR))
        for i in range(0, len(y), p):
            q = min(p, len(y) - i)
            y[i:i + q] = b[:q]
            b = .5 * (b + np.roll(b, 1)) * .994
        return y * a

    # Tribün uğultusu: gole doğru yükselir, golde patlar
    z = rng.standard_normal((2, n + 4096))
    bed = low(z, 26)[:, :n] - low(z, 420)[:, :n]
    bed /= np.abs(bed).max()
    env = .13 * (1 + .3 * np.sin(t * 1.7)) + .156 * np.clip((t - v_goal + 3) / 3, 0, 1) ** 2 * (t < v_goal)
    env += np.where(t >= v_goal, .85 * np.minimum(1, (t - v_goal) / .12) * np.exp(-np.maximum(0, t - v_goal - .9) / 1.5), 0)
    env *= np.where(t > v_end, np.maximum(.35, 1 - (t - v_end) * 2), 1)
    out += bed * env

    for s, p in kicks:
        for i, k in enumerate(knots):
            v = _at(k, s)
            if v is not None:
                add(v, kick(p), .8 if i == 0 else .55)

    chords = ((60, 64, 67, 72), (57, 60, 64, 69), (65, 69, 72, 77), (67, 71, 74, 79))
    beat = .22
    for i in range(int((dur - .8) / beat)):
        v, ch = i * beat, chords[(i // 8) % 4]
        if v_goal - .3 < v < v_goal + .9:          # gol anında müzik susar
            continue
        add(v, marimba(ch[(0, 2, 1, 3, 2, 1, 3, 2)[i % 8]] + 12, .13), 1, .3 * (-1) ** i)
        if i % 4 == 0:
            add(v, pluck(ch[0] - 24, .3, .6))
        if i % 2:
            k = T(.06)
            add(v, np.diff(rng.standard_normal(len(k) + 1)) * np.exp(-k * 60) * .03)
    for i, m in enumerate((72, 76, 79, 84, 88)):
        add(v_goal + .15 + i * .1, marimba(m, .28, .9))
    k = T(.35)
    add(v_goal + .08, np.diff(rng.standard_normal(len(k) + 1)) * np.exp(-k * 12) * .12)              # file sesi
    add(v_replay - .15, np.diff(rng.standard_normal(len(k) + 1)) * np.sin(np.pi * k / .35) * .07)    # tekrara geçiş
    out *= np.minimum(1, (dur - t) / .4)
    out = np.tanh(out * 1.2)
    out = np.clip(out / np.abs(out).max() * .85, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out.T * 32000).astype("<i2").tobytes())
