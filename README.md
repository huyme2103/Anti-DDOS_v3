# 🛡️ Anti-DDoS TCP Proxy v3.0 — Hướng Dẫn Sử Dụng

## 📋 Mục Lục
1. [Giới Thiệu](#giới-thiệu)
2. [Cài Đặt](#cài-đặt)
3. [Cấu Hình](#cấu-hình)
4. [Khởi Động Tool](#khởi-động-tool)
5. [Preset Tối Ưu Theo CCU](#preset-tối-ưu-theo-ccu)
6. [Giải Thích Các Thông Số](#giải-thích-các-thông-số)
7. [Xử Lý Sự Cố](#xử-lý-sự-cố)
8. [Biên Dịch Thành EXE](#biên-dịch-thành-exe)

---

## 📖 Giới Thiệu

**Anti-DDoS TCP Proxy v3.0** là công cụ chống DDoS Layer-7 dành cho game server, đặc biệt hiệu quả với:
- ✅ **TCP connect/disconnect flood** — reconnect throttle
- ✅ **Login flood** — rate limit + queue + burst detection
- ✅ **Packet spam (PPS)** — giới hạn packet/giây
- ✅ **Bandwidth abuse** — giới hạn tốc độ
- ✅ **Proxy/VPN** — block danh sách proxy công khai

### Kiến Trúc Hoạt Động
```
Client (Người chơi) → PORT_FAKE (80) → [Anti-DDoS Proxy] → PORT_REAL (81) → Game Server
```

Tool đứng giữa, **lọc traffic xấu** trước khi chuyển đến game server thật.

---

## 🔧 Cài Đặt

### Yêu Cầu
- **Windows VPS/Server** (Windows 10, Server 2016+)
- **Python 3.8+** (nếu chạy source code) hoặc dùng file `.exe` đã biên dịch
- **Game server** đang chạy trên localhost (127.0.0.1)

### Cấu Trúc Thư Mục
```
Anti-DDOS_v2.0.3/
├── anti_ddos_proxy.py      ← Engine chính (source code)
├── config.py                ← File cấu hình (QUAN TRỌNG)
├── run_proxy.bat            ← Launcher (khởi động nhanh)
├── README.md                ← File này
└── block_ip.txt             ← Danh sách IP bị block (tự động tạo)
```

---

## ⚙️ Cấu Hình

### Bước 1: Mở File `config.py`

File này chứa **TẤT CẢ** các thông số điều khiển tool.

### Bước 2: Thiết Lập Port

**QUAN TRỌNG:** Bạn phải biết port thật của game server.

```python
# Port giả (mở ra ngoài internet, người chơi kết nối vào đây)
port_fake = 80

# Port thật của game server (game server phải listen ở port này)
port_real = 81
```

**Ví dụ:**
- Game server đang chạy ở port **8888**
- Bạn muốn người chơi kết nối vào port **80**

→ Sửa thành:
```python
port_fake = 80
port_real = 8888
```

### Bước 3: Thiết Lập Host

```python
# Lắng nghe trên tất cả interface (khuyến nghị)
host_fake = "0.0.0.0"

# Game server ở localhost (khuyến nghị)
host_real = "127.0.0.1"
```

⚠️ **Chú ý:** Game server phải đổi port listen từ `80` → `8888` (hoặc port khác), vì port `80` giờ do Anti-DDoS tool chiếm.

### Bước 4: Chọn Preset Phù Hợp Với CCU

Xem phần [Preset Tối Ưu Theo CCU](#preset-tối-ưu-theo-ccu) bên dưới.

---

## 🚀 Khởi Động Tool

### Cách 1: Dùng Launcher (Khuyến Nghị)
```cmd
run_proxy.bat
```

### Cách 2: Chạy Trực Tiếp Python
```cmd
python anti_ddos_proxy.py
```

### Cách 3: Chạy File EXE (Sau Khi Biên Dịch)
```cmd
Anti-DDOS_Win_v3.exe
```

### Kiểm Tra Hoạt Động
Nếu thành công, bạn sẽ thấy:
```
============================================
  Anti-DDoS TCP Proxy v3.0 — Layer-7 Protection Engine
============================================
  Listening : 0.0.0.0:80
  Backend   : 127.0.0.1:8888
  Max conn/IP: 30
  Reconnect interval: 1.5s
  Lazy backend: True
  PPS limits: 6 (pre) / 30 (post)
  Login rate: 12/s  delay: 200ms
  Login burst: 15 in 3.0s → cooldown 10.0s
============================================

[STATS] active=0 blocked=0 accepted=0 ...
```

---

## 🎯 Preset Tối Ưu Theo CCU

### 🟢 PRESET A — CCU Thấp (~30–50 người)
**Dùng khi:** Server nhỏ, ít người chơi, nhưng thường bị tool phá login.

```python
# Login (nghiêm ngặt)
global_login_rate = 5
login_delay_ms = 300
login_queue_max = 30

login_per_ip_max = 2
login_per_ip_window = 60

login_burst_threshold = 10
login_burst_window = 3.0
login_burst_cooldown = 15.0
login_burst_reduced_rate = 1

# Packet & PPS
pps_limit_before_forward = 4
pps_limit_after_forward = 20

first_packet_max_size = 512
max_packet_after_forward = 65536
```

**Hiệu quả:** Tool phá **chết hoàn toàn**, nhưng người chơi thật delay ~0.3s khi login.

---

### 🟡 PRESET B — CCU Trung Bình (~100–150) ⭐ **KHUYẾN NGHỊ**
**Dùng khi:** Bạn chưa chắc CCU, hoặc CCU dao động 50–200.

```python
# Login (cân bằng)
global_login_rate = 12
login_delay_ms = 200
login_queue_max = 50

login_per_ip_max = 5
login_per_ip_window = 60

login_burst_threshold = 15
login_burst_window = 3.0
login_burst_cooldown = 10.0
login_burst_reduced_rate = 3

# Packet & PPS
pps_limit_before_forward = 6
pps_limit_after_forward = 30

first_packet_max_size = 512
max_packet_after_forward = 65536
```

**Hiệu quả:** Tool phá **chết hẳn**, người chơi thật delay ~0.2s (không nhận ra).

---

### 🔴 PRESET C — CCU Cao (~300–500 người)
**Dùng khi:** Server lớn, nhiều người login cùng lúc (event, peak time).

```python
# Login (rộng rãi)
global_login_rate = 20
login_delay_ms = 100
login_queue_max = 100

login_per_ip_max = 8
login_per_ip_window = 60

login_burst_threshold = 30
login_burst_window = 5.0
login_burst_cooldown = 8.0
login_burst_reduced_rate = 8

# Packet & PPS
pps_limit_before_forward = 10
pps_limit_after_forward = 50

first_packet_max_size = 1024
max_packet_after_forward = 65536
```

**Hiệu quả:** Tool phá bị **chậm lại**, nhưng người thật gần như **không delay**.

---

### ⚠️ CÁC GIÁ TRỊ TUYỆT ĐỐI KHÔNG NÊN ĐỔI

```python
lazy_backend = True           # BẮT BUỘC — đổi thành False → tool phá sống lại
reconnect_interval = 1.5      # Đừng giảm <1
first_packet_timeout = 5.0    # Đừng >8
```

Đổi những giá trị này = tool phá sẽ hoạt động trở lại.

---

## 📚 Giải Thích Các Thông Số

### 🔒 Bảo Vệ Kết Nối

| Thông Số | Ý Nghĩa | Khuyến Nghị |
|----------|---------|-------------|
| `max_conn` | Số kết nối tối đa từ 1 IP | 30 (đừng >50) |
| `reconnect_interval` | Thời gian chờ giữa các lần kết nối lại từ cùng IP (giây) | 1.5 (đừng <1) |
| `block_on_count` | Số lần kết nối trong `reset_on_time` để block IP | 15 |
| `reset_on_time` | Thời gian reset bộ đếm kết nối (giây) | 60 |
| `timeout_conn` | Ngắt kết nối không hoạt động sau X giây | 180 |

### 🔐 Bảo Vệ Login Flood

| Thông Số | Ý Nghĩa | Preset B |
|----------|---------|----------|
| `global_login_rate` | Tổng số login/giây cho toàn server | **12** |
| `login_delay_ms` | Độ trễ nhân tạo trước khi forward login packet (ms) | **200** |
| `login_queue_max` | Số login chờ tối đa trong queue | **50** |
| `login_per_ip_max` | Login tối đa từ 1 IP trong khoảng thời gian | **5** |
| `login_per_ip_window` | Khoảng thời gian kiểm tra login per-IP (giây) | **60** |
| `login_burst_threshold` | Số login trong `login_burst_window` để kích hoạt cooldown | **15** |
| `login_burst_window` | Cửa sổ thời gian phát hiện burst (giây) | **3** |
| `login_burst_cooldown` | Thời gian giảm rate sau khi phát hiện burst (giây) | **10** |
| `login_burst_reduced_rate` | Login rate giảm xuống khi cooldown | **3** |

### 📦 Bảo Vệ Packet & PPS

| Thông Số | Ý Nghĩa | Preset B |
|----------|---------|----------|
| `pps_limit_before_forward` | Packet/giây tối đa **TRƯỚC** khi vào game | **6** |
| `pps_limit_after_forward` | Packet/giây tối đa **SAU** khi vào game | **30** |
| `first_packet_min_size` | Kích thước tối thiểu packet đầu tiên (byte) | 1 |
| `first_packet_max_size` | Kích thước tối đa packet đầu tiên (byte) | **512** |
| `max_packet_before_forward` | Kích thước tối đa mỗi packet khi đang login (byte) | **512** |
| `max_packet_after_forward` | Kích thước tối đa mỗi packet khi đang chơi (byte) | 65536 |
| `first_packet_timeout` | Thời gian chờ packet đầu tiên, quá thời gian = ngắt (giây) | **5** |

### 🚦 Giới Hạn Băng Thông

| Thông Số | Ý Nghĩa | Mặc Định |
|----------|---------|----------|
| `max_speed_user` | Tốc độ tối đa client → server (KB/s) | 4096 (4MB/s) |
| `max_speed_server` | Tốc độ tối đa server → client (KB/s) | 4096 (4MB/s) |
| `max_data_user` | Tổng dữ liệu tối đa mỗi kết nối (byte) | 52428800 (50MB) |

---

## 🛠️ Xử Lý Sự Cố

### ❌ Lỗi: "Address already in use"
**Nguyên nhân:** Port `port_fake` đã bị chiếm.

**Giải pháp:**
1. Kiểm tra xem game server có đang listen ở port `port_fake` không
2. Dừng game server, hoặc đổi `port_fake` sang port khác (ví dụ: 8080)
3. Dừng tool Anti-DDoS cũ nếu đang chạy

```cmd
netstat -ano | findstr :80
taskkill /PID <PID> /F
```

### ❌ Lỗi: "Connection refused" đến backend
**Nguyên nhân:** Game server không chạy hoặc sai `port_real`.

**Giải pháp:**
1. Kiểm tra game server đang chạy:
```cmd
netstat -ano | findstr :8888
```
2. Sửa `port_real` trong `config.py` cho đúng

### ❌ Người chơi thật bị block
**Nguyên nhân:** Cài đặt quá nghiêm ngặt.

**Giải pháp:**
1. Dùng **Preset B** hoặc **Preset C**
2. Tăng `login_per_ip_max` lên 8–10
3. Tăng `global_login_rate` lên 15–20
4. Giảm `reconnect_interval` xuống 1.0

### ❌ Tool phá vẫn login được (bypass)
**Nguyên nhân:** Cài đặt quá lỏng lẻo.

**Giải pháp:**
1. **KIỂM TRA `lazy_backend = True`** (BẮT BUỘC)
2. Dùng **Preset A**
3. Giảm `global_login_rate` xuống 3–5
4. Tăng `login_delay_ms` lên 500
5. Tăng `reconnect_interval` lên 2.0

### ❌ CPU cao (>50%)
**Nguyên nhân:** Quá nhiều kết nối hoặc log verbose.

**Giải pháp:**
1. Tắt verbose:
```python
verbose_log = False
```
2. Giảm `select_batch_size` xuống 32
3. Tăng `select_timeout` lên 0.1
4. Giảm `max_conn` xuống 20

---

## 📦 Biên Dịch Thành EXE

Để chạy trên VPS không cần cài Python:

### Bước 1: Cài PyInstaller
```cmd
pip install pyinstaller
```

### Bước 2: Biên Dịch
```cmd
cd "C:\Users\HUYPC\Downloads\Anti-DDOS_Win_v2.0.3v1\Anti-DDOS_v2.0.3"
pyinstaller --onefile --name Anti-DDOS_Win_v3 anti_ddos_proxy.py
```

### Bước 3: Lấy File EXE
File sẽ nằm trong `dist\Anti-DDOS_Win_v3.exe`

### Bước 4: Copy File
Copy 2 file này lên VPS:
- `Anti-DDOS_Win_v3.exe`
- `config.py` (cùng thư mục)

### Bước 5: Chạy
```cmd
Anti-DDOS_Win_v3.exe
```

---

## 📊 Đọc Stats

Tool in stats mỗi 10 giây (tuỳ chỉnh qua `stats_interval`):

```
[STATS] active=15 blocked=3 accepted=245 rej_ban=12 rej_throttle=87 
        rej_maxconn=5 rej_pkt=23 rej_pps=31 rej_size=2 rej_login=156 
        backends=123 fwd=45.3MB login_q=8 burst=no
```

| Mục | Ý Nghĩa |
|-----|---------|
| `active` | Số kết nối đang hoạt động |
| `blocked` | Số IP đang bị block trong RAM |
| `accepted` | Tổng số kết nối đã chấp nhận |
| `rej_ban` | Số kết nối bị từ chối do IP bị ban |
| `rej_throttle` | Số kết nối bị từ chối do reconnect quá nhanh |
| `rej_maxconn` | Số kết nối bị từ chối do vượt max_conn |
| `rej_pkt` | Số kết nối bị từ chối do packet đầu tiên không hợp lệ |
| `rej_pps` | Số kết nối bị ngắt do vượt giới hạn PPS |
| `rej_size` | Số kết nối bị ngắt do packet quá lớn |
| `rej_login` | Số login bị từ chối do vượt rate limit |
| `backends` | Tổng số kết nối backend đã tạo |
| `fwd` | Tổng dữ liệu đã forward |
| `login_q` | Số login đang chờ trong queue |
| `burst` | Có đang trong chế độ burst cooldown không |

### Đánh Giá Hiệu Quả
✅ **Tool hoạt động tốt khi:**
- `rej_login` cao (hàng trăm/ngàn) → tool phá bị chặn
- `rej_throttle` cao → connect flood bị chặn
- `active` ổn định (~CCU của bạn)
- `burst=no` hầu hết thời gian

❌ **Tool cần điều chỉnh khi:**
- `active` tăng vọt không kiểm soát → giảm `max_conn`
- `rej_login` thấp nhưng vẫn bị lag → tăng `reconnect_interval`
- Người thật bị block → dùng preset rộng hơn

---

## 🔥 Lời Khuyên Cuối

1. ✅ **Luôn dùng Preset B** nếu chưa chắc
2. ✅ **Không đổi `lazy_backend`, `reconnect_interval`, `first_packet_timeout`**
3. ✅ **Tắt `verbose_log` khi chạy production**
4. ✅ **Backup config.py trước khi chỉnh sửa**
5. ✅ **Theo dõi stats 5–10 phút đầu để điều chỉnh**
6. ✅ **Biên dịch thành EXE để tối ưu hiệu năng**

---

## 📞 Hỗ Trợ

Nếu gặp vấn đề, kiểm tra:
1. File `config.py` có đúng cú pháp Python không
2. Port game server có chạy không (`netstat -ano`)
3. Firewall Windows có block port không

**Chúc bạn chống DDoS thành công! 🛡️**
