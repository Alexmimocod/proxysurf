# -*- coding: utf-8 -*-
"""
AntiBrowser Engine — упрощённый антидетект-браузер на базе проверенного
antidetect_v3 (STAND_PC/zavod_mimo/antidetect.py, эталон завода).

Запускается из панели управления (browser_app.py) как subprocess:
    python anti_engine.py --profile <имя> [--label <метка прокси>]

Особенности (по урокам проекта):
- UA 145 = мажор реально установленного Chromium (§21.4)
- ПОЛНЫЙ фингерпринт персистится в profile.json при каждом запуске (§57)
- IIFE-обёртка инъекции (§21.4) — иначе инъекция молча не исполняется
- WebRtcHideLocalIpsWithMdns НЕ отключаем (§52.3) — mDNS-маска работает
- timezone/langs из фингерпринта профиля (по умолчанию America/New_York, en-US)
"""
import os, sys, json, random, time, argparse, select, socket, socketserver, threading, subprocess, re

# stdout в UTF-8 — иначе GUI получает кракозябры (Windows console = cp1251/cp866)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(APP_DIR, "profiles")
HOME_PAGE = os.path.join(APP_DIR, "assets", "home.html")

# Мажор версии должен совпадать с установленным Chromium (§21.4).
# Если на ПК есть настоящий Chrome/Edge — используем ЕГО (у Chromium Playwright
# НЕТ проприетарных кодеков H.264/AAC: видео грузится мучительно, звука нет).
# Версии ниже определяются автоматически из бинарника, UA подгоняется под неё.
CHROME_MAJOR = "145"
CHROME_FULL = "145.0.7632.6"


def find_channel():
    """Настоящий браузер с кодеками вместо Chromium Playwright.
    Chrome/Edge -> channel, Yandex/Opera/Brave/Vivaldi -> их exe-файл. -> (channel|"exe", path) или (None, None)."""
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    lad = os.environ.get("LOCALAPPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Local"))
    cands = [
        ("chrome", os.path.join(pf, r"Google\Chrome\Application\chrome.exe")),
        ("chrome", os.path.join(pf86, r"Google\Chrome\Application\chrome.exe")),
        ("chrome", os.path.join(lad, r"Google\Chrome\Application\chrome.exe")),
        ("msedge", os.path.join(pf86, r"Microsoft\Edge\Application\msedge.exe")),
        ("msedge", os.path.join(pf, r"Microsoft\Edge\Application\msedge.exe")),
        ("exe", os.path.join(lad, r"Yandex\YandexBrowser\Application\browser.exe")),
        ("exe", os.path.join(pf, r"Yandex\YandexBrowser\Application\browser.exe")),
        ("exe", os.path.join(pf86, r"Yandex\YandexBrowser\Application\browser.exe")),
        ("exe", os.path.join(lad, r"Programs\Opera\opera.exe")),
        ("exe", os.path.join(pf, r"Opera\opera.exe")),
        ("exe", os.path.join(pf, r"BraveSoftware\Brave-Browser\Application\brave.exe")),
        ("exe", os.path.join(lad, r"BraveSoftware\Brave-Browser\Application\brave.exe")),
        ("exe", os.path.join(lad, r"Vivaldi\Application\vivaldi.exe")),
        ("exe", os.path.join(pf, r"Vivaldi\Application\vivaldi.exe")),
    ]
    for ch, path in cands:
        if os.path.exists(path):
            return ch, path
    return None, None


