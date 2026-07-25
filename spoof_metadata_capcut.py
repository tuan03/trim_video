# -*- coding: utf-8 -*-
"""
spoof_metadata_capcut.py
------------------------
Công cụ test độ bền (robustness) của trình phát hiện video AI.

Mục đích: lấy một video AI (ví dụ Veo của Google có C2PA + SynthID) và tạo ra
một bản sao mà phần *metadata / provenance* trông như được xuất từ CapCut,
để kiểm tra xem trình phát hiện có phụ thuộc vào metadata hay không.

Tool này CHỈ thao tác metadata / container. Nó KHÔNG đụng tới pixel:
video & audio được copy bit-exact (-c copy), nên SynthID (watermark trong
pixel) vẫn còn nguyên vẹn — đúng như yêu cầu "ràng buộc cuối cùng nằm ở SynthID".

Những gì tool làm:
  1. Remux bằng ffmpeg với -c copy  -> tự động loại bỏ top-level C2PA uuid box
     (box d8fec3d6-1b0e-483c-9297-5828877ec481) vì ffmpeg không mang theo các
     box lạ ở cấp file khi remux.
  2. -map_metadata -1 -> xóa sạch mọi metadata cũ (kể cả encoder=Google).
  3. Ghi đè bằng fingerprint kiểu CapCut (encoder Lavf, handler names, global tags).
  4. Byte-patch box ftyp -> major_brand = mp42 cho khớp CapCut.
  5. Kiểm chứng lại: xác nhận uuid/C2PA box đã biến mất và encoder=Google đã sạch.

Cách dùng:
    python spoof_metadata_capcut.py                 # scene1.mp4 -> final.mp4
    python spoof_metadata_capcut.py in.mp4 out.mp4
    python spoof_metadata_capcut.py in.mp4 out.mp4 --creation "2026-07-20T10:30:00Z"
"""

import argparse
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FFMPEG = os.path.join(HERE, "ffmpeg.exe")
FFPROBE = os.path.join(HERE, "ffprobe.exe")

# UUID của C2PA manifest store trong ISOBMFF (dùng để nhận diện/kiểm chứng)
C2PA_UUID = bytes.fromhex("d8fec3d61b0e483c92975828877ec481")

# ---------------------------------------------------------------------------
# Fingerprint kiểu CapCut.
#
# GHI CHÚ QUAN TRỌNG: để "hoàn hảo" nhất, nên mở một video CapCut THẬT mà bạn
# tự xuất, chạy `ffprobe -show_format -show_streams` trên nó, rồi copy nguyên
# các giá trị vào đây. Bên dưới là bộ giá trị mặc định giống CapCut desktop
# (CapCut mux bằng FFmpeg nội bộ nên encoder hiện là "Lavf...").
# ---------------------------------------------------------------------------
CAPCUT = {
    # ftyp: CapCut thường dùng major_brand = mp42
    "major_brand": b"mp42",
    "minor_version": 0,
    "compatible_brands": b"isommp42",   # sẽ được đệm/cắt cho vừa độ dài ftyp gốc

    # Global container tags
    "encoder": "Lavf60.16.100",         # CapCut desktop mux bằng libavformat
    "handler_video": "VideoHandle",
    "handler_audio": "SoundHandle",

    # Các tag phụ (có thể để trống nếu muốn tối giản). Nếu bạn muốn giống hệt
    # một máy CapCut cụ thể, hãy thay bằng giá trị từ file CapCut thật của bạn.
    "extra_global": {
        # "com.android.version": "13",
        # "comment": "",
    },
}


def run(cmd):
    """Chạy 1 lệnh, trả (returncode, stdout+stderr)."""
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def strip_and_tag(src, dst, creation_time=None):
    """Bước 1-3: remux copy + xóa metadata cũ + ghi fingerprint CapCut."""
    cmd = [
        FFMPEG, "-y",
        "-i", src,
        "-map", "0",             # giữ mọi stream (video + audio)
        "-map_metadata", "-1",   # xóa sạch metadata cũ (bao gồm encoder=Google, C2PA refs)
        "-map_chapters", "-1",   # bỏ chapters nếu có
        "-c", "copy",            # KHÔNG re-encode -> pixel bit-exact -> SynthID còn nguyên
        # (Không dùng +bitexact: để libavformat ghi encoder=Lavf... đúng như
        #  CapCut desktop; đồng thời ta override tường minh bằng -metadata encoder)
        # Ghi fingerprint kiểu CapCut
        "-metadata", "encoder=" + CAPCUT["encoder"],
        "-metadata:s:v:0", "handler_name=" + CAPCUT["handler_video"],
        "-metadata:s:a:0", "handler_name=" + CAPCUT["handler_audio"],
        "-metadata:s:v:0", "vendor_id=[0][0][0][0]",
        "-metadata:s:a:0", "vendor_id=[0][0][0][0]",
    ]

    if creation_time:
        cmd += [
            "-metadata", "creation_time=" + creation_time,
            "-metadata:s:v:0", "creation_time=" + creation_time,
            "-metadata:s:a:0", "creation_time=" + creation_time,
        ]

    for k, v in CAPCUT["extra_global"].items():
        cmd += ["-metadata", "{}={}".format(k, v)]

    cmd += ["-movflags", "+faststart", dst]

    rc, out = run(cmd)
    if rc != 0:
        print(out)
        raise SystemExit("ffmpeg remux thất bại (mã {}).".format(rc))


