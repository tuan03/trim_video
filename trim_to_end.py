#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
trim_to_end.py  —  Lõi xử lý cắt đuôi video Veo3 theo ảnh end.

Veo3 (video ghép start/end image) thường bị "trôi" ở vài giây cuối: khung hình
cuối không khớp ảnh end truyền vào. Module này:

  1. Đọc kích thước + fps thật của video.
  2. Resize (co) ảnh end về đúng WxH của video.
  3. Trích các frame trong N giây cuối, duyệt NGƯỢC từ cuối về đầu.
  4. So sánh mỗi frame với ảnh end bằng SSIM + MSE (kết hợp, chuẩn hoá).
  5. Tìm frame khác biệt ÍT NHẤT -> cắt bỏ tất cả frame SAU nó.
  6. Re-encode chính xác ra video mới + xuất ảnh frame cuối.

Dùng như CLI:
    python trim_to_end.py VIDEO END_IMAGE [--seconds N] [--metric M] ...

Hoặc import:
    from trim_to_end import run_trim, probe
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction

import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity as ssim

# Ẩn cửa sổ console khi ffmpeg/ffprobe chạy trên Windows (dùng cho GUI)
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _app_dir():
    """Thư mục chứa file .exe (khi đã đóng gói) hoặc file script."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _ff(name):
    """Tìm ffmpeg/ffprobe: ưu tiên bản đặt cạnh exe/script, rồi tới PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    local = os.path.join(_app_dir(), exe)
    return local if os.path.isfile(local) else name


FFMPEG = _ff("ffmpeg")
FFPROBE = _ff("ffprobe")


def run(cmd):
    """Chạy lệnh, trả về (returncode, stdout, stderr)."""
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True,
            creationflags=_CREATE_NO_WINDOW,
        )
    except FileNotFoundError:
        return 127, "", (f"Không tìm thấy '{cmd[0]}'. Hãy cài ffmpeg (thêm vào "
                         f"PATH) hoặc đặt ffmpeg.exe & ffprobe.exe cạnh file này.")
    return p.returncode, p.stdout, p.stderr


def probe(video):
    """Lấy (width, height, fps, duration, nb_frames) của video."""
    cmd = [
        FFPROBE, "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,nb_frames",
        "-show_entries", "format=duration",
        "-of", "json", video,
    ]
    rc, out, err = run(cmd)
    if rc != 0:
        raise RuntimeError(f"ffprobe lỗi: {err.strip()}")
    data = json.loads(out)
    st = data["streams"][0]
    fmt = data.get("format", {})
    width = int(st["width"])
    height = int(st["height"])
    fps = float(Fraction(st["r_frame_rate"]))
    duration = float(fmt.get("duration", 0) or 0)
    nb_frames = st.get("nb_frames")
    nb_frames = int(nb_frames) if nb_frames not in (None, "N/A") else None
    if nb_frames is None and duration and fps:
        nb_frames = int(round(duration * fps))
    return width, height, fps, duration, nb_frames


def _extract_tail_frames(video, start_frame, tmpdir):
    """Trích các frame có global index >= start_frame ra PNG.
    Trả về list (global_index, path) theo thứ tự tăng dần."""
    pattern = os.path.join(tmpdir, "f_%06d.png")
    cmd = [
        FFMPEG, "-v", "error", "-y",
        "-i", video,
        "-vf", f"select='gte(n\\,{start_frame})'",
        "-vsync", "0",
        pattern,
    ]
    rc, out, err = run(cmd)
    if rc != 0:
        raise RuntimeError(f"ffmpeg trích frame lỗi: {err.strip()}")
    files = sorted(f for f in os.listdir(tmpdir)
                   if f.startswith("f_") and f.endswith(".png"))
    return [(start_frame + i, os.path.join(tmpdir, name))
            for i, name in enumerate(files)]


