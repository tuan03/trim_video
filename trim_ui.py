#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
trim_ui.py  —  UI kéo thả cho tool cắt video Veo3.

Hai ô đều nhận VIDEO hoặc ẢNH. Chế độ tự chọn theo tổ hợp:

  Ô1 = VIDEO , Ô2 = ẢNH   -> Cắt ĐUÔI video1 cho khớp ảnh end.
                             (xuất {video1}_trim.mp4 + {video1}_last_frame.png)

  Ô1 = VIDEO , Ô2 = VIDEO -> Cắt ĐẦU video2: bỏ đoạn đầu tới frame khớp
                             frame CUỐI của video1. (xuất {video2}_trim.mp4)

  Ô1 = ẢNH   , Ô2 = VIDEO -> Cắt ĐẦU video2 khớp với ẢNH. (xuất {video2}_trim.mp4)

Lưu ngay tại thư mục của video được xử lý (ghi đè nếu trùng).

Chạy:  python trim_ui.py
"""

import os
import tempfile
import threading
import traceback

import tkinter as tk
from tkinter import ttk, filedialog

from tkinterdnd2 import TkinterDnD, DND_FILES
from PIL import Image, ImageTk

import trim_to_end as core

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
ALL_EXTS = VIDEO_EXTS + IMAGE_EXTS


def file_kind(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXTS:
        return "video"
    if ext in IMAGE_EXTS:
        return "image"
    return None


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
    """Ô kéo thả 1 file (video HOẶC ảnh), kèm nút chọn file dự phòng."""

    def __init__(self, master, title, on_set):
        super().__init__(master, padding=4)
        self.on_set = on_set
        self.path = None
        self.kind = None
        self.title = title

        self.box = tk.Label(
            self, text=title, justify="center",
            bg="#2b2b3a", fg="#c8c8d8", font=("Segoe UI", 10),
            width=34, height=5, relief="ridge", bd=2, cursor="hand2",
        )
        self.box.pack(fill="both", expand=True)
        self.box.drop_target_register(DND_FILES)
        self.box.dnd_bind("<<Drop>>", self._on_drop)
        self.box.bind("<Button-1>", lambda e: self._browse())

    def _on_drop(self, event):
        for p in parse_drop(event.data):
            if file_kind(p):
                self._set(p); return
        self._flash("File không hợp lệ")

    def _browse(self):
        ftypes = [("Video hoặc ảnh", " ".join("*" + e for e in ALL_EXTS))]
        p = filedialog.askopenfilename(filetypes=ftypes)
        if p:
            self._set(p)

    def _set(self, path):
        self.path = path
        self.kind = file_kind(path)
        icon = "🎬" if self.kind == "video" else "🖼️"
        self.box.config(text=f"✓ {icon} {os.path.basename(path)}",
                        bg="#25402b", fg="#a8e6b0")
        self.on_set()

    def _flash(self, msg):
        self.box.config(text=msg, bg="#4a2b2b")
        self.after(1200, lambda: self.box.config(
            text=("✓ " + os.path.basename(self.path)) if self.path else self.title,
            bg="#25402b" if self.path else "#2b2b3a"))


class App(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("Veo3 Trim Tool — cắt đuôi / cắt đầu video")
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
        style.configure("Hint.TLabel", foreground="#8a8aa0", font=("Segoe UI", 8))

        self.busy = False

        root = ttk.Frame(self, padding=12)
        root.grid()

        # Hai ô kéo thả
        zones = ttk.Frame(root); zones.grid(row=0, column=0, columnspan=4)
        self.zone1 = DropZone(zones, "Ô 1\n🎬 Video  hoặc  🖼️ Ảnh", self._maybe_run)
        self.zone1.grid(row=0, column=0, padx=6)
        self.zone2 = DropZone(zones, "Ô 2\n🖼️ Ảnh  hoặc  🎬 Video", self._maybe_run)
        self.zone2.grid(row=0, column=1, padx=6)

        # Chú thích chế độ
        legend = ("Video + Ảnh → cắt ĐUÔI video cho khớp ảnh end\n"
                  "Video + Video → cắt ĐẦU video2 khớp frame cuối video1\n"
                  "Ảnh + Video → cắt ĐẦU video2 khớp ảnh")
        ttk.Label(root, text=legend, style="Hint.TLabel", justify="center"
                  ).grid(row=1, column=0, columnspan=4, pady=(6, 2))

        # Tuỳ chọn
        opt = ttk.Frame(root); opt.grid(row=2, column=0, columnspan=4, pady=(8, 4))
        ttk.Label(opt, text="Giây quét:").grid(row=0, column=0, padx=(0, 4))
        self.seconds = tk.DoubleVar(value=3.0)
        ttk.Spinbox(opt, from_=0.5, to=10, increment=0.5, width=5,
                    textvariable=self.seconds).grid(row=0, column=1, padx=(0, 12))
        ttk.Label(opt, text="So sánh:").grid(row=0, column=2, padx=(0, 4))
        self.metric = tk.StringVar(value="combined")
        ttk.Combobox(opt, textvariable=self.metric, width=9, state="readonly",
                     values=["combined", "ssim", "mse"]).grid(row=0, column=3, padx=(0, 12))
        ttk.Label(opt, text="Ngưỡng cắt đầu:").grid(row=0, column=4, padx=(0, 4))
        self.tol = tk.DoubleVar(value=0.15)
        ttk.Spinbox(opt, from_=0.0, to=0.6, increment=0.05, width=5,
                    textvariable=self.tol).grid(row=0, column=5)

        self.auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Tự chạy khi đủ 2 file", variable=self.auto
                        ).grid(row=1, column=0, columnspan=3, pady=(8, 0), sticky="w")
        self.run_btn = ttk.Button(opt, text="▶ Xử lý", command=self._run)
        self.run_btn.grid(row=1, column=3, columnspan=3, pady=(8, 0))

        # Preview + trạng thái
        self.preview = tk.Label(root, bg="#1e1e2a")
        self.preview.grid(row=3, column=0, columnspan=4, pady=(10, 4))
        self.status = ttk.Label(root, text="Kéo thả 2 file vào để bắt đầu…",
                                wraplength=480, justify="center")
        self.status.grid(row=4, column=0, columnspan=4)

    # ---- điều khiển chạy ----
    def _maybe_run(self):
        if self.auto.get():
            self._run()

    def _resolve_mode(self):
        """Trả về (mode, kwargs) hoặc (None, thông_báo_lỗi)."""
        p1, k1 = self.zone1.path, self.zone1.kind
        p2, k2 = self.zone2.path, self.zone2.kind
        if not (p1 and p2):
            return None, "Cần đủ cả 2 ô."
        if k1 == "video" and k2 == "image":
            return "tail", {"video": p1, "end_image": p2}
        if k1 == "video" and k2 == "video":
            return "head", {"video": p2, "ref_source": p1, "ref_is_video": True}
        if k1 == "image" and k2 == "video":
            return "head", {"video": p2, "ref_source": p1, "ref_is_video": False}
        return None, ("Tổ hợp không hợp lệ. Dùng: Video+Ảnh, Video+Video, "
                      "hoặc Ảnh+Video.")

    def _run(self):
        if self.busy:
            return
        mode, arg = self._resolve_mode()
        if mode is None:
            self._set_status(arg)
            return
        self.busy = True
        self.run_btn.config(state="disabled")
        self.preview.config(image="", text="")
        threading.Thread(target=self._work, args=(mode, arg), daemon=True).start()

    def _work(self, mode, arg):
        tmp_ref = None
        try:
            prog = lambda m: self.after(0, self._set_status, m)
            if mode == "tail":
                info = core.run_trim(
                    arg["video"], arg["end_image"],
                    seconds=float(self.seconds.get()),
                    metric=self.metric.get(), progress=prog)
                info["_mode"] = "tail"
            else:  # head
                if arg["ref_is_video"]:
                    prog("Đang lấy frame cuối của video 1…")
                    tmp_ref = core.extract_last_frame(arg["ref_source"])
                    ref = tmp_ref
                else:
                    ref = arg["ref_source"]
                info = core.run_head_trim(
                    arg["video"], ref,
                    seconds=float(self.seconds.get()),
                    metric=self.metric.get(),
                    tol=float(self.tol.get()), progress=prog)
                info["_mode"] = "head"
            self.after(0, self._done, info)
        except Exception as e:
            traceback.print_exc()
            self.after(0, self._error, str(e))
        finally:
            if tmp_ref and os.path.isfile(tmp_ref):
                try:
                    os.remove(tmp_ref)
                except OSError:
                    pass

    def _done(self, info):
        self.busy = False
        self.run_btn.config(state="normal")
        folder = os.path.dirname(info["out_video"])
        if info["_mode"] == "tail":
            self._show_preview(info["out_frame"])
            self._set_status(
                f"✅ Cắt ĐUÔI — tại frame {info['best_frame']} "
                f"(t={info['best_time']:.3f}s), bỏ {info['dropped']} frame cuối.\n"
                f"SSIM={info['best_ssim']:.3f}  MSE={info['best_mse']:.4f}\n"
                f"📹 {os.path.basename(info['out_video'])}   "
                f"🖼️ {os.path.basename(info['out_frame'])}\n📁 {folder}")
        else:
            # Preview frame đầu tiên còn giữ lại của video sau cắt
            self._preview_first_frame(info["out_video"])
            self._set_status(
                f"✅ Cắt ĐẦU — tới frame {info['match_frame']} "
                f"(bỏ {info['dropped_head']} frame đầu, giữ {info['kept_frames']} frame).\n"
                f"Khớp mốc: SSIM={info['match_ssim']:.3f}  MSE={info['match_mse']:.4f}\n"
                f"📹 {os.path.basename(info['out_video'])}\n📁 {folder}")

    def _error(self, msg):
        self.busy = False
        self.run_btn.config(state="normal")
        self._set_status("❌ Lỗi: " + msg)

    def _set_status(self, msg):
        self.status.config(text=msg)

    def _preview_first_frame(self, video):
        try:
            fd, tmp = tempfile.mkstemp(suffix=".png"); os.close(fd)
            core.export_frame(video, 0, tmp)
            self._show_preview(tmp)
            os.remove(tmp)
        except Exception:
            pass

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
