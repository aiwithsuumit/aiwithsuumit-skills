"""
AI with Suumit - Documentary audio: a calm cinematic music bed, documentary sound effects, final mix.

    from docaudio import Score
    s = Score(80)                                         # length in seconds
    s.mood(0, 20, "curious")                              # curious | tense | dark | hopeful | epic | calm
    s.mood(20, 30, "dark")
    s.whoosh(19.7); s.impact(20.0); s.stamp(25.2); s.typewriter(30.1, 31.5); s.paper(40.0); s.riser(58, 60)
    s.save("music.wav")

The music is quiet on purpose: it sits under the narration. Chord moods are hand-written progressions
played by soft pads, a low drone and a gentle plucked motif.

MIT License - Copyright (c) 2026 AI with Suumit
"""
import math, os, re, subprocess, sys, wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docengine import find_ffmpeg

SR = 44100
_SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

def hz(note):
    m = re.fullmatch(r"([A-G])([#b]?)(\d)", note)
    semi = _SEMI[m[1]] + (1 if m[2] == "#" else -1 if m[2] == "b" else 0)
    return 440.0 * 2 ** ((12 * (int(m[3]) + 1) + semi - 69) / 12)

MOODS = {   # chords (lowest note first) and seconds per chord
    "curious": (["A2 E3 A3 C4", "F2 C3 F3 A3", "C3 G3 C4 E4", "G2 D3 G3 B3"], 4.0),
    "calm":    (["D3 A3 D4 F#4", "B2 F#3 B3 D4", "G2 D3 G3 B3", "A2 E3 A3 C#4"], 5.0),
    "tense":   (["D2 A2 D3 F3", "D2 A2 C#3 F3", "Bb1 F2 Bb2 D3", "A1 E2 A2 C#3"], 3.0),
    "dark":    (["C2 G2 C3 Eb3", "Ab1 Eb2 Ab2 C3", "F1 C2 F2 Ab2", "G1 D2 G2 B2"], 4.5),
    "hopeful": (["C3 G3 C4 E4", "G2 D3 G3 B3", "A2 E3 A3 C4", "F2 C3 F3 A3"], 3.5),
    "epic":    (["D2 A2 D3 F3 A3", "Bb1 F2 Bb2 D3 F3", "F2 C3 F3 A3 C4", "C2 G2 C3 E3 G3"], 3.0),
}

