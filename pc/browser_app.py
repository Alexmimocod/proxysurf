# -*- coding: utf-8 -*-
"""
AntiBrowser — панель управления (трей-приложение на Tkinter).

Функции:
- профили: каждый профиль = отдельный фингерпринт + куки + привязанный прокси
- кнопка «Прокси»: список прокси (живут ~7 дней — меняются отсюда), тест IP/страны,
  выбор активного; форматы вставки: ip:port:user:pass / user:pass@ip:port /
  socks5://user:pass@ip:port / ip:port, можно с меткой «Мой прокси | ...»
- «Запустить браузер»: открывает антидетект-Chromium (headed) со стартовой
  страницей-адресной строкой; закрытие всех вкладок = завершение
"""
import os, sys, json, re, threading, urllib.request, time, subprocess, tkinter as tk
from tkinter import ttk, messagebox, simpledialog

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(APP_DIR, "profiles")
PROXIES_FILE = os.path.join(APP_DIR, "proxies.json")
CONFIG_FILE = os.path.join(APP_DIR, "config.json")

APP_VERSION = "2.2"
UPDATE_BASE = "https://raw.githubusercontent.com/Alexmimocod/proxysurf/main/pc/"

RED = "#c82a26"
DARK = "#181614"
GRAY = "#2e2b28"


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def parse_proxy_line(line):
    """Принимает: ip:port:user:pass | user:pass@ip:port | socks5://user:pass@ip:port
    | ip:port | 'Метка | <любое из выше>' -> (label, proxy_dict) или None."""
    line = line.strip()
    if not line:
        return None
    label = ""
    if "|" in line and not line.startswith("socks") and line.count("|") == 1:
        label, line = [x.strip() for x in line.split("|", 1)]
    scheme = "socks5"
    m = re.match(r"^(socks5|socks4|http|https)://", line, re.I)
    if m:
        scheme = m.group(1).lower()
        line = line[m.end():]
    user = pw = None
    if "@" in line:
        creds, line = line.rsplit("@", 1)
        if ":" in creds:
            user, pw = creds.split(":", 1)
    parts = line.split(":")
    if len(parts) == 4:  # ip:port:user:pass
        host, port, user, pw = parts
    elif len(parts) == 2:
        host, port = parts
    else:
        return None
    proxy = {"scheme": scheme, "server": "%s://%s:%s" % (scheme, host, port)}
    if user:
        proxy["username"] = user
        proxy["password"] = pw or ""
    if label:
        proxy["label"] = label
    return proxy


def proxy_geo(proxy):
    """IP/страна/таймзона прокси через curl (ходим ЧЕРЕЗ сам прокси)."""
    server = proxy["server"]
    if "://" not in server:
        server = "%s://%s" % (proxy.get("scheme", "socks5"), server)
    url = server
    if proxy.get("username"):
        scheme, rest = server.split("://", 1)
        url = "%s://%s:%s@%s" % (scheme, proxy["username"], proxy.get("password", ""), rest)
    out = subprocess.run(["curl.exe", "-x", url, "-s", "--max-time", "20",
                          "http://ipinfo.io/json"],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=25)
    return json.loads(out.stdout)


