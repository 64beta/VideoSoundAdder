# Video Sound Adder

A simple Python tool built on **FFmpeg** for adding a sound or music to videos:

- One sound to many videos at once
- The sound always matches the video's length: cut if longer, looped if shorter
- Start second, speed (with or without pitch change), volumes, fade in / fade out
- Preview before saving
- The picture is copied as is, no quality loss

The original videos are never changed and existing files are never overwritten.

---

## Installation

No Python packages are needed (Tkinter comes with Python).

### FFmpeg

Put `ffmpeg.exe` and `ffprobe.exe` into the `ffmpeg/` folder (or have them on your PATH).

---

## Usage

```bash
python main.py
```

Or double-click `run.bat`.

1. **Video seç** - choose one or more videos
2. **Ses seç** - choose the sound (mp3, wav, m4a, aac, ogg, flac or a video)
3. **Kayıt yeri** - where to save (empty = `output/`), remembered for next time
4. Set the options, **Önizle** to listen, **Kaydet** to save all

| File | What it does |
|---|---|
| `main.py` | The window |
| `common.py` | FFmpeg work: `add_sound()`, `probe()`, `output_path()` |

---

## Output

```
output/
   <video>-muzikli.mp4
   <video>-muzikli-2.mp4   (if the name is taken)
```

---

## Tips

- Use music you have the rights to, especially in ads and product videos.