class Score:
    def __init__(self, duration):
        self.dur = duration
        self.music = np.zeros(int(SR * (duration + 3)))
        self.sfx = np.zeros_like(self.music)
        self.rng = np.random.default_rng(11)

    def _put(self, buf, t0, x):
        i = int(t0 * SR)
        if i < 0:
            x, i = x[-i:], 0
        e = min(len(buf), i + len(x))
        if e > i:
            buf[i:e] += x[:e - i]

    def _pad(self, f, dur, vol):
        n = int(SR * dur)
        t = np.arange(n) / SR
        x = sum(np.sin(2 * np.pi * f * d * t + ph) for d, ph in ((1.0, 0), (1.003, 1.3), (0.997, 2.1))) / 3
        x += 0.25 * np.sin(2 * np.pi * f * 2 * t)
        env = np.minimum(1, t / 1.2) * np.minimum(1, (dur - t) / 1.2)
        return x * env * vol

    def _pluck(self, f, dur, vol):
        n = int(SR * dur)
        t = np.arange(n) / SR
        x = (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2 * t) + 0.15 * np.sin(2 * np.pi * f * 3 * t))
        return x * np.exp(-t * 3.5) * np.minimum(1, t / 0.005) * vol

    def mood(self, t0, t1, name="curious", vol=1.0, motif=True):
        """Fill t0..t1 with a mood: pad chords, a low drone and (optionally) a soft plucked motif."""
        chords, step = MOODS[name]
        t, k = t0, 0
        while t < t1 - 0.5:
            notes = [hz(n) for n in chords[k % len(chords)].split()]
            dur = min(step + 1.2, t1 - t + 1.0)
            for f in notes:
                self._put(self.music, t, self._pad(f, dur, 0.05 * vol))
            self._put(self.music, t, self._pad(notes[0] / 2, dur, 0.06 * vol))
            if motif and name not in ("dark",):
                for j, f in enumerate(notes[1:] + notes[1:2]):
                    self._put(self.music, t + j * step / 4, self._pluck(f * 2, 1.6, 0.025 * vol))
            if name in ("tense", "epic"):
                for j in range(int(step * 2)):
                    self._put(self.music, t + j * 0.5, self._pluck(notes[0], 0.4, 0.05 * vol))
            t += step
            k += 1

    # ---- sound effects
    def _noise(self, dur, smooth=1):
        x = self.rng.uniform(-1, 1, int(SR * dur))
        return np.convolve(x, np.ones(smooth) / smooth, "same") if smooth > 1 else x

    def whoosh(self, t, dur=0.7, vol=0.25):
        x = self._noise(dur, 30)
        tt = np.arange(len(x)) / SR
        self._put(self.sfx, t - dur * 0.6, x * np.sin(np.pi * tt / dur) ** 2 * vol * 3)

    def impact(self, t, vol=0.6):
        n = int(SR * 1.6); tt = np.arange(n) / SR
        f = 60 * np.exp(-tt * 2) + 32
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.2)
        self._put(self.sfx, t, (x + self._noise(1.6, 12) * np.exp(-tt * 9) * 0.6) * vol)

    def stamp(self, t, vol=0.5):
        n = int(SR * 0.3); tt = np.arange(n) / SR
        x = np.sin(2 * np.pi * 110 * tt) * np.exp(-tt * 18) + self._noise(0.3, 3) * np.exp(-tt * 40) * 0.8
        self._put(self.sfx, t, x * vol)

    def typewriter(self, t0, t1, rate=11, vol=0.25):
        t = t0
        while t < t1:
            n = int(SR * 0.03); tt = np.arange(n) / SR
            self._put(self.sfx, t + self.rng.uniform(-0.02, 0.02), self._noise(0.03, 2) * np.exp(-tt * 140) * vol)
            t += 1 / rate

    def paper(self, t, vol=0.2):
        x = self._noise(0.45, 4); tt = np.arange(len(x)) / SR
        self._put(self.sfx, t, (x - np.convolve(x, np.ones(9) / 9, "same")) * np.sin(np.pi * tt / 0.45) * vol * 2)

    def pop(self, t, vol=0.15):
        n = int(SR * 0.12); tt = np.arange(n) / SR
        f = 500 * np.exp(-tt * 20) + 300
        self._put(self.sfx, t, np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 30) * vol)

    def riser(self, t0, t1, vol=0.18):
        n = int(SR * (t1 - t0)); tt = np.arange(n) / SR
        k = tt / max(tt[-1], 0.01)
        x = self._noise(t1 - t0, 6) * k ** 2 + np.sin(2 * np.pi * np.cumsum(200 + 600 * k ** 2) / SR) * k ** 2 * 0.3
        self._put(self.sfx, t0, x * vol)

    def chime(self, t, vol=0.12):
        for j, f in enumerate((hz("E5"), hz("B5"), hz("E6"))):
            self._put(self.sfx, t + j * 0.07, self._pluck(f, 2.5, vol))

    def save(self, path="music.wav"):
        n = int(SR * self.dur)
        m = self.music[:n] / (np.abs(self.music[:n]).max() or 1) * 0.55
        s = self.sfx[:n]
        a = m + s
        a = np.tanh(a * 1.1)
        fade = min(n, SR * 3)
        a[-fade:] *= np.linspace(1, 0, fade)
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((a * 32000).astype(np.int16).tobytes())
        print("wrote", path)
        return path


def mux(video, out, music=None, vo=None, music_vol=None, offset=0.0):
    """Mix the silent video with music and/or narration. offset = where a partial render starts."""
    ff = find_ffmpeg()
    cmd = [ff, "-y", "-v", "error", "-i", video]
    seek = ["-ss", f"{offset:.3f}"] if offset else []
    if music and vo:
        mv = 0.3 if music_vol is None else music_vol
        cmd += seek + ["-i", music] + seek + ["-i", vo, "-filter_complex",
                f"[1:a]volume={mv}[m];[2:a]volume=1.0[v];[v][m]amix=inputs=2:duration=longest:normalize=0,"
                "loudnorm=I=-14:TP=-1.5[a]", "-map", "0:v", "-map", "[a]"]
    elif music or vo:
        cmd += seek + ["-i", music or vo, "-filter_complex", "[1:a]loudnorm=I=-14:TP=-1.5[a]", "-map", "0:v", "-map", "[a]"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out]
    subprocess.run(cmd, check=True)
    print("wrote", out)
    return out