def apply_proxy_to_profile(profile_name, proxy):
    """Привязать прокси к профилю + АВТОПОДСТРОИТЬ таймзону фингерпринта под гео прокси.
    Возвращает (geo_dict или None, error_str или None)."""
    prof_file = os.path.join(PROFILES_DIR, profile_name, "profile.json")
    prof = load_json(prof_file, {"name": profile_name})
    prof["proxy"] = proxy
    try:
        geo = proxy_geo(proxy)
        tz = geo.get("timezone")
        if tz:
            fp = prof.get("fingerprint") or {}
            if fp:
                fp["timezone_id"] = tz
                prof["fingerprint"] = fp
            else:
                prof["tz_override"] = tz  # фингерпринт ещё не создан — движок применит при генерации
    except Exception as e:
        geo, err = None, str(e)[:120]
        save_json(prof_file, prof)
        return None, err
    save_json(prof_file, prof)
    return geo, None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AntiBrowser — панель управления")
        self.geometry("520x430")
        self.minsize(480, 400)
        self.configure(bg=DARK)

        # ---------- Версия и обновление ----------
        fr0 = ttk.Frame(self)
        fr0.pack(fill="x", padx=14, pady=(10, 0))
        self.ver_lbl = ttk.Label(fr0, text="AntiBrowser v%s" % APP_VERSION,
                                 background=DARK, foreground="#9a948c")
        self.ver_lbl.pack(side="left")
        self.btn_update = tk.Button(fr0, text="⬆ Обновить до последней", command=self.do_update,
                                    bg=GRAY, fg="#f5f2ee", relief="flat", padx=10, cursor="hand2")
        self.btn_update.pack(side="right")
        self.after(800, self.check_update)

        self.style = ttk.Style(self)
        try:
            self.style.theme_use("clam")
        except Exception:
            pass
        self.style.configure("TFrame", background=DARK)
        self.style.configure("TLabel", background=DARK, foreground="#f5f2ee")
        self.style.configure("TButton", padding=6)
        self.style.configure("TCombobox", fieldbackground=GRAY, background=GRAY)
        self.style.configure("TEntry", fieldbackground=GRAY)

        self.proxies = load_json(PROXIES_FILE, [])           # список прокси
        self.config_data = load_json(CONFIG_FILE, {})         # {"last_profile": ...}
        os.makedirs(PROFILES_DIR, exist_ok=True)

        self.browser_proc = None

        # ---------- Профиль ----------
        fr = ttk.Frame(self)
        fr.pack(fill="x", padx=14, pady=(14, 4))
        ttk.Label(fr, text="ПРОФИЛЬ").pack(anchor="w")
        row = ttk.Frame(fr)
        row.pack(fill="x", pady=(4, 0))
        self.profile_var = tk.StringVar(value=self.config_data.get("last_profile", "default"))
        self.profile_cb = ttk.Combobox(row, textvariable=self.profile_var, state="readonly")
        self.profile_cb.pack(side="left", fill="x", expand=True)
        tk.Button(row, text="Создать", command=self.create_profile, bg=GRAY, fg="#f5f2ee",
                  relief="flat", padx=10).pack(side="left", padx=(6, 0))
        tk.Button(row, text="Удалить", command=self.delete_profile, bg=GRAY, fg="#f5f2ee",
                  relief="flat", padx=10).pack(side="left", padx=(6, 0))
        self.refresh_profiles()

        # ---------- Активный прокси ----------
        fr2 = ttk.Frame(self)
        fr2.pack(fill="x", padx=14, pady=(10, 4))
        ttk.Label(fr2, text="АКТИВНЫЙ ПРОКСИ ПРОФИЛЯ").pack(anchor="w")
        self.proxy_lbl = tk.Label(fr2, text="", bg=GRAY, fg="#f5f2ee", anchor="w",
                                  font=("Segoe UI", 10), padx=10, pady=7)
        self.proxy_lbl.pack(fill="x", pady=(4, 0))
        self.update_proxy_label()

        # ---------- Кнопки ----------
        fr3 = ttk.Frame(self)
        fr3.pack(fill="x", padx=14, pady=(12, 4))
        self.btn_proxy = tk.Button(fr3, text="🌐  ПРОКСИ", command=self.open_proxy_manager,
                                   bg="#2e2b28", fg="#f5f2ee", font=("Segoe UI", 12, "bold"),
                                   relief="flat", pady=14, cursor="hand2")
        self.btn_proxy.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.btn_launch = tk.Button(fr3, text="▶  ЗАПУСТИТЬ БРАУЗЕР", command=self.launch_browser,
                                    bg=RED, fg="#ffffff", font=("Segoe UI", 12, "bold"),
                                    relief="flat", pady=14, cursor="hand2")
        self.btn_launch.pack(side="left", fill="both", expand=True, padx=(6, 0))

        # ---------- Лог ----------
        fr4 = ttk.Frame(self)
        fr4.pack(fill="both", expand=True, padx=14, pady=(12, 14))
        ttk.Label(fr4, text="ЖУРНАЛ").pack(anchor="w")
        self.log_txt = tk.Text(fr4, bg="#121110", fg="#c9c4bd", height=8,
                               font=("Consolas", 9), relief="flat", state="disabled")
        self.log_txt.pack(fill="both", expand=True, pady=(4, 0))

        self.log("Готово. Выберите профиль, при необходимости нажмите ПРОКСИ и запустите браузер.")

    # ================= обновление до последней версии =================
    @staticmethod
    def _ver_tuple(v):
        return tuple(int(x) for x in re.findall(r"\d+", str(v))) or (0,)

    @staticmethod
    def _fetch(name, timeout=20):
        url = UPDATE_BASE + name + "?t=%d" % int(time.time())
        return urllib.request.urlopen(url, timeout=timeout).read()

    def check_update(self):
        """Тихая проверка при старте: есть ли версия новее — пишем в журнал."""
        def work():
            try:
                data = json.loads(self._fetch("version.json").decode("utf-8"))
                remote = data.get("version", "")
                if remote and self._ver_tuple(remote) > self._ver_tuple(APP_VERSION):
                    self.after(0, lambda: self.log(
                        "Доступно обновление v%s (у вас v%s) — нажмите «⬆ Обновить до последней»."
                        % (remote, APP_VERSION)))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def do_update(self):
        self.btn_update.config(state="disabled", text="… обновляю")
        self.log("Проверяю обновления…")
        threading.Thread(target=self._update_work, daemon=True).start()

    def _update_work(self):
        try:
            data = json.loads(self._fetch("version.json").decode("utf-8"))
            remote = data.get("version", "")
            if self._ver_tuple(remote) <= self._ver_tuple(APP_VERSION):
                self.after(0, lambda: self._update_done(
                    "У вас уже последняя версия (v%s)." % APP_VERSION, False))
                return
            # движок и стартовая страница — заменяем сразу
            for rel, dst in [("anti_engine.py", "anti_engine.py"),
                             ("assets/home.html", os.path.join("assets", "home.html"))]:
                content = self._fetch(rel)
                dst_path = os.path.join(APP_DIR, dst)
                os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                tmp = dst_path + ".new"
                with open(tmp, "wb") as f:
                    f.write(content)
                os.replace(tmp, dst_path)
            # саму панель — в .new, подменим и попросим перезапуск
            content = self._fetch("browser_app.py")
            with open(os.path.join(APP_DIR, "browser_app.py.new"), "wb") as f:
                f.write(content)
            os.replace(os.path.join(APP_DIR, "browser_app.py.new"),
                       os.path.join(APP_DIR, "browser_app.py"))
            self.after(0, lambda: self._update_done(
                "Обновлено до v%s. Закройте и снова откройте AntiBrowser (ярлык на рабочем столе)."
                % remote, True))
        except Exception as e:
            self.after(0, lambda: self._update_done("Ошибка обновления: %s" % e, False))

    def _update_done(self, msg, updated):
        self.btn_update.config(state="normal", text="⬆ Обновить до последней")
        self.log(msg)
        messagebox.showinfo("Обновление", msg, parent=self)

    # ================= профили =================
    def list_profiles(self):
        out = []
        for d in sorted(os.listdir(PROFILES_DIR)):
            if os.path.isfile(os.path.join(PROFILES_DIR, d, "profile.json")):
                out.append(d)
        return out

    def refresh_profiles(self):
        profs = self.list_profiles()
        self.profile_cb["values"] = profs
        if self.profile_var.get() not in profs and profs:
            self.profile_var.set(profs[0])

    def create_profile(self):
        name = simpledialog.askstring("Новый профиль", "Имя профиля (латиница, без пробелов):",
                                      parent=self)
        if not name:
            return
        name = re.sub(r"[^\w\-]", "_", name.strip())
        if not name:
            return
        d = os.path.join(PROFILES_DIR, name)
        os.makedirs(d, exist_ok=True)
        save_json(os.path.join(d, "profile.json"),
                  {"name": name, "fingerprint": None, "proxy": None})
        self.refresh_profiles()
        self.profile_var.set(name)
        self.log("Профиль '%s' создан (фингерпринт сгенерируется при первом запуске)." % name)

    def delete_profile(self):
        name = self.profile_var.get()
        if not name:
            return
        if not messagebox.askyesno("Удалить профиль",
                                   "Удалить профиль '%s' ВМЕСТЕ с куками и сессиями?" % name,
                                   parent=self):
            return
        import shutil
        shutil.rmtree(os.path.join(PROFILES_DIR, name), ignore_errors=True)
        self.refresh_profiles()
        self.log("Профиль '%s' удалён." % name)

    def current_profile_proxy(self):
        name = self.profile_var.get()
        p = os.path.join(PROFILES_DIR, name, "profile.json")
        prof = load_json(p, {})
        return prof.get("proxy")

    def update_proxy_label(self):
        pr = self.current_profile_proxy()
        if pr:
            self.proxy_lbl.config(text=" %s  (%s)" % (pr.get("label") or "", pr["server"]),
                                  fg="#8fd48f")
        else:
            self.proxy_lbl.config(text=" БЕЗ ПРОКСИ — прямое соединение", fg="#e0a0a0")

    # ================= прокси-менеджер =================
    def open_proxy_manager(self):
        ProxyWindow(self)

    # ================= запуск =================
    def launch_browser(self):
        if self.browser_proc and self.browser_proc.poll() is None:
            messagebox.showinfo("Браузер уже запущен",
                                "Сначала закройте открытый браузер (все его вкладки).",
                                parent=self)
            return
        name = self.profile_var.get()
        if not name:
            messagebox.showwarning("Нет профиля", "Создайте или выберите профиль.", parent=self)
            return
        self.config_data["last_profile"] = name
        save_json(CONFIG_FILE, self.config_data)

        label = ""
        pr = self.current_profile_proxy()
        if pr:
            label = pr.get("label") or pr["server"]

        cmd = [sys.executable, os.path.join(APP_DIR, "anti_engine.py"),
               "--profile", name, "--label", label]
        self.browser_proc = subprocess.Popen(
            cmd, cwd=APP_DIR,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.btn_launch.config(state="disabled", text="… БРАУЗЕР ЗАПУЩЕН")
        self.log("Запуск: профиль '%s'%s..." % (name, (" через " + label) if label else ""))
        self.after(200, self._poll_browser)

    def _poll_browser(self):
        if not self.browser_proc:
            return
        line = self.browser_proc.stdout.readline()
        if line:
            self.log(line.rstrip())
        if self.browser_proc.poll() is None:
            self.after(200, self._poll_browser)
        else:
            for line in self.browser_proc.stdout.readlines():
                if line.strip():
                    self.log(line.rstrip())
            self.browser_proc = None
            self.btn_launch.config(state="normal", text="▶  ЗАПУСТИТЬ БРАУЗЕР")
            self.log("Браузер завершён. Куки профиля сохранены.")

    def log(self, msg):
        self.log_txt.config(state="normal")
        self.log_txt.insert("end", msg + "\n")
        self.log_txt.see("end")
        self.log_txt.config(state="disabled")


class ProxyWindow(tk.Toplevel):
    """Окно управления прокси: вставка сверху, список ниже, действия кнопками."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Управление прокси")
        self.geometry("640x480")
        self.minsize(560, 420)
        self.configure(bg=DARK)
        self.transient(app)

        # ---------- Вставка нового прокси (сверху, заметно) ----------
        ttk.Label(self, text="НОВЫЙ ПРОКСИ", background=DARK, foreground="#f5f2ee",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(12, 2))
        ttk.Label(self, text="Вставьте строку прокси (Ctrl+V) и нажмите ОДНУ кнопку — "
                             "прокси сохранится, привяжется к профилю и таймзона подстроится сама",
                  background=DARK, foreground="#9a948c", font=("Segoe UI", 9)).pack(anchor="w", padx=12)

        top = tk.Frame(self, bg=DARK)
        top.pack(fill="x", padx=12, pady=(4, 6))
        self.entry = tk.Entry(top, bg=GRAY, fg="#f5f2ee", relief="flat",
                              font=("Consolas", 11), insertbackground="#f5f2ee")
        self.entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.entry.bind("<Control-v>", self._paste)
        self.entry.bind("<Control-V>", self._paste)
        self.entry.bind("<Button-3>", self._context_menu)
        self.entry.bind("<Return>", lambda e: self.add_and_apply())
        tk.Button(top, text="Добавить и применить", command=self.add_and_apply, bg=RED, fg="#ffffff",
                  font=("Segoe UI", 10, "bold"), relief="flat", padx=18, pady=4,
                  cursor="hand2").pack(side="left", padx=(8, 0))
        self.entry.focus_set()

        # ---------- Список прокси ----------
        ttk.Label(self, text="ВАШИ ПРОКСИ   (двойной клик = применить к профилю)",
                  background=DARK, foreground="#f5f2ee",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.listbox = tk.Listbox(self, bg="#121110", fg="#f5f2ee", font=("Consolas", 10),
                                  selectmode="single", relief="flat", activestyle="none")
        self.listbox.pack(fill="both", expand=True, padx=12)
        self.listbox.bind("<Double-Button-1>", lambda e: self.activate())

        btns = tk.Frame(self, bg=DARK)
        btns.pack(fill="x", padx=12, pady=8)
        for text, cmd, color in [
            ("✔ Применить к профилю", self.activate, RED),
            ("Тест (IP/страна)", self.test, "#3a6ea5"),
            ("Удалить", self.del_proxy, GRAY),
            ("Без прокси", self.clear, GRAY),
        ]:
            tk.Button(btns, text=text, command=cmd, bg=color, fg="#f5f2ee",
                      relief="flat", padx=10, pady=6, cursor="hand2").pack(side="left", padx=(0, 6))

        self.status = tk.Label(self, text="", bg=DARK, fg="#c9c4bd", anchor="w", font=("Consolas", 9))
        self.status.pack(fill="x", padx=12, pady=(0, 10))

        self.refresh()

    # ---------- вставка ----------
    def _paste(self, event=None):
        try:
            text = self.clipboard_get()
        except Exception:
            return "break"
        try:
            self.entry.insert("insert", text)  # в позицию курсора
        except Exception:
            self.entry.delete(0, "end")
            self.entry.insert(0, text)
        return "break"

    def _context_menu(self, event):
        menu = tk.Menu(self, tearoff=0, bg=GRAY, fg="#f5f2ee")
        menu.add_command(label="Вставить", command=self._paste)
        menu.add_command(label="Выделить всё", command=lambda: self.entry.select_range(0, "end"))
        menu.add_command(label="Очистить", command=lambda: self.entry.delete(0, "end"))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def refresh(self):
        self.listbox.delete(0, "end")
        for p in self.app.proxies:
            self.listbox.insert("end", self._fmt(p))
        cur = self.app.current_profile_proxy()
        if cur:
            for i, p in enumerate(self.app.proxies):
                if p.get("server") == cur.get("server") and p.get("username") == cur.get("username"):
                    self.listbox.itemconfig(i, fg="#8fd48f")
                    break

    @staticmethod
    def _fmt(p):
        auth = ""
        if p.get("username"):
            auth = "%s:***@" % p["username"]
        lbl = (p.get("label") + "  |  ") if p.get("label") else ""
        host = p["server"].split("://")[-1]
        return "%s%s://%s%s" % (lbl, p.get("scheme", "socks5"), auth, host)

    def _selected(self):
        sel = self.listbox.curselection()
        return sel[0] if sel else None

    def _apply_and_report(self, p):
        """Привязать прокси к текущему профилю + автоподстройка таймзоны. Отчёт в status."""
        name = self.app.profile_var.get()
        self.status.config(text="Применяю к профилю '%s', проверяю гео..." % name)
        self.update()
        geo, err = apply_proxy_to_profile(name, p)
        self.app.update_proxy_label()
        if geo:
            self.status.config(text="ГОТОВО: профиль '%s' → %s · IP %s · %s · таймзона %s. "
                                    "Можно запускать браузер." % (
                                        name, self._fmt(p), geo.get("ip"),
                                        geo.get("country"), geo.get("timezone")))
        else:
            self.status.config(text="Профиль '%s' → прокси привязан, НО гео не определено (%s). "
                                    "Проверьте прокси кнопкой «Тест»." % (name, err))
        self.refresh()

    def add_and_apply(self):
        """ОДНА кнопка: распарсить вставленное, сохранить в список, применить к профилю (с таймзоной)."""
        line = self.entry.get().strip()
        if not line:
            return
        p = parse_proxy_line(line)
        if not p:
            self.status.config(text="Не распознал формат. Примеры: 1.2.3.4:8000:user:pass | "
                                    "socks5://u:p@1.2.3.4:8000 | US-NY | 1.2.3.4:8000")
            return
        if not any(x.get("server") == p["server"] and x.get("username") == p.get("username")
                   for x in self.app.proxies):
            self.app.proxies.append(p)
            save_json(PROXIES_FILE, self.app.proxies)
        self.entry.delete(0, "end")
        self._apply_and_report(p)

    def del_proxy(self):
        i = self._selected()
        if i is None:
            return
        del self.app.proxies[i]
        save_json(PROXIES_FILE, self.app.proxies)
        self.refresh()

    def activate(self):
        i = self._selected()
        if i is None:
            self.status.config(text="Сначала выберите прокси в списке.")
            return
        self._apply_and_report(self.app.proxies[i])

    def clear(self):
        name = self.app.profile_var.get()
        prof_file = os.path.join(PROFILES_DIR, name, "profile.json")
        prof = load_json(prof_file, {"name": name})
        prof["proxy"] = None
        save_json(prof_file, prof)
        self.app.update_proxy_label()
        self.status.config(text="Профиль '%s': прокси снят, прямое соединение." % name)
        self.refresh()

    def test(self):
        i = self._selected()
        if i is None:
            self.status.config(text="Сначала выберите прокси в списке.")
            return
        p = self.app.proxies[i]
        self.status.config(text="Тестирую %s ..." % p["server"])
        self.update()
        server = p["server"]
        if "://" not in server:
            server = "%s://%s" % (p.get("scheme", "socks5"), server)
        url = server
        if p.get("username"):
            # curl принимает user:pass@ внутри
            scheme, rest = server.split("://", 1)
            url = "%s://%s:%s@%s" % (scheme, p["username"], p.get("password", ""), rest)
        try:
            out = subprocess.run(
                ["curl.exe", "-x", url, "-s", "--max-time", "20", "http://ipinfo.io/json"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
            j = json.loads(out.stdout)
            self.status.config(text="OK: IP %s · %s · %s · %s" % (
                j.get("ip", "?"), j.get("country", "?"), j.get("city", "?"), j.get("org", "?")))
        except Exception as e:
            msg = (out.stdout[:100] if 'out' in dir() and out.stdout else str(e))
            self.status.config(text="НЕ РАБОТАЕТ: %s" % msg)


if __name__ == "__main__":
    App().mainloop()
