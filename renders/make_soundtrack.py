"""Synthesizes the soundtrack for coding_agent_screencast.mp4.

Every sound is generated here (no samples), timed to the animation's frames
(24 fps, 192 frames = 8.0 s). Writes a 48 kHz stereo 16-bit WAV.

    python3 make_soundtrack.py out.wav
"""
import sys
import wave

import numpy as np

SR = 48000
FPS = 24
DUR = 8.0
N = int(SR * DUR)
rng = np.random.default_rng(7)

L = np.zeros(N)
R = np.zeros(N)
wet_L = np.zeros(N)  # reverb send
wet_R = np.zeros(N)


def t_of(frame):
    return (frame - 1) / FPS


def add(sig, start, gain=1.0, pan=0.0, wet=0.0):
    """Mix a mono signal in at `start` seconds, pan -1..1, with a reverb send."""
    i = int(start * SR)
    if i >= N:
        return
    sig = sig[: N - i]
    gl = np.cos((pan + 1) * np.pi / 4) * gain
    gr = np.sin((pan + 1) * np.pi / 4) * gain
    L[i : i + len(sig)] += sig * gl
    R[i : i + len(sig)] += sig * gr
    if wet:
        wet_L[i : i + len(sig)] += sig * gl * wet
        wet_R[i : i + len(sig)] += sig * gr * wet


def tt(dur):
    return np.arange(int(dur * SR)) / SR


def env(dur, attack, decay):
    t = tt(dur)
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) / decay)


def biquad_bp(x, fc, q):
    """Band-pass with a per-sample centre frequency (fc: scalar or array)."""
    fc = np.broadcast_to(np.asarray(fc, float), x.shape)
    y = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for n in range(len(x)):
        w0 = 2 * np.pi * fc[n] / SR
        alpha = np.sin(w0) / (2 * q)
        b0, a0 = alpha, 1 + alpha
        a1, a2 = -2 * np.cos(w0), 1 - alpha
        yn = (b0 * x[n] - b0 * x2 - a1 * y1 - a2 * y2) / a0
        x2, x1, y2, y1 = x1, x[n], y1, yn
        y[n] = yn
    return y


def lowpass(x, fc):
    a = np.exp(-2 * np.pi * fc / SR)
    y = np.zeros_like(x)
    acc = 0.0
    for n in range(len(x)):
        acc = (1 - a) * x[n] + a * acc
        y[n] = acc
    return y


def note(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def bell(freq, dur=1.6, bright=1.0):
    t = tt(dur)
    s = np.zeros_like(t)
    for ratio, amp, dec in [(1, 1, 0.9), (2.0, 0.5, 0.5), (2.76, 0.35 * bright, 0.35),
                            (5.4, 0.2 * bright, 0.18), (8.9, 0.1 * bright, 0.1)]:
        s += amp * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-t / (dec * dur / 1.6))
    return s * np.clip(t / 0.002, 0, 1)


# ---- 1. REC blip (frame 1) -------------------------------------------------
blip = np.concatenate([np.sin(2 * np.pi * 880 * tt(0.06)), np.sin(2 * np.pi * 1320 * tt(0.09))])
add(blip * np.concatenate([env(0.06, 0.002, 0.03), env(0.09, 0.002, 0.05)]), 0.03, 0.18, 0.0, 0.2)

# ---- 2. text streaming ticks: one per terminal line revealed (frames 4..32) -
def smooth(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)

ts = np.linspace(t_of(4), t_of(32), 4000)
reveal = 0.05 + 0.95 * smooth((ts - t_of(4)) / (t_of(32) - t_of(4)))
for k in range(3, 52):
    hit = np.argmax(reveal >= k * 0.0195)
    if reveal[hit] < k * 0.0195:
        continue
    click = rng.standard_normal(int(0.008 * SR)) * env(0.008, 0.0005, 0.002)
    click += 0.5 * np.sin(2 * np.pi * 2600 * tt(0.008)) * env(0.008, 0.0005, 0.003)
    add(click, ts[hit], 0.07 * (0.8 + 0.4 * rng.random()), rng.uniform(-0.3, 0.3), 0.1)

# ---- 3. dark ambient pad (0 .. 5.4 s) ---------------------------------------
t = tt(5.6)
pad = sum(a * np.sin(2 * np.pi * f * t + rng.random() * 6)
          for f, a in [(110, 1), (110.6, 0.7), (164.8, 0.6), (220.4, 0.3), (261.6, 0.2)])
pad *= np.clip(t / 1.2, 0, 1) * np.clip((5.6 - t) / 0.6, 0, 1)
add(lowpass(pad, 900), 0.0, 0.05, -0.15, 0.4)
add(lowpass(pad, 900), 0.0, 0.05, 0.15, 0.4)

# ---- 4. camera pull-back whoosh (1.4 .. 2.9 s) ------------------------------
d = 1.5
t = tt(d)
noise = rng.standard_normal(len(t))
sweep = 300 + 2600 * np.sin(np.pi * t / d) ** 2
wh = biquad_bp(noise, sweep, 1.2) * np.sin(np.pi * t / d) ** 2
wh2 = biquad_bp(rng.standard_normal(len(t)), sweep * 0.9, 1.2) * np.sin(np.pi * t / d) ** 2
add(wh, 1.4, 0.55, -0.4, 0.3)   # two decorrelated layers, one per side, for width
add(wh2, 1.45, 0.45, 0.4, 0.3)

