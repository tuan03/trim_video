#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
trim_ui.py  —  UI kéo thả cho tool cắt đuôi video Veo3.

Kéo thả VIDEO + ẢNH END vào 2 ô -> tool tự động:
  • Tìm frame khớp ảnh end nhất trong N giây cuối.
  • Cắt bỏ đoạn đuôi bị trôi, re-encode chính xác.
  • Xuất ảnh frame cuối cùng của video sau cắt.

Lưu NGAY tại thư mục của video (ghi đè nếu trùng):
  {tên video}_trim.mp4
  {tên video}_last_frame.png

Chạy:  python trim_ui.py
"""

import os
import threading
import traceback

import tkinter as tk
from tkinter import ttk, filedialog

from tkinterdnd2 import TkinterDnD, DND_FILES
from PIL import Image, ImageTk

import trim_to_end as core

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


def parse_drop(data):
    """tkinterdnd2 trả chuỗi path (có thể bọc {} nếu có dấu cách)."""
    paths, buf, in_brace = [], "", False
    for ch in data:
        if ch == "{":
            in_brace = True
        elif ch == "}":
            in_brace = False
            paths.append(buf); buf = ""
        elif ch == " " and not in_brace:
            if buf:
                paths.append(buf); buf = ""
        else:
            buf += ch
    if buf:
        paths.append(buf)
    return [p for p in paths if p]


class DropZone(ttk.Frame):
    """Ô kéo thả 1 file, kèm nút chọn file dự phòng."""

    def __init__(self, master, title, exts, on_set):
        super().__init__(master, padding=4)
        self.exts = exts
        self.on_set = on_set
        self.path = None

        self.box = tk.Label(
            self, text=title, justify="center",
            bg="#2b2b3a", fg="#c8c8d8", font=("Segoe UI", 10),
            width=34, height=5, relief="ridge", bd=2, cursor="hand2",
        )
        self.box.pack(fill="both", expand=True)
        self.box.drop_target_register(DND_FILES)
        self.box.dnd_bind("<<Drop>>", self._on_drop)
        self.box.bind("<Button-1>", lambda e: self._browse())
        self.title = title

    def _on_drop(self, event):
        paths = parse_drop(event.data)
        for p in paths:
            if p.lower().endswith(self.exts):
                self._set(p); return
        self._flash("File không hợp lệ")

    def _browse(self):
        ftypes = [("File hợp lệ", " ".join("*" + e for e in self.exts))]
        p = filedialog.askopenfilename(filetypes=ftypes)
        if p:
            self._set(p)

    def _set(self, path):
        self.path = path
        self.box.config(text="✓ " + os.path.basename(path),
                        bg="#25402b", fg="#a8e6b0")
        self.on_set()

    def _flash(self, msg):
        old = self.box.cget("text")
        self.box.config(text=msg, bg="#4a2b2b")
        self.after(1200, lambda: self.box.config(
            text=old if self.path else self.title,
            bg="#25402b" if self.path else "#2b2b3a"))


class App(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("Veo3 Trim Tool — cắt đuôi video theo ảnh end")
        self.configure(bg="#1e1e2a")
        self.resizable(False, False)

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#1e1e2a")
        style.configure("TLabel", background="#1e1e2a", foreground="#d0d0e0")
        style.configure("TButton", font=("Segoe UI", 10))

        self.busy = False

        root = ttk.Frame(self, padding=12)
        root.grid()

        # Hai ô kéo thả
        zones = ttk.Frame(root); zones.grid(row=0, column=0, columnspan=4)
        self.video_zone = DropZone(
            zones, "🎬 Kéo thả VIDEO\n(hoặc bấm để chọn)", VIDEO_EXTS, self._maybe_run)
        self.video_zone.grid(row=0, column=0, padx=6)
        self.image_zone = DropZone(
            zones, "🖼️ Kéo thả ẢNH END\n(hoặc bấm để chọn)", IMAGE_EXTS, self._maybe_run)
        self.image_zone.grid(row=0, column=1, padx=6)

        # Tuỳ chọn
        opt = ttk.Frame(root); opt.grid(row=1, column=0, columnspan=4, pady=(12, 4))
        ttk.Label(opt, text="Số giây cuối quét:").grid(row=0, column=0, padx=(0, 4))
        self.seconds = tk.DoubleVar(value=3.0)
        ttk.Spinbox(opt, from_=0.5, to=10, increment=0.5, width=5,
                    textvariable=self.seconds).grid(row=0, column=1, padx=(0, 16))
        ttk.Label(opt, text="Cách so sánh:").grid(row=0, column=2, padx=(0, 4))
        self.metric = tk.StringVar(value="combined")
        ttk.Combobox(opt, textvariable=self.metric, width=10, state="readonly",
                     values=["combined", "ssim", "mse"]).grid(row=0, column=3)

        self.auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Tự chạy khi đủ 2 file", variable=self.auto
                        ).grid(row=1, column=0, columnspan=2, pady=(8, 0), sticky="w")
        self.run_btn = ttk.Button(opt, text="▶ Cắt ngay", command=self._run)
        self.run_btn.grid(row=1, column=2, columnspan=2, pady=(8, 0))

        # Preview + trạng thái
        self.preview = tk.Label(root, bg="#1e1e2a")
        self.preview.grid(row=2, column=0, columnspan=4, pady=(10, 4))
        self.status = ttk.Label(root, text="Kéo thả video và ảnh end để bắt đầu…",
                                wraplength=460, justify="center")
        self.status.grid(row=3, column=0, columnspan=4)

    # ---- điều khiển chạy ----
    def _maybe_run(self):
        if self.auto.get():
            self._run()

    def _run(self):
        if self.busy:
            return
        v = self.video_zone.path
        i = self.image_zone.path
        if not (v and i):
            self._set_status("Cần đủ cả VIDEO và ẢNH END.")
            return
        self.busy = True
        self.run_btn.config(state="disabled")
        self.preview.config(image="", text="")
        threading.Thread(target=self._work, args=(v, i), daemon=True).start()

    def _work(self, video, image):
        try:
            info = core.run_trim(
                video, image,
                seconds=float(self.seconds.get()),
                metric=self.metric.get(),
                progress=lambda m: self.after(0, self._set_status, m),
            )
            self.after(0, self._done, info)
        except Exception as e:
            traceback.print_exc()
            self.after(0, self._error, str(e))

    def _done(self, info):
        self.busy = False
        self.run_btn.config(state="normal")
        self._show_preview(info["out_frame"])
        self._set_status(
            f"✅ Xong!  Cắt tại frame {info['best_frame']} "
            f"(t={info['best_time']:.3f}s) — bỏ {info['dropped']} frame cuối.\n"
            f"SSIM={info['best_ssim']:.3f}  MSE={info['best_mse']:.4f}\n"
            f"📹 {os.path.basename(info['out_video'])}   "
            f"🖼️ {os.path.basename(info['out_frame'])}\n"
            f"📁 {os.path.dirname(info['out_video'])}")

    def _error(self, msg):
        self.busy = False
        self.run_btn.config(state="normal")
        self._set_status("❌ Lỗi: " + msg)

    def _set_status(self, msg):
        self.status.config(text=msg)

    def _show_preview(self, path):
        try:
            img = Image.open(path)
            img.thumbnail((220, 220))
            self._tkimg = ImageTk.PhotoImage(img)
            self.preview.config(image=self._tkimg)
        except Exception:
            pass


if __name__ == "__main__":
    App().mainloop()
