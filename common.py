import json
import os
import shutil
import subprocess
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_DIR / "output"
SAMPLE_RATE = 48000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DEFAULTS = {
    "start": 0.0,         # second of the sound to start from
    "speed": 1.0,         # 1.3 = 30% faster
    "keep_pitch": False,  # True: speed changes, pitch stays
    "sound_volume": 35,   # added sound, %
    "video_volume": 100,  # video's own sound, %
    "fade_in": 0.0,
    "fade_out": 0.8,
}


def find_tool(name):
    local = PROJECT_DIR / "ffmpeg" / (f"{name}.exe" if os.name == "nt" else name)
    tool = str(local) if local.exists() else shutil.which(name)
    if not tool:
        raise RuntimeError(f"{name} bulunamadı. ffmpeg klasörüne koy (README.md).")
    return tool


def run(command):
    r = subprocess.run(command, capture_output=True, creationflags=NO_WINDOW)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[-600:] or "ffmpeg hatası")
    return r.stdout


def probe(path):
    """Returns (duration, has_audio). For videos the duration is the video stream's."""
    data = json.loads(run([find_tool("ffprobe"), "-v", "error", "-of", "json", "-show_entries",
                           "format=duration:stream=codec_type,duration", str(path)]))
    duration = float(data["format"]["duration"])
    for s in data["streams"]:
        if s["codec_type"] == "video" and "duration" in s:
            duration = float(s["duration"])
    return duration, any(s["codec_type"] == "audio" for s in data["streams"])


def output_path(video, folder=None):
    """<video>-muzikli.mp4 in the given folder (default: output/). Never overwrites."""
    folder = Path(folder) if folder else OUTPUT_DIR
    folder.mkdir(parents=True, exist_ok=True)
    stem = Path(video).stem
    path, n = folder / f"{stem}-muzikli.mp4", 2
    while path.exists():
        path, n = folder / f"{stem}-muzikli-{n}.mp4", n + 1
    return path


def add_sound(video, sound, output, opts):
    """Adds the sound to the video. It is cut or looped to match the video's length.
    The picture is copied as is, so there is no quality loss."""
    length, video_has_audio = probe(video)
    sound_length, has_audio = probe(sound)
    if not has_audio:
        raise RuntimeError("Seçilen ses dosyasında ses yok.")
    if not 0.5 <= opts["speed"] <= 2:
        raise RuntimeError("Hız 0.5 ile 2 arasında olmalı.")
    if not 0 <= opts["start"] < sound_length - 0.2:
        raise RuntimeError(f"Başlangıç 0 ile {sound_length:.1f} sn arasında olmalı.")

    if opts["keep_pitch"]:
        speed = f"atempo={opts['speed']}"
    else:
        speed = f"asetrate={round(SAMPLE_RATE * opts['speed'])},aresample={SAMPLE_RATE}"
    chain = [f"aresample={SAMPLE_RATE}", "aformat=channel_layouts=stereo",
             f"atrim=start={opts['start']}", "asetpts=PTS-STARTPTS", speed]
    remaining = (sound_length - opts["start"]) / opts["speed"]
    if remaining < length:
        chain.append(f"aloop=loop=-1:size={int(remaining * SAMPLE_RATE)}")
    chain += [f"atrim=0:{length}", "asetpts=PTS-STARTPTS", f"volume={opts['sound_volume'] / 100}"]
    fade_in, fade_out = min(opts["fade_in"], length / 2), min(opts["fade_out"], length / 2)
    if fade_in > 0:
        chain.append(f"afade=t=in:st=0:d={fade_in}")
    if fade_out > 0:
        chain.append(f"afade=t=out:st={length - fade_out}:d={fade_out}")

    graph = f"[1:a]{','.join(chain)}[m]"
    if video_has_audio and opts["video_volume"] > 0:
        graph += (f";[0:a]aresample={SAMPLE_RATE},aformat=channel_layouts=stereo,"
                  f"volume={opts['video_volume'] / 100},apad,atrim=0:{length}[v];"
                  f"[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=0[out]")
    else:
        graph += ";[m]alimiter=limit=0.95:level=0[out]"

    run([find_tool("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-i", str(sound),
         "-filter_complex", graph, "-map", "0:v:0", "-map", "[out]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-t", str(length), "-movflags", "+faststart", str(output)])