# ---- 5. keyboard typing (pose keys every 3 frames, 38..108) ------------------
def key_click(heavy=1.0):
    d = 0.06
    n = rng.standard_normal(int(d * SR))
    top = biquad_bp(n, 3200 + rng.uniform(-500, 500), 2.5) * env(d, 0.0008, 0.006)
    thock = np.sin(2 * np.pi * rng.uniform(170, 230) * tt(d)) * env(d, 0.001, 0.012)
    return top * 1.4 + thock * 0.6 * heavy

for i, f in enumerate(range(38, 109, 3)):
    t0 = t_of(f) + rng.uniform(-0.01, 0.01)
    add(key_click(), t0, 0.32, -0.2 if i % 2 else 0.2, 0.08)
    if rng.random() < 0.55:  # a second key between pose keys, like real typing
        add(key_click(0.6), t0 + rng.uniform(0.04, 0.08), 0.22, rng.uniform(-0.3, 0.3), 0.08)
add(key_click(1.6), t_of(108) + 0.09, 0.38, 0.0, 0.1)  # the final Enter

# ---- 6. riser as the hands go up (4.4 .. 5.15 s) ----------------------------
d = 0.75
t = tt(d)
f = 280 * (1300 / 280) ** (t / d)
riser = np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / d) ** 2
riser += 0.6 * biquad_bp(rng.standard_normal(len(t)), f * 2, 3) * (t / d) ** 3
add(riser, 4.4, 0.16, 0.0, 0.35)

# ---- 7. lightbulb ding (frame 124) ------------------------------------------
add(bell(note(84), 2.2, 0.8), t_of(124), 0.30, 0.1, 0.6)  # C6
add(bell(note(91), 1.6, 0.6), t_of(124) + 0.004, 0.12, -0.1, 0.6)  # G6

# ---- 8. burst whoomp (frame 128) --------------------------------------------
d = 0.9
t = tt(d)
f = 40 + 110 * np.exp(-t / 0.12)
boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(d, 0.004, 0.28)
boom += 0.4 * lowpass(rng.standard_normal(len(t)), 600) * env(d, 0.002, 0.08)
add(boom, t_of(128), 0.75, 0.0, 0.2)

# ---- 9. a tuned pop for each idea appearing (frames 126 + 1.8 i) -------------
penta = [72, 74, 76, 79, 81, 84, 86, 88, 91, 93, 96, 98, 100, 103]  # C major pentatonic
for i in range(14):
    f0 = round(126 + 1.8 * i)
    d = 0.18
    t = tt(d)
    base = note(penta[i])
    glide = base * (0.55 + 0.45 * (1 - np.exp(-t / 0.02)))
    pop = np.sin(2 * np.pi * np.cumsum(glide) / SR) * env(d, 0.002, 0.05)
    add(pop, t_of(f0) + 0.05, 0.16, -0.7 + 1.4 * ((i * 0.618) % 1), 0.5)

# ---- 10. bright imagination chord swell (5.2 .. 8 s) ------------------------
d = DUR - 5.2
t = tt(d)
chord = np.zeros_like(t)
for m in [48, 55, 60, 64, 67, 71, 74, 79]:  # Cmaj9 spread
    fr = note(m)
    for h, a in [(1, 1), (2, 0.35), (3, 0.15)]:
        chord += a * np.sin(2 * np.pi * fr * h * t * (1 + 0.0015 * np.sin(2 * np.pi * 0.3 * t + m)))
chord *= np.clip(t / 0.9, 0, 1) ** 1.5 * np.clip((d - t) / 0.8, 0, 1)
chord = lowpass(chord, 2500)
add(chord, 5.2, 0.035, -0.25, 0.7)
add(chord, 5.21, 0.035, 0.25, 0.7)

# ---- 11. shimmer arpeggio + random sparkle twinkles -------------------------
arp = [72, 76, 79, 84, 88, 91, 96, 91, 88, 84, 79, 76]
for k, t0 in enumerate(np.arange(5.35, 7.6, 0.125)):
    add(bell(note(arp[k % len(arp)]), 0.7, 0.5), t0, 0.05 * (1 - (t0 - 5.35) / 3), np.sin(k * 0.9) * 0.6, 0.7)
for _ in range(26):
    t0 = rng.uniform(5.35, 7.7)
    add(bell(note(rng.choice([96, 98, 100, 103, 105, 108])), 0.5, 1.0), t0, 0.035, rng.uniform(-0.9, 0.9), 0.8)

# ---- reverb: decaying noise impulse response, FFT convolution ---------------
def reverb(x, seconds=1.8, seed=1):
    r = np.random.default_rng(seed)
    t = tt(seconds)
    ir = r.standard_normal(len(t)) * np.exp(-t / (seconds / 6.9))
    ir = lowpass(ir, 6000)
    ir /= np.sqrt(np.sum(ir ** 2))
    n = len(x) + len(ir)
    size = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)
    return y[: len(x)]

L += 0.55 * reverb(wet_L, seed=1)
R += 0.55 * reverb(wet_R, seed=2)

# ---- master: gentle saturation, normalize to -1 dBFS, edge fades -------------
mix = np.stack([L, R])
mix = np.tanh(mix * 1.4) / np.tanh(1.4)
mix *= 10 ** (-1 / 20) / np.max(np.abs(mix))
fade = np.ones(N)
fade[: int(0.01 * SR)] = np.linspace(0, 1, int(0.01 * SR))
fade[-int(0.35 * SR):] = np.linspace(1, 0, int(0.35 * SR))
mix *= fade

out = sys.argv[1] if len(sys.argv) > 1 else "coding_agent_soundtrack.wav"
pcm = (mix.T * 32767).astype(np.int16)
with wave.open(out, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print(f"wrote {out}: {DUR:.2f}s, {SR} Hz stereo")
