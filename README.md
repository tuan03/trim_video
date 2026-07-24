# 🎬 Veo3 Trim Tool — Cắt gọn video AI cho khớp ảnh mốc

Công cụ **kéo–thả** giúp cắt phần bị "trôi" (drift) ở **đầu** hoặc **đuôi** video do Veo (và các AI tạo video ảnh start/end) sinh ra, để các clip khớp đúng ảnh mốc và **nối lại liền mạch**.

> **Vấn đề nó giải quyết:** Khi bạn tạo video Veo bằng ảnh *start* + ảnh *end*, khung hình cuối (và đôi khi cả khung hình đầu) thường **không khớp** với ảnh bạn truyền vào — bị lệch màu, lệch tư thế, "trôi" vài giây. Khi ghép nhiều clip thành video dài, chỗ nối bị **giật/nhảy hình**. Tool này tìm đúng khung hình khớp ảnh mốc nhất rồi cắt bỏ đoạn thừa.

---

## 📑 Mục lục
- [Tải & chạy (không cần cài gì)](#-tải--chạy-không-cần-cài-gì)
- [Cách dùng tổng quát](#-cách-dùng-tổng-quát)
- [3 chế độ — dùng khi nào](#-3-chế-độ--dùng-khi-nào)
  - [Chế độ 1: Cắt ĐUÔI (Video + Ảnh)](#chế-độ-1-cắt-đuôi--video--ảnh)
  - [Chế độ 2: Cắt ĐẦU bằng video trước (Video + Video)](#chế-độ-2-cắt-đầu--video--video)
  - [Chế độ 3: Cắt ĐẦU bằng ảnh (Ảnh + Video)](#chế-độ-3-cắt-đầu--ảnh--video)
- [Các tuỳ chọn](#️-các-tuỳ-chọn)
- [Quy tắc đặt tên file xuất ra](#-quy-tắc-đặt-tên-file-xuất-ra)
- [Quy trình nối nhiều clip Veo thành video dài](#-quy-trình-nối-nhiều-clip-veo-thành-video-dài)
- [Xử lý sự cố (FAQ)](#-xử-lý-sự-cố-faq)
- [Nâng cao: build lại & dùng dòng lệnh](#-nâng-cao-build-lại--dùng-dòng-lệnh)
- [Cấu trúc thư mục](#-cấu-trúc-thư-mục)

---

## 📥 Tải & chạy (không cần cài gì)

1. Tải toàn bộ thư mục repo về (nút **Code → Download ZIP**, hoặc `git clone`).
2. Giữ nguyên các file cạnh nhau — **quan trọng**:
   ```
   VeoTrimTool.exe
   ffmpeg.exe
   ffprobe.exe
   avcodec-60.dll, avformat-60.dll, ... (các file .dll)
   ```
3. **Double-click `VeoTrimTool.exe`** là chạy. Không cần cài Python, không cần cài ffmpeg.

> ⚠️ Đừng tách `VeoTrimTool.exe` ra khỏi các file `ffmpeg.exe`, `ffprobe.exe` và `.dll` — thiếu chúng tool sẽ báo lỗi không tìm thấy ffmpeg. Nếu máy bạn **đã cài sẵn ffmpeg trong PATH** thì có thể chạy exe một mình cũng được.

---

## 🖱️ Cách dùng tổng quát

Cửa sổ có **2 ô kéo thả**. Bạn kéo 2 file vào (hoặc bấm vào ô để chọn file).

- **Cả 2 ô đều nhận VIDEO hoặc ẢNH.**
- Tool **tự động nhận biết** bạn thả gì và chọn đúng chế độ xử lý (xem bảng dưới).
- Mặc định **đủ 2 file là tự chạy** ngay. Muốn tự bấm thì bỏ tick "Tự chạy khi đủ 2 file" rồi nhấn **▶ Xử lý**.
- Kết quả lưu **ngay tại thư mục của video** được xử lý, **ghi đè** nếu file trùng tên.

| Ô 1 kéo vào | Ô 2 kéo vào | Chế độ |
|:---:|:---:|:---|
| 🎬 Video | 🖼️ Ảnh | **Cắt ĐUÔI** video cho khớp ảnh end |
| 🎬 Video | 🎬 Video | **Cắt ĐẦU** video 2 cho khớp frame cuối của video 1 |
| 🖼️ Ảnh | 🎬 Video | **Cắt ĐẦU** video 2 cho khớp ảnh |

---

## 🎯 3 chế độ — dùng khi nào

### Chế độ 1: Cắt ĐUÔI — (Video + Ảnh)

> **Ô 1 = 🎬 Video cần cắt · Ô 2 = 🖼️ Ảnh end mong muốn**

**Dùng khi:** Bạn tạo 1 clip Veo và muốn nó **kết thúc đúng bằng ảnh end** bạn đã truyền vào, nhưng Veo tạo ra đoạn cuối bị trôi/lệch.

**Tool làm gì:**
1. Co ảnh end về đúng kích thước video.
2. Quét các frame trong **N giây cuối** (mặc định 3s), so sánh từng frame với ảnh end.
3. Tìm frame **giống ảnh end nhất** rồi **cắt bỏ mọi frame phía sau** nó.

```
Video gốc:  [========================|~~trôi~~]   (đuôi lệch dần khỏi ảnh end)
                                     ▲ frame khớp ảnh end nhất
Kết quả:    [========================]            (cắt sạch đuôi thừa)
```

**Xuất ra 2 file** (cùng thư mục video):
- `{tên}_trim.mp4` — video đã cắt đuôi.
- `{tên}_last_frame.png` — ảnh frame cuối cùng của video sau cắt (dùng làm **ảnh start cho clip kế tiếp**).

**Ví dụ:** Thả `canh1.mp4` vào ô 1, thả `end.jpg` vào ô 2 → nhận `canh1_trim.mp4` + `canh1_last_frame.png`.

---

### Chế độ 2: Cắt ĐẦU — (Video + Video)

> **Ô 1 = 🎬 Video TRƯỚC · Ô 2 = 🎬 Video SAU (cần cắt đầu)**

**Dùng khi:** Bạn nối 2 clip. Clip sau (video 2) thường được tạo từ **frame cuối của clip trước** làm ảnh start, nên **vài frame đầu của clip 2 bị lặp lại/quá giống** đoạn cuối clip 1 → nối vào bị "khựng". Bạn muốn **bỏ đoạn đầu thừa** của clip 2.

**Tool làm gì:**
1. Lấy **frame CUỐI của video 1** làm ảnh mốc.
2. Quét **N giây đầu** của video 2 (mặc định 3s). Lúc đầu video 2 giống mốc nhất, rồi **trôi xa dần**.
3. Tìm **frame xa nhất (muộn nhất) mà vẫn còn khớp** mốc trong ngưỡng cho phép, rồi **cắt bỏ toàn bộ đoạn đầu** tới frame đó.

```
Video 1:   [=====================END]
Video 2:   [START~lặp lại~|=====================]   (đầu clip 2 trùng cuối clip 1)
                          ▲ frame xa nhất còn khớp END của clip 1
Kết quả:                  [=====================]   (cắt bỏ đoạn đầu trùng)
```

**Xuất ra:** `{tên video 2}_trim.mp4` — video 2 đã cắt đầu, ghép ngay sau video 1 sẽ mượt.

**Mẹo:** Nếu cắt **quá ít**, tăng **Ngưỡng cắt đầu**. Nếu cắt **quá tay** (mất cả nội dung muốn giữ), giảm ngưỡng xuống.

---

### Chế độ 3: Cắt ĐẦU — (Ảnh + Video)

> **Ô 1 = 🖼️ Ảnh mốc · Ô 2 = 🎬 Video cần cắt đầu**

**Dùng khi:** Giống Chế độ 2, nhưng bạn **không có clip trước** hoặc muốn dùng **một ảnh cụ thể** làm mốc cho điểm bắt đầu (ví dụ ảnh start bạn đã truyền vào Veo). Tool cắt đầu video cho tới khi khớp ảnh đó.

**Tool làm gì:** Y hệt Chế độ 2, chỉ khác là ảnh mốc lấy từ **ảnh bạn thả vào** thay vì frame cuối video 1.

**Xuất ra:** `{tên video}_trim.mp4`.

---

## ⚙️ Các tuỳ chọn

| Tuỳ chọn | Ý nghĩa | Mặc định |
|---|---|---|
| **Giây quét** | Số giây ở đầu/đuôi video được quét để tìm điểm cắt. Đặt lớn hơn nếu đoạn trôi dài. | `3.0` |
| **So sánh** | Cách đo độ giống giữa frame và ảnh mốc:<br>• `combined` — kết hợp SSIM + MSE (khuyên dùng)<br>• `ssim` — theo cấu trúc/cảm nhận mắt<br>• `mse` — theo chênh lệch pixel thô | `combined` |
| **Ngưỡng cắt đầu** | *(chỉ dùng cho chế độ cắt đầu)* Mức chấp nhận "trôi" trước khi dừng cắt. **Lớn → cắt bỏ nhiều đầu hơn**; **nhỏ → chỉ cắt phần gần như y hệt.** | `0.15` |

> **SSIM** (0→1, càng cao càng giống) và **MSE** (càng thấp càng giống) là 2 chỉ số tool hiển thị sau khi xử lý để bạn biết mức khớp có tốt không. SSIM ≈ 0.85+ thường là khớp rất tốt.

---

## 📁 Quy tắc đặt tên file xuất ra

Luôn lưu **cùng thư mục với video được xử lý**, **ghi đè** nếu đã tồn tại:

| Chế độ | File xuất ra |
|---|---|
| Cắt đuôi (Video + Ảnh) | `{tên}_trim.mp4` và `{tên}_last_frame.png` |
| Cắt đầu (Video + Video) | `{tên video 2}_trim.mp4` |
| Cắt đầu (Ảnh + Video) | `{tên video}_trim.mp4` |

Ví dụ `D:\clip\scene1.mp4` → `D:\clip\scene1_trim.mp4`.

---

## 🔗 Quy trình nối nhiều clip Veo thành video dài

Kết hợp các chế độ để chuỗi clip liền mạch:

1. **Clip 1:** dùng **Chế độ 1** (Video + Ảnh end) → được `clip1_trim.mp4` và `clip1_last_frame.png`.
2. **Tạo clip 2** trên Veo, dùng chính `clip1_last_frame.png` làm ảnh start.
3. **Clip 2:** dùng **Chế độ 2** — thả `clip1_trim.mp4` (ô 1) + `clip2.mp4` (ô 2) → `clip2_trim.mp4` đã cắt đầu cho khớp cuối clip 1.
4. Lặp lại cho các clip sau.
5. Ghép các file `_trim.mp4` theo thứ tự (bằng phần mềm dựng như CapCut/Premiere, hoặc ffmpeg concat).

> Nhờ cắt đuôi clip trước **và** cắt đầu clip sau về cùng một khung hình mốc, chỗ nối gần như không thấy đường ghép.

---

## 🛠️ Xử lý sự cố (FAQ)

**Báo lỗi không tìm thấy ffmpeg / không chạy được?**
Đảm bảo `ffmpeg.exe`, `ffprobe.exe` và các file `.dll` nằm **cùng thư mục** với `VeoTrimTool.exe`.

**Kết quả cắt chưa đúng ý (đuôi vẫn lệch / đầu cắt thiếu)?**
- Tăng **Giây quét** nếu đoạn trôi dài hơn 3 giây.
- Với chế độ cắt đầu: chỉnh **Ngưỡng cắt đầu** (lớn = cắt nhiều hơn).
- Thử đổi **So sánh** sang `ssim` nếu video thay đổi sáng/màu nhiều.

**SSIM báo thấp (ví dụ < 0.5)?**
Có thể ảnh mốc không thật sự khớp với bất kỳ frame nào (chọn nhầm ảnh, hoặc Veo tạo lệch nhiều). Kiểm tra lại ảnh end/ảnh mốc.

**Windows SmartScreen chặn khi mở exe?**
Do exe chưa ký số. Bấm **More info → Run anyway** (file do bạn tự build từ source trong repo này).

**Muốn tự chạy, không muốn tự động?**
Bỏ tick "Tự chạy khi đủ 2 file", rồi bấm **▶ Xử lý**.

---

## 🧑‍💻 Nâng cao: build lại & dùng dòng lệnh

### Build lại `VeoTrimTool.exe` từ source
Cần cài Python 3.9+ rồi chạy:
```bat
build.cmd
```
File này tự cài thư viện (`pyinstaller`, `tkinterdnd2`, `numpy`, `pillow`, `scikit-image`) và đóng gói `trim_ui.py` thành `VeoTrimTool.exe`.

### Dùng bằng dòng lệnh (không cần UI)
Lõi xử lý nằm ở `trim_to_end.py`, chạy trực tiếp cho chế độ **cắt đuôi**:
```bash
# Xem trước điểm cắt (không xuất file)
python trim_to_end.py video.mp4 end.jpg --seconds 3 --dry-run

# Cắt đuôi và xuất file
python trim_to_end.py video.mp4 end.jpg --seconds 3 --metric combined
```
Tham số: `--seconds N`, `--metric combined|ssim|mse`, `--crf N` (chất lượng, thấp = đẹp hơn), `--out-video`, `--out-frame`.

> Chế độ cắt đầu có thể gọi bằng code qua hàm `trim_to_end.run_head_trim(video, ref_image, ...)`.

---

## 📂 Cấu trúc thư mục

| File | Vai trò |
|---|---|
| `VeoTrimTool.exe` | Ứng dụng kéo–thả (bản đóng gói, chạy trực tiếp) |
| `ffmpeg.exe`, `ffprobe.exe`, `*.dll` | Bộ ffmpeg đi kèm để exe chạy độc lập |
| `trim_ui.py` | Mã nguồn giao diện kéo–thả |
| `trim_to_end.py` | Mã nguồn lõi xử lý (tìm điểm cắt, cắt, xuất frame) |
| `build.cmd` | Script build ra `VeoTrimTool.exe` |
| `README.md` | Tài liệu này |

---

*Made for anh em làm video bằng Veo AI 🎥*
