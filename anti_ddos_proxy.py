#!/usr/bin/env python3
"""
Anti-DDoS TCP Proxy v3.0 — Layer-7 Protection Engine
=====================================================
Architecture:  Client → FakePort → [This Proxy] → RealPort (game server)
Design:        Non-blocking select() loop, zero threads per connection
Target:        Windows VPS, compiled via PyInstaller

Protection layers (in order of evaluation):
  1. IP ban check (RAM / file / firewall)
  2. Proxy/VPN blacklist check (auto-downloaded from ban_sock URLs)
  3. Time-based reconnect throttle
  4. Per-IP connection limit
  5. State machine (NEW → WAIT_FIRST_PACKET → FORWARDING → CLOSED)
  6. First-packet validation (size, timeout)
  7. Lazy backend connection (only after valid first packet)
  8. PPS limit (pre-forward and post-forward)
  9. Packet size hard limits
 10. Bandwidth limits (per-user, per-server)
 11. Max data per connection
 12. Login flood protection (global rate, per-IP rate, queue, burst detection)

All counters live in RAM. No file I/O or firewall calls on hot paths.
"""

import socket
import select
import time
import sys
import os
import collections
import importlib.util
import ctypes
import threading
import urllib.request

# ============================================================
#  CONFIG LOADING
# ============================================================