def _extract_head_frames(video, count, tmpdir):
    """Trích các frame đầu (global index < count) ra PNG.
    Trả về list (global_index, path) theo thứ tự tăng dần."""
    pattern = os.path.join(tmpdir, "f_%06d.png")
    cmd = [
        FFMPEG, "-v", "error", "-y",
        "-i", video,
        "-vf", f"select='lt(n\\,{count})'",
        "-vsync", "0",
        pattern,
    ]
    rc, out, err = run(cmd)
    if rc != 0:
        raise RuntimeError(f"ffmpeg trích frame lỗi: {err.strip()}")
    files = sorted(f for f in os.listdir(tmpdir)
                   if f.startswith("f_") and f.endswith(".png"))
    return [(i, os.path.join(tmpdir, name)) for i, name in enumerate(files)]


def extract_last_frame(video, out_png=None):
    """Xuất frame CUỐI của video ra PNG. Trả về đường dẫn file."""
    if out_png is None:
        fd, out_png = tempfile.mkstemp(prefix="lastframe_", suffix=".png")
        os.close(fd)
    _, _, _, _, nb = probe(video)
    last = max(0, (nb or 1) - 1)
    try:
        export_frame(video, last, out_png)
        if os.path.isfile(out_png) and os.path.getsize(out_png) > 0:
            return out_png
    except RuntimeError:
        pass
    # Dự phòng: nb_frames sai -> lấy frame cuối bằng seek gần cuối
    cmd = [FFMPEG, "-v", "error", "-y", "-sseof", "-1", "-i", video,
           "-update", "1", "-frames:v", "1", out_png]
    rc, o, e = run(cmd)
    if rc != 0:
        raise RuntimeError(f"ffmpeg lấy frame cuối lỗi: {e.strip()}")
    return out_png


def _load_gray(path, size):
    """Đọc ảnh -> grayscale float32 [0,1], resize về size=(W,H)."""
    img = Image.open(path).convert("L")
    if img.size != size:
        img = img.resize(size, Image.LANCZOS)
    return np.asarray(img, dtype=np.float32) / 255.0