def exe_version(exe):
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True,
                             timeout=15, encoding="utf-8", errors="replace")
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", (out.stdout or "") + (out.stderr or ""))
        return m.group(1) if m else None
    except Exception:
        return None

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
]
WEBGL_VENDORS = ["Google Inc. (NVIDIA)", "Google Inc. (AMD)", "Google Inc. (Intel)", "Google Inc."]
WEBGL_RENDERERS = [
    "ANGLE (NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)",
    "ANGLE (NVIDIA GeForce GTX 1660 SUPER Direct3D11 vs_5_0 ps_5_0)",
    "ANGLE (AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0)",
    "ANGLE (Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0)",
    "ANGLE (NVIDIA GeForce RTX 4070 Direct3D11 vs_5_0 ps_5_0)",
    "ANGLE (AMD Radeon RX 6700 XT Direct3D11 vs_5_0 ps_5_0)",
    "ANGLE (NVIDIA GeForce RTX 4060 Direct3D11 vs_5_0 ps_5_0)",
    "ANGLE (Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0)",
]
LANGUAGES = [["en-US", "en"], ["en-GB", "en"], ["en-US", "en", "fr"]]
SCREENS = [(1920, 1080), (2560, 1440), (1366, 768), (1536, 864), (1440, 900), (1600, 900)]
TIMEZONES = ["America/New_York", "America/Chicago", "America/Phoenix", "America/Detroit"]


def log(msg):
    print(msg, flush=True)


def gen_fingerprint():
    w, h = random.choice(SCREENS)
    langs = random.choice(LANGUAGES)
    return {
        "user_agent": random.choice(USER_AGENTS),
        "platform": "Win32",
        "hardware_concurrency": random.choice([4, 6, 8, 12, 16]),
        "device_memory": random.choice([4, 8, 16]),
        "max_touch_points": 0,
        "webgl_vendor": random.choice(WEBGL_VENDORS),
        "webgl_renderer": random.choice(WEBGL_RENDERERS),
        "languages": langs,
        "language": langs[0],
        "screen_width": w,
        "screen_height": h,
        "outer_width": w + random.randint(0, 40),
        "outer_height": h + random.randint(85, 150),
        "color_depth": random.choice([24, 32]),
        "pixel_ratio": 1,
        "timezone_id": random.choice(TIMEZONES),
        "canvas_noise_seed": random.randint(1, 2**31 - 1),
        "audio_noise_seed": random.uniform(0.00001, 0.0001),
        "do_not_track": random.choice([None, "1"]),
    }


def profile_path(name):
    return os.path.join(PROFILES_DIR, name, "profile.json")


