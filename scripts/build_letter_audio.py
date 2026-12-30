#!/usr/bin/env python3
"""
Build the Letter help clips: data/audio/letters/<file>.mp3, one per Harf key.

The clips are machine speech (Microsoft Edge neural voice, via the `edge-tts`
package) and need a fluent reader's ear-check. To replace one with a human
recording, save it under the same file name and set "source": "human" on its
row in manifest.json: this script never overwrites a human clip.

    pip install edge-tts            (ffmpeg must be installed)
    python3 scripts/build_letter_audio.py            build missing clips
    python3 scripts/build_letter_audio.py --force    rebuild every machine clip
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile

LETTERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "audio", "letters")
MANIFEST = os.path.join(LETTERS_DIR, "manifest.json")
# Saudi voice: Egyptian and Levantine voices tend to say ث as s and ذ/ظ as z
VOICE = "ar-SA-HamedNeural"
RATE = "-20%"

# Weak consonants (ث ف ه) sit far below the vowel, so the trim threshold is low
# and 30 ms is kept on each side. Loudness is set by peak: the clips are too
# short for a loudness (LUFS) measurement.
TRIM = ("silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.03,areverse,"
        "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.03,areverse")


def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-y", *args], capture_output=True, text=True, check=True).stderr


def finish(raw, out, keep=None):
    """Trim, normalise to -2 dB peak, mono 24 kHz / 64 kbps. `keep`: only the first seconds."""
    shape = TRIM + (f",atrim=0:{keep},afade=t=out:st={keep - 0.05}:d=0.05" if keep else "")
    peak = float(re.search(r"max_volume: (-?[\d.]+) dB", ffmpeg("-i", raw, "-af", f"{shape},volumedetect", "-f", "null", "-")).group(1))
    ffmpeg("-i", raw, "-af", f"{shape},volume={-2 - peak}dB", "-ac", "1", "-ar", "24000", "-b:a", "64k",
           "-map_metadata", "-1", "-id3v2_version", "0", "-write_xing", "0", out)


async def build(rows):
    import edge_tts
    # Several keys share a sound (ء أ ؤ ئ): each distinct text is spoken once
    with tempfile.TemporaryDirectory() as tmp:
        spoken = lambda r: (r["say"], r.get("rate", RATE))
        raw = {s: os.path.join(tmp, f"{i}.mp3") for i, s in enumerate(dict.fromkeys(map(spoken, rows)))}
        gate = asyncio.Semaphore(6)

        async def speak(text, rate, path):
            async with gate:
                await asyncio.wait_for(edge_tts.Communicate(text, VOICE, rate=rate).save(path), 30)

        await asyncio.gather(*(speak(*s, path) for s, path in raw.items()))
        for r in rows:
            finish(raw[spoken(r)], os.path.join(LETTERS_DIR, r["file"]), r.get("keep"))


def main():
    with open(MANIFEST, encoding="utf-8") as f:
        clips = json.load(f)["clips"]
    todo = [c for c in clips if c["source"] != "human"
            and ("--force" in sys.argv or not os.path.exists(os.path.join(LETTERS_DIR, c["file"])))]
    if todo:
        asyncio.run(build(todo))
    size = sum(os.path.getsize(os.path.join(LETTERS_DIR, c["file"])) for c in clips)
    print(f"{len(todo)} clips built, {len(clips)} in total, {size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
