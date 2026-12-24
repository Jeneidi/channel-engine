"""Timed text and two-pass audio normalization for the generated board."""
import json
import re

from .frames import ff

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,66,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,2,2,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def stamp(t):
    minutes, ticks = divmod(round(t * 100), 6000)
    return f"{minutes//60}:{minutes%60:02}:{ticks//100:02}.{ticks%100:02}"


def event(start, end, text, layer=0):
    return f"Dialogue: {layer},{stamp(start)},{stamp(end)},Caption,,0,0,0,,{text}\n"


def captions(words):
    lines = [HEADER]
    last = 0
    for start, end, text in words:
        seconds = round(end - start, 9)
        # Short cues must still be readable. Reject ASS overrides and hard breaks.
        if (not text.strip() or re.search(r"[{}\\\r\n]", text) or start < last
                or not 0 < seconds <= 1.2 or len(text.split()) / seconds > 10):
            raise ValueError("unsafe caption, overlap or pace")
        # Bottom-center above the player controls. Check actual ink after encoding.
        lines.append(event(start, end, r"{\an2\pos(540,1530)}" + text))
        last = end
    return "".join(lines)


def normalize(path):
    for gain in (20, 100):  # retry wide dynamic range before refusing the edit
        chain = f"dynaudnorm=f=200:g=15:p=0.9:m={gain},loudnorm=I=-13:LRA=9:TP=-1.5"
        log = ff("-i", path, "-af", chain + ":print_format=json", "-vn", "-f", "null", "-").stderr
        stats = json.loads(log[log.rindex(b"{"):log.rindex(b"}")+1])
        for key in ("I", "LRA", "TP", "thresh"):
            chain += f":measured_{key}={stats['input_' + key.lower()]}"
        chain += f":offset={stats['target_offset']}:linear=false"
        log = ff("-i", path, "-af", chain + ",ebur128=peak=true", "-vn", "-f", "null", "-").stderr
        if float(re.findall(rb"LRA:\s*(-?[0-9.]+) LU", log)[-1]) <= 13:
            return chain
    raise ValueError("loudness range exceeds 13 LU")


def edit(source, words):
    folder = source.parent
    (folder / "words.ass").write_text(captions(words))
    ff("-i", source.name, "-vf", "ass=words.ass", "-af", normalize(source),
       "-ar", "48000", "-c:a", "aac", "-c:v", "libx264", "-threads", "2",
       "-preset", "veryfast", "-pix_fmt", "yuv420p", "final.mp4", cwd=folder)
    return folder / "final.mp4"