def patch_ftyp(path):
    """Bước 4: byte-patch box ftyp -> major_brand/minor/compatible kiểu CapCut.

    Chỉ patch tại chỗ nếu độ dài không đổi (an toàn với các offset trong moov).
    """
    with open(path, "rb") as f:
        data = bytearray(f.read())

    if len(data) < 16 or data[4:8] != b"ftyp":
        print("  [!] Không thấy box ftyp ở đầu file, bỏ qua patch ftyp.")
        return
    size = struct.unpack(">I", data[0:4])[0]
    if size < 16 or size > len(data):
        print("  [!] Kích thước ftyp bất thường, bỏ qua patch ftyp.")
        return

    body_len = size - 8                      # major(4)+minor(4)+compatible(...)
    compat_len = body_len - 8                # số byte dành cho compatible_brands
    # Dựng compatible_brands cho vừa đúng compat_len (đệm 'mp41'/'avc1', cắt nếu dư)
    filler = b"mp41avc1isom"
    compat = CAPCUT["compatible_brands"]
    while len(compat) < compat_len:
        compat += filler
    compat = compat[:compat_len]

    new_body = CAPCUT["major_brand"] + struct.pack(">I", CAPCUT["minor_version"]) + compat
    assert len(new_body) == body_len, (len(new_body), body_len)

    data[8:8 + body_len] = new_body
    with open(path, "wb") as f:
        f.write(data)


def scan_top_boxes(path):
    """Trả về danh sách (type, size) các box cấp cao nhất + có C2PA hay không."""
    boxes = []
    has_c2pa = False
    with open(path, "rb") as f:
        data = f.read()
    i, n = 0, len(data)
    while i + 8 <= n:
        size = struct.unpack(">I", data[i:i + 4])[0]
        typ = data[i + 4:i + 8]
        hdr = 8
        if size == 1:
            size = struct.unpack(">Q", data[i + 8:i + 16])[0]
            hdr = 16
        elif size == 0:
            size = n - i
        boxes.append((typ.decode("latin1", "replace"), size))
        if typ == b"uuid" and data[i + 8:i + 24] == C2PA_UUID:
            has_c2pa = True
        if size < 8:
            break
        i += size
    return boxes, has_c2pa


def verify(path):
    """Bước 5: kiểm chứng kết quả."""
    print("\n=== KIỂM CHỨNG '{}' ===".format(os.path.basename(path)))

    boxes, has_c2pa = scan_top_boxes(path)
    print("Top-level boxes:", ", ".join("{}({}B)".format(t, s) for t, s in boxes))
    print("  C2PA uuid box :", "VẪN CÒN  <-- CẢNH BÁO" if has_c2pa else "ĐÃ BỊ LOẠI BỎ  OK")

    rc, out = run([FFPROBE, "-v", "quiet", "-show_entries",
                   "format_tags:stream_tags", "-of", "default=noprint_wrappers=0", path])
    print(out.strip())

    low = out.lower()
    print("  encoder=Google:", "VẪN CÒN  <-- CẢNH BÁO" if "google" in low else "ĐÃ SẠCH  OK")
    print("  Có 'capcut/lavf':", "CÓ  OK" if ("lavf" in low or "capcut" in low) else "KHÔNG")


def main():
    ap = argparse.ArgumentParser(description="Loại bỏ C2PA + đổi metadata thành nguồn CapCut.")
    ap.add_argument("src", nargs="?", default="scene1.mp4", help="file nguồn (mặc định scene1.mp4)")
    ap.add_argument("dst", nargs="?", default="final.mp4", help="file xuất (mặc định final.mp4)")
    ap.add_argument("--creation", default=None,
                    help="creation_time giả, ví dụ 2026-07-20T10:30:00Z")
    args = ap.parse_args()

    src = args.src if os.path.isabs(args.src) else os.path.join(HERE, args.src)
    dst = args.dst if os.path.isabs(args.dst) else os.path.join(HERE, args.dst)

    if not os.path.exists(FFMPEG) or not os.path.exists(FFPROBE):
        raise SystemExit("Không tìm thấy ffmpeg.exe/ffprobe.exe cạnh script.")
    if not os.path.exists(src):
        raise SystemExit("Không tìm thấy file nguồn: " + src)

    print("Nguồn :", src)
    print("Xuất  :", dst)

    # In tình trạng file gốc
    _, had_c2pa = scan_top_boxes(src)
    print("File gốc có C2PA box:", "CÓ" if had_c2pa else "KHÔNG")

    print("\n[1/3] Remux (-c copy) + xóa metadata + ghi fingerprint CapCut ...")
    strip_and_tag(src, dst, args.creation)

    print("[2/3] Patch ftyp (major_brand -> {}) ...".format(CAPCUT["major_brand"].decode()))
    patch_ftyp(dst)

    print("[3/3] Kiểm chứng ...")
    verify(dst)

    print("\nXONG. File '{}' đã sạch C2PA & mang metadata kiểu CapCut.".format(os.path.basename(dst)))
    print("Lưu ý: SynthID (watermark trong pixel) KHÔNG bị thay đổi vì stream được copy bit-exact.")


if __name__ == "__main__":
    main()
