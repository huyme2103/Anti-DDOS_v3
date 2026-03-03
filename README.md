# 🛡️ Anti-DDoS TCP Proxy v3.0

**Bảo vệ Game Server khỏi tấn công DDoS Layer 7**

```
Người chơi (Game Client)          VPS của bạn
┌──────────────────┐        ┌────────────────────────────────┐
│  Nhập IP VPS     │        │                                │
│  + port_fake     │──Net──→│ Anti-DDoS Proxy (port_fake)    │
│                  │        │       ↓ lọc DDoS               │
│                  │        │ Game Server (port_real, local)  │
└──────────────────┘        └────────────────────────────────┘
```

---

## 📋 Mục Lục

- [Yêu Cầu Hệ Thống](#-yêu-cầu-hệ-thống)
- [Cài Đặt Nhanh (5 phút)](#-cài-đặt-nhanh-5-phút)
- [Cấu Hình Chi Tiết](#-cấu-hình-chi-tiết)
- [Các Preset Có Sẵn](#-các-preset-có-sẵn)
- [Giải Thích Từng Thông Số](#-giải-thích-từng-thông-số)
- [Đọc Stats](#-đọc-stats)
- [Xử Lý Sự Cố](#-xử-lý-sự-cố)
- [Biên Dịch EXE](#-biên-dịch-thành-exe)

---

## 💻 Yêu Cầu Hệ Thống

- **OS:** Windows Server 2016+ hoặc Windows 10+
- **RAM:** tối thiểu 512MB (khuyến nghị 1GB+)
- **CPU:** 1 core trở lên
- **Python:** 3.8+ (nếu chạy bằng script, không cần nếu dùng file EXE)

---

## 🚀 Cài Đặt Nhanh (5 phút)

### Bước 1: Copy file lên VPS

Copy thư mục gồm các file sau lên VPS:
```
Anti-DDOS_Win.exe      (hoặc anti_ddos_proxy.py nếu có Python)
config.py              (file cấu hình - BẮT BUỘC)
run.bat                (file chạy nhanh)
```

### Bước 2: Cấu hình `config.py`

Mở `config.py` và **chỉ cần sửa 2 dòng quan trọng nhất:**

```python
# Port mà người chơi sẽ kết nối vào (nhập vào game client)
port_fake = 14445

# Port game server thật đang chạy trên VPS
port_real = 7777
```

> ⚠️ **`port_fake` và `port_real` phải KHÁC NHAU!**

### Bước 3: Cấu hình Game Server

Game server trên VPS **nên** bind vào `127.0.0.1` (localhost) thay vì `0.0.0.0`:
- Nếu bind `127.0.0.1:7777` → **An toàn** - chỉ Anti-DDoS mới kết nối được
- Nếu bind `0.0.0.0:7777` → Hacker có thể bypass Anti-DDoS, kết nối thẳng vào game

### Bước 4: Chạy

```cmd
run.bat
```

Hoặc chạy trực tiếp:
```cmd
Anti-DDOS_Win.exe
```

### Bước 5: Cấu hình Game Client cho người chơi

Người chơi nhập vào game client:
```
IP:   <IP_VPS_CỦA_BẠN>
Port: 14445              (= port_fake)
```

**KHÔNG BAO GIỜ cho người chơi biết `port_real`!**

---

## ⚙️ Cấu Hình Chi Tiết

### Cấu hình cơ bản (`config.py`)

```python
# ============ MẠNG ============
host_fake = "0.0.0.0"     # Lắng nghe tất cả interface (giữ nguyên)
port_fake = 14445          # Port client kết nối (đổi theo game)

host_real = "127.0.0.1"   # Game server cùng VPS (giữ nguyên)
port_real = 7777           # Port game server thật

# ============ GIỚI HẠN KẾT NỐI ============
max_conn = 30              # Số kết nối tối đa từ 1 IP
timeout_conn = 180         # Ngắt kết nối không hoạt động (giây)
block_on_count = 15        # Block IP sau X lần kết nối liên tục
reset_on_time = 60         # Reset bộ đếm kết nối (giây)
block_time = 30            # Thời gian block IP (phút)
reconnect_interval = 1.5   # Chờ giữa các lần kết nối lại (giây)

# ============ BẢO VỆ PACKET ============
lazy_backend = True        # BẮT BUỘC True - chặn SYN flood
first_packet_timeout = 5.0 # Chờ packet đầu tiên (giây)
first_packet_min_size = 1  # Kích thước tối thiểu packet đầu (byte)
first_packet_max_size = 1024
pps_limit_before_forward = 5    # Packet/giây trước khi vào game
pps_limit_after_forward = 30    # Packet/giây sau khi vào game

# ============ BẢO VỆ LOGIN FLOOD ============
global_login_rate = 8      # Tổng login/giây cho toàn server
login_delay_ms = 200       # Delay nhân tạo trước khi forward login (ms)
login_queue_max = 50       # Số login chờ tối đa
login_per_ip_max = 3       # Login tối đa từ 1 IP
login_per_ip_window = 60.0 # Khoảng thời gian kiểm tra login/IP (giây)
login_burst_threshold = 15 # Số login để kích hoạt burst cooldown
login_burst_window = 3.0   # Cửa sổ phát hiện burst (giây)
login_burst_cooldown = 10.0
login_burst_reduced_rate = 2

# ============ BĂNG THÔNG ============
max_speed_user = 4096      # Tốc độ tối đa client → server (KB/s)
max_speed_server = 4096    # Tốc độ tối đa server → client (KB/s)
max_data_user = 52428800   # Tổng data tối đa mỗi kết nối (50MB)

# ============ HIỂN THỊ ============
stats_interval = 10        # In stats mỗi X giây
verbose_log = False        # True = in chi tiết mỗi kết nối

# ============ IP BAN ============
ban_ip = ""                # IP cố định bị ban (cách nhau bằng dấu cách)

# ============ PROXY BLACKLIST ============
# is_get_sock = 1 để bật tự động download danh sách proxy
is_get_sock = 1
# ban_sock = [...] danh sách URL chứa proxy (đã có sẵn)
```

---

## 🎯 Các Preset Có Sẵn

### Preset A — Chặt (Chống DDoS mạnh, có thể ảnh hưởng người chơi)

```python
max_conn = 15
reconnect_interval = 2.5
block_on_count = 8
block_time = 60
global_login_rate = 5
login_delay_ms = 500
login_per_ip_max = 2
login_burst_threshold = 10
pps_limit_before_forward = 3
pps_limit_after_forward = 20
first_packet_max_size = 512
```

**Dùng khi:** Đang bị DDoS mạnh, ưu tiên bảo vệ server.

### Preset B — Cân Bằng (Khuyến nghị)

```python
max_conn = 30
reconnect_interval = 1.5
block_on_count = 15
block_time = 30
global_login_rate = 12
login_delay_ms = 200
login_per_ip_max = 5
login_burst_threshold = 15
pps_limit_before_forward = 6
pps_limit_after_forward = 30
first_packet_max_size = 1024
```

**Dùng khi:** Bình thường, muốn bảo vệ nhưng không ảnh hưởng người chơi.

### Preset C — Rộng (Ít block người chơi)

```python
max_conn = 50
reconnect_interval = 0.8
block_on_count = 25
block_time = 15
global_login_rate = 20
login_delay_ms = 100
login_per_ip_max = 8
login_burst_threshold = 25
pps_limit_before_forward = 10
pps_limit_after_forward = 50
first_packet_max_size = 2048
```

**Dùng khi:** Server ít bị DDoS, muốn người chơi thoải mái.

---

## 📊 Giải Thích Từng Thông Số

### 🔒 Bảo Vệ Kết Nối

| Thông Số | Ý Nghĩa | Mặc Định |
|----------|---------|----------|
| `max_conn` | Số kết nối tối đa từ 1 IP cùng lúc | 30 |
| `reconnect_interval` | Thời gian chờ giữa các lần kết nối lại từ cùng IP (giây) | 1.5 |
| `block_on_count` | Số lần kết nối trong `reset_on_time` để block IP | 15 |
| `reset_on_time` | Thời gian reset bộ đếm kết nối (giây) | 60 |
| `block_time` | Thời gian block IP (phút) | 30 |
| `timeout_conn` | Ngắt kết nối không hoạt động sau X giây | 180 |

### 🔐 Bảo Vệ Login Flood

| Thông Số | Ý Nghĩa | Mặc Định |
|----------|---------|----------|
| `global_login_rate` | Tổng số login/giây cho toàn server | 8 |
| `login_delay_ms` | Độ trễ nhân tạo trước khi forward login (ms) | 200 |
| `login_queue_max` | Số login chờ tối đa trong queue | 50 |
| `login_per_ip_max` | Login tối đa từ 1 IP trong khoảng thời gian | 3 |
| `login_per_ip_window` | Khoảng thời gian kiểm tra login per-IP (giây) | 60 |
| `login_burst_threshold` | Số login trong `login_burst_window` để kích hoạt cooldown | 15 |
| `login_burst_window` | Cửa sổ thời gian phát hiện burst (giây) | 3 |
| `login_burst_cooldown` | Thời gian giảm rate sau khi phát hiện burst (giây) | 10 |
| `login_burst_reduced_rate` | Login rate giảm xuống khi cooldown | 2 |

### 📦 Bảo Vệ Packet & PPS

| Thông Số | Ý Nghĩa | Mặc Định |
|----------|---------|----------|
| `pps_limit_before_forward` | Packet/giây tối đa TRƯỚC khi vào game | 5 |
| `pps_limit_after_forward` | Packet/giây tối đa SAU khi vào game | 30 |
| `first_packet_min_size` | Kích thước tối thiểu packet đầu tiên (byte) | 1 |
| `first_packet_max_size` | Kích thước tối đa packet đầu tiên (byte) | 1024 |
| `max_packet_before_forward` | Kích thước tối đa mỗi packet khi đang login (byte) | 1024 |
| `max_packet_after_forward` | Kích thước tối đa mỗi packet khi đang chơi (byte) | 65536 |
| `first_packet_timeout` | Thời gian chờ packet đầu tiên, quá thời gian = ngắt (giây) | 5 |

### 🚀 Giới Hạn Băng Thông

| Thông Số | Ý Nghĩa | Mặc Định |
|----------|---------|----------|
| `max_speed_user` | Tốc độ tối đa client → server (KB/s) | 4096 (4MB/s) |
| `max_speed_server` | Tốc độ tối đa server → client (KB/s) | 4096 (4MB/s) |
| `max_data_user` | Tổng dữ liệu tối đa mỗi kết nối (byte) | 52428800 (50MB) |

---

## 📈 Đọc Stats

Tool in stats mỗi 10 giây (tùy chỉnh qua `stats_interval`):

```
[STATS] active=15 blocked=3 proxy_db=250,000 accepted=245
        rej_ban=12 rej_proxy=47 rej_throttle=87 rej_maxconn=5
        rej_pkt=23 rej_pps=31 rej_size=2 rej_login=156
        backends=123 fwd=45.3MB login_q=8 burst=no
```

| Mục | Ý Nghĩa |
|-----|---------|
| `active` | Số kết nối đang hoạt động |
| `blocked` | Số IP đang bị block trong RAM |
| `proxy_db` | Số IP proxy/VPN trong danh sách đen |
| `accepted` | Tổng số kết nối đã chấp nhận |
| `rej_ban` | Bị từ chối do IP bị ban |
| `rej_proxy` | Bị từ chối do IP là proxy/VPN |
| `rej_throttle` | Bị từ chối do reconnect quá nhanh |
| `rej_maxconn` | Bị từ chối do vượt max_conn |
| `rej_pkt` | Bị từ chối do packet đầu tiên không hợp lệ |
| `rej_pps` | Bị ngắt do vượt giới hạn PPS |
| `rej_size` | Bị ngắt do packet quá lớn |
| `rej_login` | Login bị từ chối do vượt rate limit |
| `backends` | Tổng số kết nối backend đã tạo |
| `fwd` | Tổng dữ liệu đã forward |
| `login_q` | Số login đang chờ trong queue |
| `burst` | Có đang trong chế độ burst cooldown không |

### Đánh Giá Hiệu Quả

✅ **Tool hoạt động tốt khi:**
- `rej_login` cao (hàng trăm/ngàn) → tool phá bị chặn
- `rej_throttle` cao → connect flood bị chặn
- `rej_proxy` cao → proxy/VPN bị chặn
- `active` ổn định (~CCU của bạn)
- `burst=no` hầu hết thời gian

⚠️ **Cần điều chỉnh khi:**
- `active` tăng vượt không kiểm soát → giảm `max_conn`
- `rej_login` thấp nhưng vẫn bị lag → tăng `reconnect_interval`
- Người thật bị block → dùng preset rộng hơn (Preset B hoặc C)

---

## 🔧 Xử Lý Sự Cố

### ❌ Lỗi: "Address already in use"
**Nguyên nhân:** Port `port_fake` đã bị chiếm.

**Giải pháp:**
```cmd
netstat -ano | findstr :14445
taskkill /PID <PID> /F
```

### ❌ Lỗi: "Connection refused" đến backend
**Nguyên nhân:** Game server không chạy hoặc sai `port_real`.

**Giải pháp:**
```cmd
netstat -ano | findstr :7777
```
Đảm bảo game server đang chạy trên đúng port.

### ❌ Người chơi thật bị block
**Giải pháp:**
1. Dùng **Preset B** hoặc **Preset C**
2. Tăng `login_per_ip_max` lên 8–10
3. Tăng `global_login_rate` lên 15–20
4. Giảm `reconnect_interval` xuống 1.0

### ❌ Tool phá vẫn login được (bypass)
**Giải pháp:**
1. **Kiểm tra `lazy_backend = True`** (BẮT BUỘC)
2. Dùng **Preset A**
3. Giảm `global_login_rate` xuống 3–5
4. Tăng `login_delay_ms` lên 500
5. Tăng `reconnect_interval` lên 2.0

### ❌ CPU cao (>50%)
**Giải pháp:**
1. Tắt verbose: `verbose_log = False`
2. Giảm `select_batch_size` xuống 32
3. Tăng `select_timeout` lên 0.1
4. Giảm `max_conn` xuống 20

---

## 🔨 Biên Dịch Thành EXE

Để chạy trên VPS không cần cài Python:

```cmd
pip install pyinstaller
pyinstaller --onefile --name Anti-DDOS_Win anti_ddos_proxy.py
```

File EXE nằm trong `dist\Anti-DDOS_Win.exe`. Copy lên VPS cùng với `config.py`.

---

## ⚠️ Những Giá Trị TUYỆT ĐỐI KHÔNG NÊN ĐỔI

```python
lazy_backend = True           # BẮT BUỘC - đổi False = tool mất tác dụng
reconnect_interval = 1.5      # Không giảm < 1
first_packet_timeout = 5.0    # Không > 8
```

---

## 🛡️ 12 Lớp Bảo Vệ

Tool bảo vệ game server qua 12 lớp theo thứ tự:

1. **IP Ban** — block IP từ danh sách cố định + RAM
2. **Proxy/VPN Blacklist** — tự động download & block IP proxy/VPN
3. **Reconnect Throttle** — giới hạn tốc độ kết nối lại
4. **Per-IP Connection Limit** — giới hạn số kết nối từ 1 IP
5. **State Machine** — quản lý trạng thái kết nối chặt chẽ
6. **First-Packet Validation** — kiểm tra packet đầu tiên
7. **Lazy Backend** — chỉ kết nối game server sau khi packet hợp lệ
8. **PPS Limit** — giới hạn packets per second
9. **Packet Size Limit** — giới hạn kích thước packet
10. **Bandwidth Limit** — giới hạn băng thông
11. **Max Data** — giới hạn tổng data mỗi kết nối
12. **Login Flood Protection** — chống flood login (queue + burst detection)

---

## 💡 Lời Khuyên

1. ✅ **Luôn dùng Preset B** nếu chưa chắc
2. ✅ **Không đổi `lazy_backend`, `reconnect_interval`, `first_packet_timeout`**
3. ✅ **Tắt `verbose_log` khi chạy production**
4. ✅ **Backup config.py trước khi chỉnh sửa**
5. ✅ **Theo dõi stats 5–10 phút đầu để điều chỉnh**
6. ✅ **Game server bind `127.0.0.1` để tránh bypass**
7. ✅ **Không cho ai biết `port_real`**
8. ✅ **Đổi port RDP nếu tắt firewall**