def load_or_create_profile(name):
    os.makedirs(os.path.join(PROFILES_DIR, name), exist_ok=True)
    p = profile_path(name)
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            prof = json.load(f)
        fp = prof.get("fingerprint") or {}
        if "canvas_noise_seed" not in fp:
            # профиль создан панелью/битый — фингерпринт генерируем и сохраняем ПОЛНОСТЬЮ (§57)
            prof["fingerprint"] = gen_fingerprint()
    else:
        prof = {"name": name, "fingerprint": gen_fingerprint(),
                "proxy": None, "created_at": time.time()}
    prof["last_used"] = time.time()
    # tz_override: таймзона, подогнанная под гео прокси (ставит панель при привязке прокси)
    tzo = prof.get("tz_override")
    if tzo and isinstance(prof.get("fingerprint"), dict):
        prof["fingerprint"]["timezone_id"] = tzo
    with open(p, "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=2, ensure_ascii=False)
    return prof


def build_injection(fp):
    dnt = ("'" + fp["do_not_track"] + "'") if fp["do_not_track"] else "null"
    ver = fp.get("ua_major", CHROME_MAJOR)
    full = fp.get("ua_full", CHROME_FULL)
    return """
    () => {
        Object.defineProperty(navigator, 'webdriver', {get: () => undefined, configurable: true});
        try { delete navigator.__proto__.webdriver; } catch(e) {}
        Object.defineProperty(navigator, 'userAgentData', {get: () => ({
            brands: [{brand: 'Chromium', version: '""" + ver + """'}, {brand: 'Not=A?Brand', version: '24'}, {brand: 'Google Chrome', version: '""" + ver + """'}],
            mobile: false, platform: 'Windows',
            getHighEntropyValues: function(hints) {
                return Promise.resolve({
                    architecture: 'x86', bitness: '64',
                    brands: [{brand: 'Chromium', version: '""" + ver + """'}, {brand: 'Not=A?Brand', version: '24'}, {brand: 'Google Chrome', version: '""" + ver + """'}],
                    fullVersionList: [{brand: 'Chromium', version: '""" + full + """'}, {brand: 'Not=A?Brand', version: '24.0.0.0'}, {brand: 'Google Chrome', version: '""" + full + """'}],
                    fullVersion: '""" + full + """', mobile: false, model: '',
                    platform: 'Windows', platformVersion: '15.0.0',
                    uaFullVersion: '""" + full + """', wow64: false});
            }}), configurable: true});
        Object.defineProperty(navigator, 'platform', {get: () => '""" + fp["platform"] + """', configurable: true});
        Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => """ + str(fp["hardware_concurrency"]) + """, configurable: true});
        Object.defineProperty(navigator, 'deviceMemory', {get: () => """ + str(fp["device_memory"]) + """, configurable: true});
        Object.defineProperty(navigator, 'maxTouchPoints', {get: () => """ + str(fp["max_touch_points"]) + """, configurable: true});
        Object.defineProperty(navigator, 'languages', {get: () => """ + json.dumps(fp["languages"]) + """, configurable: true});
        Object.defineProperty(navigator, 'language', {get: () => '""" + fp["language"] + """', configurable: true});
        Object.defineProperty(screen, 'colorDepth', {get: () => """ + str(fp["color_depth"]) + """, configurable: true});
        Object.defineProperty(screen, 'pixelDepth', {get: () => """ + str(fp["color_depth"]) + """, configurable: true});
        Object.defineProperty(navigator, 'doNotTrack', {get: () => """ + dnt + """, configurable: true});
        Object.defineProperty(window, 'outerWidth', {get: () => """ + str(fp["outer_width"]) + """, configurable: true});
        Object.defineProperty(window, 'outerHeight', {get: () => """ + str(fp["outer_height"]) + """, configurable: true});

        if (!window.chrome) window.chrome = {};
        window.chrome.runtime = {connect: function(){}, sendMessage: function(){}, id: undefined};
        window.chrome.loadTimes = function(){return {}};
        window.chrome.csi = function(){return {}};
        window.chrome.app = {isInstalled: false, getDetails: function(){return null}, getIsInstalled: function(){return false}};

        var webglVendor = '""" + fp["webgl_vendor"] + """';
        var webglRenderer = '""" + fp["webgl_renderer"] + """';
        var origGetParam = WebGLRenderingContext.prototype.getParameter;
        WebGLRenderingContext.prototype.getParameter = function(param) {
            if (param === 0x9245) return webglVendor;
            if (param === 0x9246) return webglRenderer;
            return origGetParam.apply(this, arguments);
        };
        if (typeof WebGL2RenderingContext !== 'undefined') {
            var origGetParam2 = WebGL2RenderingContext.prototype.getParameter;
            WebGL2RenderingContext.prototype.getParameter = function(param) {
                if (param === 0x9245) return webglVendor;
                if (param === 0x9246) return webglRenderer;
                return origGetParam2.apply(this, arguments);
            };
        }

        var canvasSeed = """ + str(fp["canvas_noise_seed"]) + """;
        function mulberry32(a) { return function(){a|=0;a=a+0x6D2B79F5|0;var t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}; }
        var rng = mulberry32(canvasSeed);
        var origToDataURL = HTMLCanvasElement.prototype.toDataURL;
        HTMLCanvasElement.prototype.toDataURL = function(type) {
            var ctx = this.getContext('2d');
            if (ctx) {
                var img = ctx.getImageData(0,0,this.width,this.height);
                var d = img.data;
                for (var i=0;i<d.length;i+=4) { if(rng()<0.1){var n=Math.floor((rng()-0.5)*4);d[i]=Math.max(0,Math.min(255,d[i]+n));d[i+1]=Math.max(0,Math.min(255,d[i+1]+n));d[i+2]=Math.max(0,Math.min(255,d[i+2]+n));} }
                ctx.putImageData(img,0,0);
            }
            return origToDataURL.apply(this, arguments);
        };

        Object.defineProperty(navigator, 'plugins', {
            get: function() {
                var p = [{name:'Chrome PDF Plugin',filename:'internal-pdf-viewer',description:'PDF',length:1},{name:'Chrome PDF Viewer',filename:'mhjfbmdgcfjbbpaeojofohoefgiehjai',description:'',length:1},{name:'Native Client',filename:'internal-nacl-plugin',description:'',length:2}];
                p.item = function(i){return p[i]||null}; p.namedItem = function(n){return p.find(function(x){return x.name===n})||null}; p.refresh=function(){};
                return p;
            }, configurable: true
        });

        try {
            delete window.cdc_adoQpoasnfa76pfcZLmcfl_Array;
            delete window.cdc_adoQpoasnfa76pfcZLmcfl_Promise;
            delete window.cdc_adoQpoasnfa76pfcZLmcfl_Symbol;
        } catch(e) {}
    }
    """


def start_socks_bridge(host, port, user, pw):
    """HTTP CONNECT -> SOCKS5(auth) bridge (код эталона socks_http_bridge*.py).
    Chromium/Playwright не умеет socks5 с авторизацией напрямую — сидим на
    http://127.0.0.1:<port> и пересылаем в socks5 с логином/паролем.
    Возвращает локальный порт."""
    import struct
    up = (host, int(port))
    ub = user.encode() if isinstance(user, str) else user
    pb = pw.encode() if isinstance(pw, str) else (pw or b"")

    def socks5_to(h, p):
        s = socket.create_connection(up, timeout=20)
        s.sendall(b"\x05\x02\x00\x02")
        s.recv(2)
        s.sendall(bytes([1, len(ub)]) + ub + bytes([len(pb)]) + pb)
        s.recv(2)
        req = b"\x05\x01\x00\x03" + bytes([len(h)]) + h.encode() + struct.pack("!H", p)
        s.sendall(req)
        s.recv(16)
        return s

    class _T(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = self.request.recv(4096)
                    if not chunk:
                        return
                    data += chunk
                first = data.split(b"\r\n")[0].decode(errors="replace")
                if not first.startswith("CONNECT"):
                    self.request.sendall(b"HTTP/1.1 405 Method Not Allowed\r\n\r\n")
                    return
                hostport = first.split()[1]
                h, p = hostport.rsplit(":", 1)
                try:
                    upstream = socks5_to(h, int(p))
                except Exception:
                    self.request.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                    return
                self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                pair = [self.request, upstream]
                while True:
                    r, _, x = select.select(pair, [], pair, 300)  # 5 мин простоя — не рвём (видео!)
                    if x or not r:
                        break
                    for s in r:
                        d = s.recv(65536)
                        if not d:
                            raise StopIteration
                        (upstream if s is self.request else self.request).sendall(d)
            except StopIteration:
                pass
            except Exception:
                pass
            finally:
                try:
                    self.request.close()
                except Exception:
                    pass

    class _S(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    srv = _S(("127.0.0.1", 0), _T)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def _persist_fp(profile_name, fp):
    p = profile_path(profile_name)
    try:
        with open(p, "r", encoding="utf-8") as f:
            prof = json.load(f)
    except Exception:
        prof = {"name": profile_name}
    prof["fingerprint"] = fp
    with open(p, "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=2, ensure_ascii=False)


_bridges = []  # держим ссылки, чтобы мосты жили до конца процесса


def real_screen_size():
    """Реальное разрешение основного монитора Windows (ш x в) или (0, 0)."""
    try:
        import ctypes
        u = ctypes.windll.user32
        return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
    except Exception:
        return 0, 0


def launch_context(profile_name):
    """Единый путь запуска (его же использует main и тесты): профиль -> (pw, ctx, fp, proxy)."""
    prof = load_or_create_profile(profile_name)
    fp = prof["fingerprint"]
    proxy = prof.get("proxy")

    from playwright.sync_api import sync_playwright

    launch_args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-features=IsolateOrigins,site-per-process",
        "--disable-infobars", "--no-first-run", "--no-default-browser-check",
        "--disable-background-networking", "--disable-sync",
        "--disable-translate", "--disable-default-apps",
        "--autoplay-policy=no-user-gesture-required",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    ]

    # настоящий Chrome/Edge (полные кодеки H.264/AAC) вместо Chromium Playwright;
    # UA и sec-ch-ua подгоняем под реальную версию бинарника (§21.4)
    channel, exe = find_channel()
    ver = exe_version(exe) if exe else None
    if ver:
        major = ver.split(".")[0]
        full = ver
        ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/%s.0.0.0 Safari/537.36" % major)
    else:
        major = fp.get("ua_major", CHROME_MAJOR)
        full = fp.get("ua_full", CHROME_FULL)
        ua = fp.get("user_agent") or ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                      "(KHTML, like Gecko) Chrome/%s.0.0.0 Safari/537.36" % major)

    fp = dict(fp)
    fp["user_agent"] = ua
    fp["ua_major"] = major
    fp["ua_full"] = full
    # персистим согласованный UA (§57: стабильность между запусками)
    _persist_fp(profile_name, fp)

    # ОКНО НЕ ДОЛЖНО ВЫЛЕЗАТЬ ЗА РЕАЛЬНЫЙ ЭКРАН: иначе правые части страниц/модалок
    # (например, окно ввода пароля) уходят за край монитора и не видны.
    rw, rh = real_screen_size()
    vw, vh = fp["screen_width"], fp["screen_height"]
    if rw and rh:
        vw = min(vw, rw - 20)
        vh = min(vh, rh - 130)   # запас на панель окна + панель задач
        vw = max(vw, min(800, rw))
        vh = max(vh, min(500, rh))

    # без виртуального viewport: иначе полноэкранный режим видео (Fullscreen API)
    # не может развернуться на реальный экран (полосы слева/справа).
    # Размер окна задаём явно и держим в пределах монитора.
    launch_args.append("--window-size=%d,%d" % (vw, vh))

    kwargs = {
        "user_data_dir": os.path.join(PROFILES_DIR, profile_name),
        "headless": False,
        "args": launch_args,
        "user_agent": ua,
        "no_viewport": True,
        "ignore_default_args": ["--enable-automation"],
        "locale": fp["language"],
        "timezone_id": fp["timezone_id"],
        "permissions": [],
        "color_scheme": "light",
        "extra_http_headers": {
            "Accept-Language": ",".join("{}; q={}".format(l, round(1.0 - i * 0.1, 1))
                                        for i, l in enumerate(fp["languages"])),
            "sec-ch-ua": '"Chromium";v="%s", "Not=A?Brand";v="24", "Google Chrome";v="%s"' % (major, major),
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
        },
    }
    if channel == "exe" and exe:
        kwargs["executable_path"] = exe
    elif channel:
        kwargs["channel"] = channel

    if proxy and proxy.get("server"):
        server = proxy["server"]
        if not server.startswith(("http://", "https://", "socks5://", "socks4://")):
            server = "http://" + server
        user, passwd = proxy.get("username"), proxy.get("password")
        if server.startswith("socks5://") and user:
            # Chromium НЕ поддерживает socks5+auth -> локальный мост (эталон §bridge)
            hostport = server[len("socks5://"):]
            h, p = hostport.rsplit(":", 1)
            local_port = start_socks_bridge(h, p, user, passwd or "")
            _bridges.append(True)
            kwargs["proxy"] = {"server": "http://127.0.0.1:%d" % local_port}
        else:
            pc = {"server": server}
            if user:
                pc["username"] = user
            if passwd:
                pc["password"] = passwd
            kwargs["proxy"] = pc

    pw = sync_playwright().start()
    ctx = pw.chromium.launch_persistent_context(**kwargs)
    return pw, ctx, fp, proxy


RESUME_FILL_JS = r"""
(function () {
  try {
    var KEY = '__ps_resume_v1';
    function vidKey() {
      try {
        var h = location.hostname || '';
        var q = location.search || '';
        if (h.indexOf('youtube.com') >= 0 || h.indexOf('youtu.be') >= 0) {
          var m = q.match(/[?&]v=([A-Za-z0-9_-]{6,})/);
          if (m) return 'yt:' + m[1];
          if (location.pathname.indexOf('/shorts/') === 0) return 'yt:' + location.pathname.split('/')[2];
        }
        return 'u:' + location.origin + location.pathname + q;
      } catch (e) { return null; }
    }
    function loadMap() { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } }
    function saveMap(m) { try { localStorage.setItem(KEY, JSON.stringify(m)); } catch (e) {} }
    var curKey = null, lastSave = 0, pending = 0, seeked = false, fillStyle = null;
    setInterval(function () {
      try {
        var v = document.querySelector('video');
        var fs = document.fullscreenElement || document.webkitFullscreenElement || null;
        // без чёрных полей в полноэкранном режиме: видео заполняет экран (края обрезаются)
        if (fs && v) {
          if (!fillStyle) {
            fillStyle = document.createElement('style');
            fillStyle.id = '__ps_fill_video';
            fillStyle.textContent = 'video{width:100vw !important;height:100vh !important;left:0 !important;top:0 !important;position:fixed !important;object-fit:cover !important;}';
            (document.head || document.documentElement).appendChild(fillStyle);
          }
        } else if (fillStyle) {
          try { fillStyle.remove(); } catch (e) {}
          fillStyle = null;
        }
        if (!v) return;
        var k = vidKey();
        if (!k) return;
        // продолжить с места остановки
        if (k !== curKey) { curKey = k; seeked = false; pending = loadMap()[k] || 0; }
        var dur = (isFinite(v.duration) ? v.duration : 0);
        if (!seeked && pending > 5 && dur > 0 && v.readyState >= 1) {
          seeked = true;
          var t = Math.min(pending, Math.max(0, dur - 3));
          if (Math.abs(v.currentTime - t) > 4) { try { v.currentTime = t; } catch (e) {} }
        }
        var now = Date.now();
        if (now - lastSave > 2000 && v.currentTime > 3 && dur > 0) {
          lastSave = now;
          if (!v.ended && v.currentTime < dur - 3) {
            var m = loadMap(); m[k] = v.currentTime; saveMap(m);
          }
        }
      } catch (e) {}
    }, 1000);
  } catch (e) {}
})();
"""


AD_SKIP_JS = r"""
(function () {
  try {
    if ((location.hostname || '').indexOf('youtube') < 0) return;
    var SKIP_SEL = ['.ytp-ad-skip-button', '.ytp-ad-skip-button-modern', '.ytp-skip-ad-button',
                    '.ytp-ad-skip-button-modern button', '.ytp-ad-skip-button-slot button',
                    '.ytp-ad-skip-button-container button', '.ytp-ad-skip-button-container',
                    'button[class*="ytp-ad-skip"]', 'button[class*="ytp-skip"]',
                    'button[class*="skip-button"]', '[class*="ytp-ad-skip"] button'];
    var CLOSE_SEL = ['.ytp-ad-overlay-close-button', '.ytp-ad-overlay-close-container',
                     '.ytp-ad-overlay-slot .ytp-ad-overlay-close-button',
                     '.ytp-ad-image-overlay .ytp-ad-overlay-close-button'];
    var adPrevRate = null, adMutedByUs = false, adSince = 0;
    function visible(el) {
      try {
        if (!el || el.disabled) return false;
        var r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return false;
        var cs = window.getComputedStyle(el);
        if (!cs || cs.display === 'none' || cs.visibility === 'hidden') return false;
        var op = parseFloat(cs.opacity);
        if (!isNaN(op) && op < 0.05) return false;
        return true;
      } catch (e) { return false; }
    }
    function tryClick(el) {
      try { el.click(); return true; } catch (e) { return false; }
    }
    function clickSkip() {
      // 1) все известные селекторы, ВСЕ элементы, только реально видимые
      for (var i = 0; i < SKIP_SEL.length; i++) {
        var els;
        try { els = document.querySelectorAll(SKIP_SEL[i]); } catch (e) { continue; }
        for (var j = 0; j < els.length; j++) {
          if (visible(els[j]) && tryClick(els[j])) return true;
        }
      }
      // 2) текстовый поиск внутри плеера: «Пропустить…» / «Skip…»
      var player = document.querySelector('.html5-video-player');
      if (player) {
        var btns = player.querySelectorAll('button, [role="button"], .ytp-button');
        for (var k = 0; k < btns.length; k++) {
          var t = (btns[k].innerText || btns[k].textContent || '').trim().toLowerCase();
          if (!t || t.indexOf('navigation') >= 0) continue;
          if ((t.indexOf('пропустить') === 0 || t.indexOf('skip') === 0) && visible(btns[k])) {
            if (tryClick(btns[k])) return true;
          }
        }
      }
      return false;
    }
    function isAdClass() {
      return !!document.querySelector('.html5-video-player.ad-showing, .ytp-ad-player-overlay, .ytp-ad-player-overlay-layout');
    }
    setInterval(function () {
      try {
        if ((location.hostname || '').indexOf('youtube') < 0) return;
        // закрываем баннеры-оверлеи
        for (var i = 0; i < CLOSE_SEL.length; i++) {
          var cs = document.querySelectorAll(CLOSE_SEL[i]);
          for (var c = 0; c < cs.length; c++) { if (visible(cs[c])) tryClick(cs[c]); }
        }
        var clicked = clickSkip();
        var ad = isAdClass() || clicked;
        var v = document.querySelector('video');
        if (!ad) {
          adSince = 0;
          if (v && adPrevRate !== null) { try { v.playbackRate = adPrevRate; } catch (e) {} adPrevRate = null; }
          if (v && adMutedByUs) { try { v.muted = false; } catch (e) {} adMutedByUs = false; }
          return;
        }
        if (!adSince) adSince = Date.now();
        // если клик по «Пропустить» только что сделан — даём ему сработать,
        // перемотку/ускорение включаем, если реклама держится > 1.5 сек
        if (clicked && Date.now() - adSince < 1500) return;
        if (v) {
          try {
            if (adPrevRate === null) adPrevRate = v.playbackRate || 1;
            if (isFinite(v.duration) && v.duration > 0.5 && v.currentTime < v.duration - 0.3) {
              try { v.currentTime = v.duration; } catch (e) {}
            }
            if (v.playbackRate < 8) v.playbackRate = 16;
            if (!v.muted) { v.muted = true; adMutedByUs = true; }
          } catch (e) {}
        }
      } catch (e) {}
    }, 300);
  } catch (e) {}
})();
"""


def sync_fullscreen(ctx, pages, fs_state):
    """Если на странице включён fullscreen (видео), развернуть окно браузера
    через CDP (windowState=fullscreen); при выходе — вернуть прежний размер."""
    for p in pages:
        try:
            is_fs = bool(p.evaluate("!!document.fullscreenElement"))
        except Exception:
            continue
        st = fs_state.get(p)
        if st is None:
            if not is_fs:
                continue
            try:
                cdp = ctx.new_cdp_session(p)
                w = cdp.send("Browser.getWindowForTarget")
                st = {"cdp": cdp, "win": w["windowId"], "fs": False,
                      "prev": w.get("bounds", {})}
                fs_state[p] = st
            except Exception:
                continue
        if is_fs != st["fs"]:
            st["fs"] = is_fs
            try:
                if is_fs:
                    try:
                        st["prev"] = st["cdp"].send("Browser.getWindowForTarget").get("bounds", st["prev"])
                    except Exception:
                        pass
                    st["cdp"].send("Browser.setWindowBounds",
                                   {"windowId": st["win"], "bounds": {"windowState": "fullscreen"}})
                else:
                    st["cdp"].send("Browser.setWindowBounds",
                                   {"windowId": st["win"], "bounds": {"windowState": "normal"}})
                    prev = st["prev"] or {}
                    if prev.get("width") and prev.get("height"):
                        st["cdp"].send("Browser.setWindowBounds",
                                       {"windowId": st["win"], "bounds": {
                                           "left": prev.get("left", 10), "top": prev.get("top", 10),
                                           "width": prev["width"], "height": prev["height"],
                                           "windowState": "normal"}})
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    proxy = None
    try:
        with open(profile_path(args.profile), "r", encoding="utf-8") as f:
            proxy = (json.load(f).get("proxy") or {})
    except Exception:
        proxy = {}
    log("[*] Прокси: %s" % (proxy.get("label") or proxy.get("server") or "НЕТ (прямое соединение)"))

    pw, ctx, fp, _proxy = None, None, None, None
    try:
        pw, ctx, fp, _proxy = launch_context(args.profile)
    except Exception as e:
        msg = str(e)
        if "has been closed" in msg or "TargetClosedError" in msg or "exitCode=21" in msg:
            log("[!] Профиль '%s' уже занят другим браузером." % args.profile)
            log("[!] Закройте все окна AntiBrowser с этим профилем и запустите снова.")
        elif "Executable doesn't exist" in msg or "playwright install" in msg:
            log("[!] Не найден браузер для запуска (ни Chrome/Edge/Yandex, ни Chromium Playwright).")
            log("[!] Запустите установщик ProxySurf-PC-Setup.cmd ещё раз (он скачает Chromium)")
            log("[!] или установите Google Chrome / Microsoft Edge.")
        else:
            log("[!] Ошибка запуска: %s" % msg[:300])
        sys.exit(2)
    log("[*] Профиль: %s | UA: %s" % (args.profile, fp["user_agent"]))
    log("[*] Запуск браузера...")

    # init-скрипты на ВЕСЬ контекст (чтобы и новые вкладки получали антидетект
    # и продолжение видео с места остановки)
    ctx.add_init_script("(" + build_injection(fp) + ")();")
    ctx.add_init_script(RESUME_FILL_JS)
    ctx.add_init_script(AD_SKIP_JS)
    page = ctx.new_page()

    home = "file:///" + HOME_PAGE.replace("\\", "/") + "?profile=" + args.profile
    if args.label:
        home += "&label=" + args.label.replace(" ", "_")
    page.goto(home, timeout=30000)
    log("[+] Браузер открыт. Работайте в нём; когда закроете все вкладки — он завершится.")

    # Пока есть открытые вкладки — живём; все закрыты → выход.
    # Заодно следим за полноэкранным режимом страницы (видео YouTube):
    # Playwright сам окно не разворачивает — делаем это через CDP (windowState=fullscreen),
    # а при выходе из fullscreen возвращаем окно в обычное состояние.
    fs_state = {}
    empty = 0
    while True:
        time.sleep(0.4)
        try:
            pages = [p for p in ctx.pages if not p.is_closed()]
        except Exception:
            break
        sync_fullscreen(ctx, pages, fs_state)
        if len(pages) == 0:
            empty += 1
            if empty >= 8:
                break
        else:
            empty = 0

    log("[*] Все вкладки закрыты. Завершение.")
    try:
        ctx.close()
    except Exception:
        pass
    try:
        pw.stop()
    except Exception:
        pass
    log("[+] Готово. Куки и сессия профиля сохранены.")


if __name__ == "__main__":
    main()