def load_config(path="config.py"):
    """Load config.py as a module, return namespace dict."""
    spec = importlib.util.spec_from_file_location("config", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return {k: getattr(mod, k) for k in dir(mod) if not k.startswith("_")}

# Resolve config path relative to this script / exe
_base = os.path.dirname(os.path.abspath(sys.argv[0]))
CFG = load_config(os.path.join(_base, "config.py"))

# Shortcuts
HOST_FAKE       = CFG.get("host_fake", "0.0.0.0")
PORT_FAKE       = int(CFG.get("port_fake", 80))
HOST_REAL       = CFG.get("host_real", "127.0.0.1")
PORT_REAL       = int(CFG.get("port_real", 81))

MAX_CONN        = int(CFG.get("max_conn", 30))
MAX_SPEED_USER  = int(CFG.get("max_speed_user", 4096)) * 1024  # bytes/sec
MAX_SPEED_SRV   = int(CFG.get("max_speed_server", 4096)) * 1024
MAX_DATA_USER   = int(CFG.get("max_data_user", 0))
TIMEOUT_CONN    = float(CFG.get("timeout_conn", 180))
BLOCK_ON_COUNT  = int(CFG.get("block_on_count", 15))
RESET_ON_TIME   = float(CFG.get("reset_on_time", 60))
BLOCK_TIME      = float(CFG.get("block_time", 30)) * 60  # seconds

# New L7 settings
RECONNECT_INTV  = float(CFG.get("reconnect_interval", 1.5))
LAZY_BACKEND    = bool(CFG.get("lazy_backend", True))
FIRST_PKT_TMO   = float(CFG.get("first_packet_timeout", 5.0))
FIRST_PKT_MIN   = int(CFG.get("first_packet_min_size", 1))
FIRST_PKT_MAX   = int(CFG.get("first_packet_max_size", 1024))
PPS_BEFORE      = int(CFG.get("pps_limit_before_forward", 5))
PPS_AFTER       = int(CFG.get("pps_limit_after_forward", 30))
PPS_WINDOW      = float(CFG.get("pps_window", 1.0))
MAX_PKT_BEFORE  = int(CFG.get("max_packet_before_forward", 1024))
MAX_PKT_AFTER   = int(CFG.get("max_packet_after_forward", 65536))
SEL_BATCH       = int(CFG.get("select_batch_size", 64))
SEL_TIMEOUT     = float(CFG.get("select_timeout", 0.05))

# Login flood settings
GLOBAL_LOGIN_RATE       = float(CFG.get("global_login_rate", 8))
LOGIN_DELAY_MS          = float(CFG.get("login_delay_ms", 200))
LOGIN_QUEUE_MAX         = int(CFG.get("login_queue_max", 50))
LOGIN_BURST_THRESH      = int(CFG.get("login_burst_threshold", 15))
LOGIN_BURST_WINDOW      = float(CFG.get("login_burst_window", 3.0))
LOGIN_BURST_COOLDOWN    = float(CFG.get("login_burst_cooldown", 10.0))
LOGIN_BURST_REDUCED     = float(CFG.get("login_burst_reduced_rate", 2))
LOGIN_PER_IP_MAX        = int(CFG.get("login_per_ip_max", 3))
LOGIN_PER_IP_WINDOW     = float(CFG.get("login_per_ip_window", 60.0))

STATS_INTERVAL  = int(CFG.get("stats_interval", 10))
VERBOSE         = bool(CFG.get("verbose_log", False))

# Pre-parsed banned IPs
BANNED_IPS = set()
_ban_str = CFG.get("ban_ip", "")
if _ban_str:
    for ip in _ban_str.replace(",", " ").split():
        ip = ip.strip()
        if ip:
            BANNED_IPS.add(ip)

# Proxy/VPN ban list (loaded from ban_sock URLs in background)
BAN_SOCK_URLS   = CFG.get("ban_sock", [])
BAN_UA_LIST     = CFG.get("ban_ua", [])
PROXY_BAN_IPS   = set()   # populated by background thread
_proxy_ban_lock = threading.Lock()
_PROXY_FETCH_INTERVAL = 3600  # re-fetch every 1 hour

# ============================================================
#  PROXY BLACKLIST LOADER (background thread)
# ============================================================

def _fetch_proxy_list():
    """Download proxy IPs from ban_sock URLs and populate PROXY_BAN_IPS."""
    global PROXY_BAN_IPS
    if not BAN_SOCK_URLS:
        return
    print(f"[ProxyBan] Starting download from {len(BAN_SOCK_URLS)} sources...")
    new_ips = set()
    ok = 0
    for url in BAN_SOCK_URLS:
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
                method="GET"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                text = resp.read().decode("utf-8", errors="ignore")
            for line in text.splitlines():
                line = line.strip()
                # Lines can be  ip:port  or  ip  format
                if not line or line.startswith("#"):
                    continue
                ip_part = line.split(":")[0]
                # Basic IPv4 validation
                parts = ip_part.split(".")
                if len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                    new_ips.add(ip_part)
            ok += 1
        except Exception:
            pass  # Silently skip unreachable sources
    with _proxy_ban_lock:
        PROXY_BAN_IPS = new_ips
    print(f"[ProxyBan] Loaded {len(new_ips):,} proxy IPs from {ok}/{len(BAN_SOCK_URLS)} sources.")


def _proxy_ban_thread():
    """Background thread: fetch proxy list once, then refresh periodically."""
    _fetch_proxy_list()
    while True:
        time.sleep(_PROXY_FETCH_INTERVAL)
        _fetch_proxy_list()

# ============================================================
#  CONNECTION STATES
# ============================================================
ST_NEW              = 0
ST_WAIT_FIRST_PKT   = 1
ST_FORWARDING       = 2
ST_CLOSED           = 3

STATE_NAMES = {ST_NEW: "NEW", ST_WAIT_FIRST_PKT: "WAIT_PKT",
               ST_FORWARDING: "FWD", ST_CLOSED: "CLOSED"}

# ============================================================
#  GLOBAL TRACKERS (all in-memory, zero I/O)
# ============================================================

# Per-IP: last connect timestamp
ip_last_connect = {}            # ip -> float

# Per-IP: current active connection count
ip_conn_count = collections.defaultdict(int)  # ip -> int

# Per-IP: connect attempt counter for block_on_count
ip_attempt_count = {}           # ip -> (count, first_attempt_time)

# RAM-blocked IPs  (ip -> unblock_time or 0 for permanent)
ip_blocked_ram = {}

# Login rate tracking
login_timestamps = collections.deque()        # global login times
login_per_ip = collections.defaultdict(collections.deque)  # ip -> deque of times
login_burst_until = 0.0         # if >now, we are in burst-cooldown mode
login_queue = collections.deque()             # pending (conn_id, data, enqueue_time)

# Stats
stats = {
    "accepted": 0,
    "rejected_ban": 0,
    "rejected_proxy": 0,
    "rejected_throttle": 0,
    "rejected_maxconn": 0,
    "rejected_first_pkt": 0,
    "rejected_pps": 0,
    "rejected_size": 0,
    "rejected_login": 0,
    "forwarded_bytes": 0,
    "active": 0,
    "backend_connects": 0,
}

# ============================================================
#  CONNECTION OBJECT
# ============================================================

class Conn:
    """Lightweight per-connection state. No threads, no heavy objects."""
    __slots__ = (
        "cid", "client_sock", "backend_sock", "ip", "port",
        "state", "created", "last_activity",
        "pps_timestamps",
        "bytes_sent", "bytes_recv",
        "speed_sent_window", "speed_recv_window",
        "speed_sent_ts", "speed_recv_ts",
        "login_forwarded",
    )

    _counter = 0

    def __init__(self, client_sock, addr):
        Conn._counter += 1
        self.cid = Conn._counter
        self.client_sock = client_sock
        self.backend_sock = None
        self.ip = addr[0]
        self.port = addr[1]
        self.state = ST_NEW
        self.created = time.monotonic()
        self.last_activity = self.created
        self.pps_timestamps = collections.deque()
        self.bytes_sent = 0     # client → server
        self.bytes_recv = 0     # server → client
        self.speed_sent_window = 0
        self.speed_recv_window = 0
        self.speed_sent_ts = self.created
        self.speed_recv_ts = self.created
        self.login_forwarded = False  # has first packet been forwarded?


# ============================================================
#  PROXY ENGINE
# ============================================================

class AntiDDoSProxy:
    """
    Non-blocking select()-based TCP proxy with layered L7 protection.
    Single-threaded. All state in RAM. No file I/O on hot paths.
    """

    def __init__(self):
        self.server_sock = None
        self.connections = {}       # fileno -> Conn
        self.sock_to_conn = {}      # socket -> Conn  (for both client & backend)
        self.read_list = []         # sockets to monitor for read
        self.write_list = []        # (unused, we write immediately)
        self.last_stats = time.monotonic()
        self.last_cleanup = time.monotonic()

    # ----------------------------------------------------------
    #  STARTUP
    # ----------------------------------------------------------
    def start(self):
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.setblocking(False)
        self.server_sock.bind((HOST_FAKE, PORT_FAKE))
        self.server_sock.listen(128)
        self.read_list.append(self.server_sock)

        self._print_banner()
        self._main_loop()

    def _print_banner(self):
        print("=" * 60)
        print("  Anti-DDoS TCP Proxy v3.0 — Layer-7 Protection Engine")
        print("=" * 60)
        print(f"  Listening : {HOST_FAKE}:{PORT_FAKE}")
        print(f"  Backend   : {HOST_REAL}:{PORT_REAL}")
        print(f"  Max conn/IP: {MAX_CONN}")
        print(f"  Reconnect interval: {RECONNECT_INTV}s")
        print(f"  Lazy backend: {LAZY_BACKEND}")
        print(f"  PPS limits: {PPS_BEFORE} (pre) / {PPS_AFTER} (post)")
        print(f"  Login rate: {GLOBAL_LOGIN_RATE}/s  delay: {LOGIN_DELAY_MS}ms")
        print(f"  Login burst: {LOGIN_BURST_THRESH} in {LOGIN_BURST_WINDOW}s "
              f"→ cooldown {LOGIN_BURST_COOLDOWN}s")
        print("=" * 60)
        print()

    # ----------------------------------------------------------
    #  MAIN LOOP (select-based, non-blocking)
    # ----------------------------------------------------------
    def _main_loop(self):
        while True:
            now = time.monotonic()

            # Process login queue (delayed forwarding)
            self._process_login_queue(now)

            # Build read list
            rlist = [self.server_sock]
            for conn in list(self.connections.values()):
                if conn.state == ST_CLOSED:
                    continue
                if conn.client_sock:
                    rlist.append(conn.client_sock)
                if conn.backend_sock:
                    rlist.append(conn.backend_sock)

            try:
                readable, _, _ = select.select(rlist, [], [], SEL_TIMEOUT)
            except (ValueError, OSError):
                # Socket closed between build and select — will be cleaned up
                readable = []

            for sock in readable:
                if sock is self.server_sock:
                    self._accept_new(now)
                elif sock in self.sock_to_conn:
                    conn = self.sock_to_conn[sock]
                    if sock is conn.client_sock:
                        self._on_client_data(conn, now)
                    elif sock is conn.backend_sock:
                        self._on_backend_data(conn, now)

            # Periodic tasks (cheap, ~every second)
            if now - self.last_cleanup > 1.0:
                self._periodic_cleanup(now)
                self.last_cleanup = now

            if STATS_INTERVAL and now - self.last_stats > STATS_INTERVAL:
                self._print_stats(now)
                self.last_stats = now

    # ----------------------------------------------------------
    #  ACCEPT NEW CONNECTION — all early-drop logic here
    # ----------------------------------------------------------
    def _accept_new(self, now):
        try:
            client_sock, addr = self.server_sock.accept()
        except (BlockingIOError, OSError):
            return

        ip = addr[0]

        # --- Layer 1: IP ban (static list + RAM block) ---
        if ip in BANNED_IPS or ip in ip_blocked_ram:
            unblock = ip_blocked_ram.get(ip, 0)
            if unblock and now > unblock:
                del ip_blocked_ram[ip]
            else:
                stats["rejected_ban"] += 1
                self._close_sock_immediate(client_sock)
                return

        # --- Layer 1b: Proxy/VPN blacklist ---
        if PROXY_BAN_IPS and ip in PROXY_BAN_IPS:
            stats["rejected_proxy"] += 1
            if VERBOSE:
                print(f"[ProxyBan] Blocked proxy IP: {ip}")
            self._close_sock_immediate(client_sock)
            return

        # --- Layer 2: Attempt counter (block_on_count) ---
        cnt, first_t = ip_attempt_count.get(ip, (0, now))
        if now - first_t > RESET_ON_TIME:
            cnt, first_t = 0, now
        cnt += 1
        ip_attempt_count[ip] = (cnt, first_t)
        if cnt > BLOCK_ON_COUNT:
            stats["rejected_ban"] += 1
            ip_blocked_ram[ip] = now + BLOCK_TIME if BLOCK_TIME else 0
            self._close_sock_immediate(client_sock)
            return

        # --- Layer 3: Reconnect throttle ---
        last = ip_last_connect.get(ip, 0)
        if RECONNECT_INTV and (now - last) < RECONNECT_INTV:
            stats["rejected_throttle"] += 1
            self._close_sock_immediate(client_sock)
            return
        ip_last_connect[ip] = now

        # --- Layer 4: Per-IP connection limit ---
        if ip_conn_count[ip] >= MAX_CONN:
            stats["rejected_maxconn"] += 1
            self._close_sock_immediate(client_sock)
            return

        # --- Accepted: create Conn ---
        client_sock.setblocking(False)
        client_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        conn = Conn(client_sock, addr)
        conn.state = ST_WAIT_FIRST_PKT
        ip_conn_count[ip] += 1

        self.connections[conn.cid] = conn
        self.sock_to_conn[client_sock] = conn

        stats["accepted"] += 1
        stats["active"] = len(self.connections)

        if VERBOSE:
            print(f"[+] #{conn.cid} {ip}:{addr[1]} accepted (conn #{ip_conn_count[ip]})")

    # ----------------------------------------------------------
    #  CLIENT DATA — state machine + all packet checks
    # ----------------------------------------------------------
    def _on_client_data(self, conn, now):
        try:
            data = conn.client_sock.recv(65536)
        except (BlockingIOError, ConnectionResetError, OSError):
            data = b""

        if not data:
            self._close_conn(conn, "client_disconnect")
            return

        conn.last_activity = now
        data_len = len(data)

        # --- State: WAIT_FIRST_PACKET ---
        if conn.state == ST_WAIT_FIRST_PKT:
            # Packet size validation (before forwarding)
            if data_len < FIRST_PKT_MIN or data_len > FIRST_PKT_MAX:
                stats["rejected_first_pkt"] += 1
                self._close_conn(conn, "bad_first_pkt_size")
                return

            # PPS check (pre-forward limit)
            if not self._check_pps(conn, now, PPS_BEFORE):
                stats["rejected_pps"] += 1
                self._close_conn(conn, "pps_pre")
                return

            # --- LOGIN FLOOD PROTECTION ---
            # Check per-IP login rate
            ip_logins = login_per_ip[conn.ip]
            # Purge old entries
            cutoff = now - LOGIN_PER_IP_WINDOW
            while ip_logins and ip_logins[0] < cutoff:
                ip_logins.popleft()
            if len(ip_logins) >= LOGIN_PER_IP_MAX:
                stats["rejected_login"] += 1
                self._close_conn(conn, "login_per_ip")
                return
            ip_logins.append(now)

            # Check global login rate
            effective_rate = GLOBAL_LOGIN_RATE
            if login_burst_until and now < login_burst_until:
                effective_rate = LOGIN_BURST_REDUCED

            # Purge old global timestamps
            cutoff_global = now - 1.0
            while login_timestamps and login_timestamps[0] < cutoff_global:
                login_timestamps.popleft()

            if len(login_timestamps) >= effective_rate:
                # Queue the login packet instead of dropping immediately
                if len(login_queue) < LOGIN_QUEUE_MAX:
                    login_queue.append((conn.cid, data, now))
                    return  # will be processed later
                else:
                    stats["rejected_login"] += 1
                    self._close_conn(conn, "login_queue_full")
                    return

            login_timestamps.append(now)

            # Burst detection
            self._detect_login_burst(now)

            # Apply login delay via queue
            if LOGIN_DELAY_MS > 0:
                login_queue.append((conn.cid, data, now))
                return
            else:
                # Forward immediately
                self._forward_first_packet(conn, data, now)
            return

        # --- State: FORWARDING ---
        if conn.state == ST_FORWARDING:
            # Packet size limit (after forwarding)
            if MAX_PKT_AFTER and data_len > MAX_PKT_AFTER:
                stats["rejected_size"] += 1
                self._close_conn(conn, "pkt_size_post")
                return

            # PPS check (post-forward limit)
            if not self._check_pps(conn, now, PPS_AFTER):
                stats["rejected_pps"] += 1
                self._close_conn(conn, "pps_post")
                return

            # Bandwidth limit (client → server)
            if not self._check_speed_send(conn, data_len, now):
                self._close_conn(conn, "speed_limit")
                return

            # Max data limit
            conn.bytes_sent += data_len
            if MAX_DATA_USER and conn.bytes_sent > MAX_DATA_USER:
                self._close_conn(conn, "max_data")
                return

            # Forward to backend
            self._send_to_backend(conn, data)

    # ----------------------------------------------------------
    #  FIRST PACKET FORWARDING (lazy backend connect)
    # ----------------------------------------------------------
    def _forward_first_packet(self, conn, data, now):
        """Establish backend connection and forward first packet."""
        if conn.state == ST_CLOSED:
            return

        # Lazy backend: connect NOW (only after validated first packet)
        backend = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        backend.setblocking(False)
        backend.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            backend.connect_ex((HOST_REAL, PORT_REAL))
        except OSError:
            self._close_conn(conn, "backend_connect_fail")
            backend.close()
            return

        conn.backend_sock = backend
        conn.state = ST_FORWARDING
        conn.login_forwarded = True
        self.sock_to_conn[backend] = conn

        stats["backend_connects"] += 1
        conn.bytes_sent += len(data)

        # Queue data to backend (non-blocking, may need retry)
        self._send_to_backend(conn, data)

        if VERBOSE:
            print(f"[>] #{conn.cid} {conn.ip} → FORWARDING (first {len(data)}B)")

    # ----------------------------------------------------------
    #  BACKEND DATA → CLIENT
    # ----------------------------------------------------------
    def _on_backend_data(self, conn, now):
        try:
            data = conn.backend_sock.recv(65536)
        except (BlockingIOError, ConnectionResetError, OSError):
            data = b""

        if not data:
            self._close_conn(conn, "backend_disconnect")
            return

        conn.last_activity = now
        data_len = len(data)

        # Bandwidth limit (server → client)
        if not self._check_speed_recv(conn, data_len, now):
            self._close_conn(conn, "speed_limit_srv")
            return

        conn.bytes_recv += data_len
        stats["forwarded_bytes"] += data_len

        try:
            conn.client_sock.sendall(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            self._close_conn(conn, "client_send_fail")

    # ----------------------------------------------------------
    #  PPS CHECK
    # ----------------------------------------------------------
    def _check_pps(self, conn, now, limit):
        """Return True if within PPS limit, False to reject."""
        q = conn.pps_timestamps
        q.append(now)
        cutoff = now - PPS_WINDOW
        while q and q[0] < cutoff:
            q.popleft()
        return len(q) <= limit

    # ----------------------------------------------------------
    #  SPEED LIMITERS
    # ----------------------------------------------------------
    def _check_speed_send(self, conn, nbytes, now):
        elapsed = now - conn.speed_sent_ts
        if elapsed >= 1.0:
            conn.speed_sent_window = 0
            conn.speed_sent_ts = now
        conn.speed_sent_window += nbytes
        return conn.speed_sent_window <= MAX_SPEED_USER

    def _check_speed_recv(self, conn, nbytes, now):
        elapsed = now - conn.speed_recv_ts
        if elapsed >= 1.0:
            conn.speed_recv_window = 0
            conn.speed_recv_ts = now
        conn.speed_recv_window += nbytes
        return conn.speed_recv_window <= MAX_SPEED_SRV

    # ----------------------------------------------------------
    #  SEND TO BACKEND (non-blocking safe)
    # ----------------------------------------------------------
    def _send_to_backend(self, conn, data):
        if not conn.backend_sock:
            self._close_conn(conn, "no_backend")
            return
        try:
            conn.backend_sock.sendall(data)
            stats["forwarded_bytes"] += len(data)
        except (BrokenPipeError, ConnectionResetError, BlockingIOError, OSError):
            self._close_conn(conn, "backend_send_fail")

    # ----------------------------------------------------------
    #  LOGIN QUEUE PROCESSOR
    # ----------------------------------------------------------
    def _process_login_queue(self, now):
        """Process queued login packets after configured delay."""
        global login_burst_until

        delay_sec = LOGIN_DELAY_MS / 1000.0
        processed = 0
        max_per_tick = max(1, int(GLOBAL_LOGIN_RATE * SEL_TIMEOUT * 2))

        while login_queue and processed < max_per_tick:
            cid, data, enqueue_time = login_queue[0]

            # Wait for delay
            if now - enqueue_time < delay_sec:
                break

            login_queue.popleft()
            processed += 1

            # Check global rate again at dequeue time
            effective_rate = GLOBAL_LOGIN_RATE
            if login_burst_until and now < login_burst_until:
                effective_rate = LOGIN_BURST_REDUCED

            cutoff = now - 1.0
            while login_timestamps and login_timestamps[0] < cutoff:
                login_timestamps.popleft()

            if len(login_timestamps) >= effective_rate:
                # Over rate at dequeue time — drop
                conn = self.connections.get(cid)
                if conn and conn.state != ST_CLOSED:
                    stats["rejected_login"] += 1
                    self._close_conn(conn, "login_rate_dequeue")
                continue

            login_timestamps.append(now)

            conn = self.connections.get(cid)
            if conn and conn.state == ST_WAIT_FIRST_PKT:
                self._forward_first_packet(conn, data, now)
            # If conn already closed/gone, silently discard

    def _detect_login_burst(self, now):
        """Detect abnormal login bursts and activate cooldown."""
        global login_burst_until
        if login_burst_until and now < login_burst_until:
            return  # already in cooldown

        cutoff = now - LOGIN_BURST_WINDOW
        count = 0
        for ts in reversed(login_timestamps):
            if ts < cutoff:
                break
            count += 1

        if count >= LOGIN_BURST_THRESH:
            login_burst_until = now + LOGIN_BURST_COOLDOWN
            print(f"[!] LOGIN BURST detected: {count} logins in {LOGIN_BURST_WINDOW}s "
                  f"→ cooldown {LOGIN_BURST_COOLDOWN}s (rate → {LOGIN_BURST_REDUCED}/s)")

    # ----------------------------------------------------------
    #  CLEANUP & TIMEOUT
    # ----------------------------------------------------------
    def _periodic_cleanup(self, now):
        """Run every ~1s: check timeouts, prune expired blocks, etc."""
        to_close = []
        for cid, conn in self.connections.items():
            if conn.state == ST_CLOSED:
                to_close.append(cid)
                continue

            # First-packet timeout
            if conn.state == ST_WAIT_FIRST_PKT:
                if now - conn.created > FIRST_PKT_TMO:
                    stats["rejected_first_pkt"] += 1
                    self._close_conn(conn, "first_pkt_timeout")
                    to_close.append(cid)
                    continue

            # General inactivity timeout
            if now - conn.last_activity > TIMEOUT_CONN:
                self._close_conn(conn, "timeout")
                to_close.append(cid)
                continue

        for cid in to_close:
            self.connections.pop(cid, None)

        stats["active"] = len(self.connections)

        # Prune stale entries from ip_last_connect (older than 60s)
        stale_cutoff = now - max(60, RESET_ON_TIME)
        stale_ips = [ip for ip, t in ip_last_connect.items() if now - t > stale_cutoff]
        for ip in stale_ips:
            ip_last_connect.pop(ip, None)

        # Prune attempt counters
        stale_attempts = [ip for ip, (c, t) in ip_attempt_count.items()
                          if now - t > RESET_ON_TIME]
        for ip in stale_attempts:
            ip_attempt_count.pop(ip, None)

        # Prune expired time-based blocks
        expired = [ip for ip, t in ip_blocked_ram.items() if t and now > t]
        for ip in expired:
            ip_blocked_ram.pop(ip, None)

        # Prune per-IP login trackers (inactive >120s)
        stale_login = [ip for ip, dq in login_per_ip.items()
                       if not dq or (now - dq[-1]) > 120]
        for ip in stale_login:
            login_per_ip.pop(ip, None)

        # Prune login_queue — drop entries that have been waiting too long
        max_wait = max(5.0, LOGIN_DELAY_MS / 1000.0 * 10)
        while login_queue and (now - login_queue[0][2]) > max_wait:
            cid, _, _ = login_queue.popleft()
            conn = self.connections.get(cid)
            if conn and conn.state != ST_CLOSED:
                self._close_conn(conn, "login_queue_expired")

    # ----------------------------------------------------------
    #  CLOSE CONNECTION
    # ----------------------------------------------------------
    def _close_conn(self, conn, reason=""):
        if conn.state == ST_CLOSED:
            return
        conn.state = ST_CLOSED

        if VERBOSE and reason:
            print(f"[-] #{conn.cid} {conn.ip} closed: {reason}")

        if conn.client_sock:
            self.sock_to_conn.pop(conn.client_sock, None)
            self._close_sock_immediate(conn.client_sock)
            conn.client_sock = None

        if conn.backend_sock:
            self.sock_to_conn.pop(conn.backend_sock, None)
            self._close_sock_immediate(conn.backend_sock)
            conn.backend_sock = None

        ip_conn_count[conn.ip] = max(0, ip_conn_count[conn.ip] - 1)
        if ip_conn_count[conn.ip] == 0:
            ip_conn_count.pop(conn.ip, None)

    @staticmethod
    def _close_sock_immediate(sock):
        """Close socket immediately without lingering — CPU safe."""
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                            b'\x01\x00\x00\x00\x00\x00\x00\x00')  # linger=0
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass

    # ----------------------------------------------------------
    #  STATS
    # ----------------------------------------------------------
    def _print_stats(self, now):
        active = len([c for c in self.connections.values() if c.state != ST_CLOSED])
        blocked = len(ip_blocked_ram)
        with _proxy_ban_lock:
            proxy_list_size = len(PROXY_BAN_IPS)
        queue = len(login_queue)
        burst = "YES" if login_burst_until and now < login_burst_until else "no"
        fwd_mb = stats["forwarded_bytes"] / (1024 * 1024)

        print(f"[STATS] active={active} blocked={blocked} proxy_db={proxy_list_size:,} "
              f"accepted={stats['accepted']} "
              f"rej_ban={stats['rejected_ban']} "
              f"rej_proxy={stats['rejected_proxy']} "
              f"rej_throttle={stats['rejected_throttle']} "
              f"rej_maxconn={stats['rejected_maxconn']} "
              f"rej_pkt={stats['rejected_first_pkt']} "
              f"rej_pps={stats['rejected_pps']} "
              f"rej_size={stats['rejected_size']} "
              f"rej_login={stats['rejected_login']} "
              f"backends={stats['backend_connects']} "
              f"fwd={fwd_mb:.1f}MB "
              f"login_q={queue} burst={burst}")


# ============================================================
#  WINDOWS CONSOLE SETUP
# ============================================================
def setup_console():
    """Enable ANSI and set console title on Windows."""
    try:
        ctypes.windll.kernel32.SetConsoleTitleW("Anti-DDoS Proxy v3.0")
    except Exception:
        pass
    os.system("")  # Enable ANSI on Windows 10+


# ============================================================
#  ENTRY POINT
# ============================================================
if __name__ == "__main__":
    setup_console()
    print(f"Anti-DDoS Proxy v3.0 starting...")
    print(f"Config loaded from: {os.path.join(_base, 'config.py')}")
    print()

    # Start proxy ban list downloader in background (daemon = auto-exit with main)
    if BAN_SOCK_URLS:
        t = threading.Thread(target=_proxy_ban_thread, daemon=True, name="ProxyBanLoader")
        t.start()
        print(f"[ProxyBan] Background loader started ({len(BAN_SOCK_URLS)} sources).")
    else:
        print("[ProxyBan] No ban_sock URLs configured. Proxy blocking disabled.")
    print()

    proxy = AntiDDoSProxy()
    try:
        proxy.start()
    except KeyboardInterrupt:
        print("\n[!] Shutting down...")
    except Exception as e:
        print(f"\n[FATAL] {e}")
        import traceback
        traceback.print_exc()
        input("Press Enter to exit...")