def find_best_cut(video, end_image, seconds=3.0, metric="combined"):
    """Tìm frame khớp ảnh end nhất trong N giây cuối.
    Trả về dict thông tin điểm cắt (không xuất file)."""
    width, height, fps, duration, nb_frames = probe(video)
    size = (width, height)

    tail_frames = max(1, int(round(seconds * fps)))
    start_frame = max(0, (nb_frames or 0) - tail_frames)

    end_gray = _load_gray(end_image, size)

    tmpdir = tempfile.mkdtemp(prefix="trim_end_")
    try:
        frames = _extract_tail_frames(video, start_frame, tmpdir)
        if not frames:
            raise RuntimeError("Không trích được frame nào.")

        idxs, ssims, mses = [], [], []
        for gidx, path in frames:
            g = _load_gray(path, size)
            idxs.append(gidx)
            ssims.append(ssim(end_gray, g, data_range=1.0))
            mses.append(float(np.mean((end_gray - g) ** 2)))

        idxs = np.array(idxs)
        ssims = np.array(ssims)
        mses = np.array(mses)

        def norm(a):
            lo, hi = a.min(), a.max()
            return np.zeros_like(a) if hi - lo < 1e-12 else (a - lo) / (hi - lo)

        if metric == "ssim":
            score = ssims
        elif metric == "mse":
            score = -mses
        else:  # combined
            score = norm(ssims) + (1.0 - norm(mses))

        # Hoà nhau -> ưu tiên frame gần cuối (cắt ít đi)
        best_pos = int(np.lexsort((idxs, score))[-1])
        best_gidx = int(idxs[best_pos])
        cut_frames = best_gidx + 1                 # giữ frame 0..best (inclusive)
        best_time = cut_frames / fps               # cắt tới hết frame này

        return {
            "width": width, "height": height, "fps": fps,
            "duration": duration, "nb_frames": nb_frames,
            "best_frame": best_gidx,
            "best_time": best_time,
            "cut_frames": cut_frames,
            "dropped": (nb_frames or cut_frames) - cut_frames,
            "best_ssim": float(ssims[best_pos]),
            "best_mse": float(mses[best_pos]),
            "table": list(zip(idxs.tolist(), ssims.tolist(), mses.tolist())),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def export_trim(video, best_time, out_video, crf=18):
    """Re-encode video từ đầu tới best_time ra out_video (ghi đè)."""
    base = [FFMPEG, "-v", "error", "-y", "-i", video,
            "-t", f"{best_time:.6f}",
            "-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p"]
    rc, o, e = run(base + ["-c:a", "aac", "-b:a", "192k", out_video])
    if rc != 0:  # video không có audio -> thử lại bỏ audio
        rc2, o2, e2 = run(base + ["-an", out_video])
        if rc2 != 0:
            raise RuntimeError(f"ffmpeg xuất video lỗi: {e.strip()} | {e2.strip()}")


def export_frame(video, frame_index, out_image):
    """Xuất đúng 1 frame (theo global index) ra ảnh (ghi đè)."""
    cmd = [FFMPEG, "-v", "error", "-y", "-i", video,
           "-vf", f"select='eq(n\\,{frame_index})'",
           "-vframes", "1", out_image]
    rc, o, e = run(cmd)
    if rc != 0:
        raise RuntimeError(f"ffmpeg xuất frame lỗi: {e.strip()}")


def export_from(video, start_time, out_video, crf=18):
    """Re-encode video từ start_time tới hết ra out_video (ghi đè, cắt đầu)."""
    base = [FFMPEG, "-v", "error", "-y", "-i", video,
            "-ss", f"{start_time:.6f}",
            "-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p"]
    rc, o, e = run(base + ["-c:a", "aac", "-b:a", "192k", out_video])
    if rc != 0:  # video không có audio -> thử lại bỏ audio
        rc2, o2, e2 = run(base + ["-an", out_video])
        if rc2 != 0:
            raise RuntimeError(f"ffmpeg xuất video lỗi: {e.strip()} | {e2.strip()}")


def find_head_cut(video, ref_image, seconds=3.0, metric="combined", tol=0.15):
    """Quét N giây ĐẦU của video, tìm frame XA NHẤT (muộn nhất) vẫn còn khớp
    ref_image trong ngưỡng tol -> đó là điểm cắt bỏ phần đầu.

    Ý tưởng: video (sinh từ ref_image làm start) lúc đầu giống ref nhất rồi
    trôi dần. Ta giữ đi tới khi độ giống tụt quá tol so với đỉnh, rồi cắt.
    tol càng lớn -> chấp nhận trôi nhiều hơn -> cắt bỏ phần đầu nhiều hơn."""
    width, height, fps, duration, nb_frames = probe(video)
    size = (width, height)

    count = max(1, int(round(seconds * fps)))
    if nb_frames:
        count = min(count, nb_frames)

    ref_gray = _load_gray(ref_image, size)

    tmpdir = tempfile.mkdtemp(prefix="head_cut_")
    try:
        frames = _extract_head_frames(video, count, tmpdir)
        if not frames:
            raise RuntimeError("Không trích được frame đầu nào.")

        idxs, ssims, mses = [], [], []
        for gidx, path in frames:
            g = _load_gray(path, size)
            idxs.append(gidx)
            ssims.append(ssim(ref_gray, g, data_range=1.0))
            mses.append(float(np.mean((ref_gray - g) ** 2)))

        idxs = np.array(idxs)
        ssims = np.array(ssims)
        mses = np.array(mses)

        def norm(a):
            lo, hi = a.min(), a.max()
            return np.zeros_like(a) if hi - lo < 1e-12 else (a - lo) / (hi - lo)

        if metric == "ssim":
            score = ssims
        elif metric == "mse":
            score = -mses
        else:  # combined: cao = giống ref nhất
            score = norm(ssims) + (1.0 - norm(mses))

        best = float(score.max())
        worst = float(score.min())
        thr = best - tol * (best - worst)
        # frame xa nhất (index lớn nhất) mà vẫn >= ngưỡng
        keep_mask = score >= thr
        match_gidx = int(idxs[keep_mask].max())
        best_pos = int(np.where(idxs == match_gidx)[0][0])

        # Bỏ [0 .. match] -> giữ từ frame match+1 (tránh lặp frame ~ ref)
        start_frame = match_gidx + 1
        start_time = start_frame / fps

        return {
            "width": width, "height": height, "fps": fps,
            "duration": duration, "nb_frames": nb_frames,
            "match_frame": match_gidx,
            "start_frame": start_frame,
            "start_time": start_time,
            "dropped_head": start_frame,
            "kept_frames": (nb_frames or start_frame) - start_frame,
            "match_ssim": float(ssims[best_pos]),
            "match_mse": float(mses[best_pos]),
            "table": list(zip(idxs.tolist(), ssims.tolist(), mses.tolist())),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def run_head_trim(video, ref_image, seconds=3.0, metric="combined", tol=0.15,
                  crf=18, out_video=None, progress=None):
    """Cắt bỏ phần ĐẦU video cho tới frame khớp ref_image cuối cùng.

    ref_image: ảnh mốc (frame cuối video trước, hoặc 1 ảnh do người dùng thả).
    out_video: mặc định {tên video}_trim.mp4 trong cùng thư mục (ghi đè).
    Trả về dict kết quả (thêm khoá out_video)."""
    def say(msg):
        if progress:
            progress(msg)

    stem = os.path.splitext(video)[0]
    if out_video is None:
        out_video = stem + "_trim.mp4"

    say("Đang phân tích phần đầu video…")
    info = find_head_cut(video, ref_image, seconds=seconds, metric=metric, tol=tol)

    say(f"Cắt đầu tới frame {info['match_frame']} "
        f"(bỏ {info['dropped_head']} frame đầu). Đang xuất video…")
    export_from(video, info["start_time"], out_video, crf=crf)

    info["out_video"] = out_video
    say("Xong.")
    return info


def run_trim(video, end_image, seconds=3.0, metric="combined", crf=18,
             out_video=None, out_frame=None, progress=None):
    """Toàn bộ quy trình: tìm điểm cắt -> xuất video trim + ảnh frame cuối.

    out_video / out_frame: nếu None sẽ tự đặt tên trong thư mục video:
        {tên}_trim.mp4  và  {tên}_last_frame.png
    progress: hàm callback(str) để báo tiến độ (tuỳ chọn).
    Trả về dict kết quả (thêm khoá out_video, out_frame)."""
    def say(msg):
        if progress:
            progress(msg)

    stem = os.path.splitext(video)[0]
    if out_video is None:
        out_video = stem + "_trim.mp4"
    if out_frame is None:
        out_frame = stem + "_last_frame.png"

    say("Đang phân tích frame cuối…")
    info = find_best_cut(video, end_image, seconds=seconds, metric=metric)

    say(f"Điểm cắt: frame {info['best_frame']} (t={info['best_time']:.3f}s). "
        f"Đang xuất video…")
    export_trim(video, info["best_time"], out_video, crf=crf)

    say("Đang xuất ảnh frame cuối…")
    export_frame(video, info["best_frame"], out_frame)

    info["out_video"] = out_video
    info["out_frame"] = out_frame
    say("Xong.")
    return info


def _main():
    ap = argparse.ArgumentParser(description="Cắt đuôi video về đúng frame khớp ảnh end.")
    ap.add_argument("video")
    ap.add_argument("end_image")
    ap.add_argument("--seconds", type=float, default=3.0)
    ap.add_argument("--metric", choices=["combined", "ssim", "mse"], default="combined")
    ap.add_argument("--out-video", default=None)
    ap.add_argument("--out-frame", default=None)
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.path.isfile(args.video):
        sys.exit(f"Không thấy video: {args.video}")
    if not os.path.isfile(args.end_image):
        sys.exit(f"Không thấy ảnh end: {args.end_image}")

    if args.dry_run:
        info = find_best_cut(args.video, args.end_image, args.seconds, args.metric)
        for gidx, s, m in info["table"]:
            mark = "  <== CHỌN" if gidx == info["best_frame"] else ""
            print(f"frame {gidx:4d} | t={gidx/info['fps']:6.3f}s | "
                  f"ssim={s:.4f} | mse={m:.5f}{mark}")
        print(f"\nCắt tới frame {info['best_frame']} (t={info['best_time']:.3f}s). "
              f"Giữ {info['cut_frames']} frame, bỏ {info['dropped']} frame cuối.")
        return

    info = run_trim(args.video, args.end_image, seconds=args.seconds,
                    metric=args.metric, crf=args.crf,
                    out_video=args.out_video, out_frame=args.out_frame,
                    progress=print)
    print(f"Video: {info['out_video']}")
    print(f"Frame: {info['out_frame']}")


if __name__ == "__main__":
    _main()
