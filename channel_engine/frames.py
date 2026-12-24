"""Local media measurements. Never parse a diagnostic line as a scene cut."""
import json
import re
import subprocess
from statistics import fmean, pstdev


def ff(*args, cwd=None):
    return subprocess.run(["nice", "-n", "10", "ffmpeg", "-nostdin", "-hide_banner",
                           "-nostats", "-y", "-filter_threads", "1", *args],
                          cwd=cwd, capture_output=True, check=True, timeout=80)


def black_padding(frame):
    if len(frame) != 360 * 640:
        raise ValueError("incomplete sample")
    if max(frame[220 * 360:420 * 360]) < 40:
        return False  # a dark scene alone is not evidence of bars

    def margin(start, step):
        for height in range(220):
            i = (start + height * step) * 360
            if max(frame[i:i + 360]) > 8:
                return height
        return 220

    top, bottom = margin(0, 1), margin(639, -1)
    # Paired bars or a large asymmetric empty region.
    return (min(top, bottom) >= 32 and abs(top - bottom) <= 4
            or min(top, bottom) >= 80 and top + bottom >= 224)


def raw(path, when=0, filters="scale=360:640:flags=area,format=gray", count=1):
    return ff("-ss", str(when), "-i", path, "-vf", filters, "-an",
              "-frames:v", str(count), "-f", "rawvideo", "-").stdout


def inspect(path):
    info = json.loads(subprocess.check_output([
        "nice", "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type", "-of", "json", path], timeout=15))
    duration = float(info["format"]["duration"])
    # Round up to start at frame zero. Five half-second samples cover the opening.
    n = 64 * 114
    opening = raw(path, 0, "setpts=PTS-STARTPTS,fps=2:round=up,scale=64:114,format=gray", 5)
    motion = fmean(abs(a-b) for a, b in zip(opening, opening[n:])) / 255 if len(opening) >= 2*n else None
    pixels = raw(path, 0, "scale=64:114,format=rgb24")
    gray = [sum(pixels[i:i+3]) / 3 for i in range(0, len(pixels), 3)]
    log = ff("-i", path, "-vf", "select='gt(scene,0.30)',showinfo",
             "-an", "-f", "null", "-").stderr
    times = [float(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\s*([0-9.e+-]+)", log)]
    sound = db = None
    if any(s["codec_type"] == "audio" for s in info["streams"]):
        audio = ff("-i", path, "-vn", "-af", "silencedetect=noise=-35dB:d=0.02,"
                   "aformat=channel_layouts=mono:sample_rates=16000,volumedetect",
                   "-f", "null", "-").stderr
        start = re.search(rb"silence_start: ([0-9.]+)", audio)
        end = re.search(rb"silence_end: ([0-9.]+)", audio)
        sound = float(end[1]) if start and float(start[1]) <= .02 and end else 0.
        if sound >= duration - .001:
            sound = None
        volume = re.search(rb"mean_volume: (-?inf|[-0-9.]+) dB", audio)
        if volume:
            db = max(-120., float(volume[1]))
    return dict(seconds=duration, motion=motion, brightness=fmean(gray)/255, contrast=pstdev(gray),
                cuts_3s=sum(t < 3 for t in times), cuts_per_10s=len(times)*10/duration,
                first_sound=sound, db=db, padding=black_padding(raw(path)))
