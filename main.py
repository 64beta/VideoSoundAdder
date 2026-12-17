import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from common import DEFAULTS, OUTPUT_DIR, PROJECT_DIR, add_sound, output_path, probe

SAVE_FOLDER_FILE = PROJECT_DIR / "save_folder.txt"  # last chosen folder, empty = output/
DOWNLOADS = Path.home() / "Downloads"

FIELDS = [  # key, label, min, max, step, hint
    ("start", "Sesin başlangıcı (sn)", 0, 600, 0.1, "sesin kaçıncı saniyesinden başlasın"),
    ("speed", "Hız", 0.5, 2, 0.05, "1 = normal, 1.3 = yüzde 30 hızlı"),
    ("sound_volume", "Eklenen ses (%)", 0, 200, 5, "0 = kapalı"),
    ("video_volume", "Videonun kendi sesi (%)", 0, 200, 5, "0 = tamamen kapat"),
    ("fade_in", "Yavaş açılma (sn)", 0, 10, 0.1, "başta sesi yavaşça aç"),
    ("fade_out", "Yavaş kapanma (sn)", 0, 10, 0.1, "sonda sesi yavaşça kıs"),
]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Videoya ses ekle")
        self.resizable(False, False)
        self.videos = []
        self.sound = ""
        self.messages = queue.Queue()  # the worker thread talks to the window only through this
        self.build()
        self.read_messages()

    def build(self):
        box = ttk.Frame(self, padding=14)
        box.grid()
        wide = {"columnspan": 2, "padx": (10, 0)}

        ttk.Button(box, text="Video seç", command=self.choose_videos, width=14).grid(row=0, column=0, sticky="nw")
        self.video_list = tk.Listbox(box, width=62, height=6, exportselection=False)
        self.video_list.grid(row=0, column=1, pady=(0, 8), **wide)

        self.sound_name = tk.StringVar(value="(seçilmedi)")
        ttk.Button(box, text="Ses seç", command=self.choose_sound, width=14).grid(row=1, column=0, sticky="w")
        ttk.Label(box, textvariable=self.sound_name).grid(row=1, column=1, sticky="w", **wide)

        saved = SAVE_FOLDER_FILE.read_text(encoding="utf-8").strip() if SAVE_FOLDER_FILE.exists() else ""
        self.folder = tk.StringVar(value=saved)
        ttk.Button(box, text="Kayıt yeri", command=self.choose_folder, width=14).grid(
            row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(box, textvariable=self.folder, width=60).grid(row=2, column=1, sticky="ew", pady=(8, 0), **wide)
        ttk.Label(box, text="Boş bırakırsan projenin output klasörüne gider.", foreground="#666").grid(
            row=3, column=1, sticky="w", **wide)
        ttk.Separator(box).grid(row=4, column=0, columnspan=3, sticky="ew", pady=10)

        self.values = {}
        for row, (key, label, low, high, step, hint) in enumerate(FIELDS, 5):
            self.values[key] = tk.StringVar(value=f"{DEFAULTS[key]:g}")
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", pady=2)
            ttk.Spinbox(box, textvariable=self.values[key], from_=low, to=high, increment=step, width=8,
                        format="%.2f" if step < 1 else "%.0f").grid(row=row, column=1, sticky="w", padx=(10, 0))
            ttk.Label(box, text=hint, foreground="#666").grid(row=row, column=2, sticky="w")

        self.keep_pitch = tk.BooleanVar(value=DEFAULTS["keep_pitch"])
        ttk.Checkbutton(box, text="Hız değişince sesin tonu aynı kalsın", variable=self.keep_pitch).grid(
            row=11, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(box, text="Ses her zaman videonun uzunluğu kadar olur: uzunsa kesilir, kısaysa baştan tekrar eder.",
                  foreground="#666").grid(row=12, column=0, columnspan=3, sticky="w", pady=(6, 10))

        buttons = ttk.Frame(box)
        buttons.grid(row=13, column=0, columnspan=3, sticky="w")
        self.preview_button = ttk.Button(buttons, text="Önizle (seçili video)", command=lambda: self.start(True))
        self.save_button = ttk.Button(buttons, text="Kaydet (hepsi)", command=lambda: self.start(False))
        self.preview_button.grid(row=0, column=0)
        self.save_button.grid(row=0, column=1, padx=8)
        ttk.Button(buttons, text="Çıktı klasörünü aç", command=self.open_folder).grid(row=0, column=2)

        self.status = tk.StringVar(value="Önce videoyu ve sesi seç.")
        ttk.Label(box, textvariable=self.status).grid(row=14, column=0, columnspan=3, sticky="w", pady=(10, 0))

    def choose_videos(self):
        paths = filedialog.askopenfilenames(title="Video seç (birden fazla olur)",
                                            filetypes=[("Video", "*.mp4 *.mov *.m4v")])
        if paths:
            self.videos = list(paths)
            self.video_list.delete(0, "end")
            for p in paths:
                self.video_list.insert("end", f"{Path(p).name}   ({probe(p)[0]:.1f} sn)")
            self.video_list.selection_set(0)

    def choose_sound(self):
        path = filedialog.askopenfilename(
            title="Ses seç", filetypes=[("Ses ya da video", "*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.mp4")])
        if path:
            self.sound = path
            self.sound_name.set(f"{Path(path).name}   ({probe(path)[0]:.1f} sn)")

    def choose_folder(self):
        path = filedialog.askdirectory(title="Nereye kaydedilsin?", initialdir=self.folder.get() or DOWNLOADS)
        if path:
            self.folder.set(str(Path(path)))

    def save_folder(self):
        """The typed folder, or output/ when empty. The choice is kept for next time."""
        text = self.folder.get().strip().strip('"')
        SAVE_FOLDER_FILE.write_text(text, encoding="utf-8")
        folder = Path(text) if text else OUTPUT_DIR
        if not folder.is_absolute():
            raise RuntimeError(f"Kayıt yerini tam yaz. Örnek: {DOWNLOADS}")
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise RuntimeError(f"Kayıt yeri açılamadı: {folder}")
        return folder

    def options(self):
        try:
            opts = {k: float(v.get().replace(",", ".")) for k, v in self.values.items()}
        except ValueError:
            raise RuntimeError("Ayarlara sadece sayı yaz.")
        opts["keep_pitch"] = self.keep_pitch.get()
        return opts

    def open_folder(self):
        try:
            os.startfile(self.save_folder())
        except RuntimeError as e:
            messagebox.showwarning("Kayıt yeri", str(e))

    def start(self, preview):
        try:
            if not self.videos or not self.sound:
                raise RuntimeError("Önce videoyu ve sesi seç.")
            opts = self.options()
            folder = None if preview else self.save_folder()
        except RuntimeError as e:
            return messagebox.showwarning("Eksik", str(e))
        selected = self.videos[(self.video_list.curselection() or (0,))[0]]
        jobs = [selected] if preview else list(self.videos)
        self.set_buttons("disabled")
        threading.Thread(target=self.work, args=(jobs, self.sound, folder, opts, preview), daemon=True).start()

    def work(self, jobs, sound, folder, opts, preview):
        done, error = [], None
        try:
            for n, video in enumerate(jobs, 1):
                self.messages.put((self.status.set, f"{n}/{len(jobs)} hazırlanıyor: {Path(video).name}"))
                out = output_path(video, tempfile.mkdtemp(prefix="sound_adder_") if preview else folder)
                add_sound(video, sound, out, opts)
                done.append(out)
        except Exception as e:
            error = str(e)
        self.messages.put((self.finished, done, error, preview))

    def finished(self, done, error, preview):
        self.set_buttons("!disabled")
        if error:
            self.status.set("Hata oldu.")
            messagebox.showerror("Hata", error)
        elif preview:
            self.status.set("Önizleme açıldı. Beğenirsen Kaydet'e bas.")
            os.startfile(done[0])
        else:
            self.status.set(f"{len(done)} video kaydedildi: {done[0].parent}")
            subprocess.Popen(["explorer", "/select,", str(done[0])])

    def set_buttons(self, state):
        self.preview_button.state([state])
        self.save_button.state([state])

    def read_messages(self):
        while not self.messages.empty():
            func, *args = self.messages.get()
            func(*args)
        self.after(100, self.read_messages)


if __name__ == "__main__":
    if sys.platform == "win32":  # keeps the text sharp on high-DPI screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    App().mainloop()
