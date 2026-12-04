"""
AI with Suumit - Documentary: line a script up with its voiceover (no AI model, no downloads).

    python align.py script.txt voiceover.mp3        -> timing.json

script.txt: one sentence per line, exactly as spoken.
timing.json: [{"start": 0.31, "end": 3.9, "text": "..."}, ...]
It finds the pauses in the recording and snaps sentence boundaries to them.

MIT License - Copyright (c) 2026 AI with Suumit
"""
import json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docengine import find_ffmpeg


def analyse(audio, noise_db=-35, min_pause=0.25):
    err = subprocess.run([find_ffmpeg(), "-hide_banner", "-i", audio, "-af",
                          f"silencedetect=noise={noise_db}dB:d={min_pause}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return dur, starts, ends


def align(script, audio):
    lines = [l.strip() for l in open(script, encoding="utf-8") if l.strip()]
    dur, starts, ends = analyse(audio)
    gaps = [(a + b) / 2 for a, b in zip(starts, ends)]
    t0 = ends[0] if starts and starts[0] < 0.1 and ends else 0.0
    t1 = starts[-1] if starts and starts[-1] > dur - 3 and starts[-1] > t0 else dur
    weights = [max(1, len(l)) for l in lines]
    total = sum(weights)
    bounds, acc = [t0], 0
    for wgt in weights[:-1]:
        acc += wgt
        guess = t0 + (t1 - t0) * acc / total
        near = min(gaps, key=lambda g: abs(g - guess)) if gaps else guess
        b = near if abs(near - guess) < 1.5 and near > bounds[-1] + 0.4 else guess
        bounds.append(b)
    bounds.append(t1)
    out = [{"start": round(bounds[i], 2), "end": round(bounds[i + 1], 2), "text": l} for i, l in enumerate(lines)]
    with open("timing.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(f"voiceover {dur:.1f}s, {len(gaps)} pauses found, {len(lines)} lines -> timing.json")
    for o in out:
        print(f"{o['start']:7.2f} - {o['end']:7.2f}  {o['text'][:70]}")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    align(sys.argv[1], sys.argv[2])
