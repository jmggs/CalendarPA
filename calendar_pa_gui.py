#!/usr/bin/env python3
"""Calendar PA Alert System - GUI + Remote API"""

import os, sys, time, json, logging, datetime, subprocess, threading, warnings, queue
import http.server, urllib.parse, socket
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
import math, struct, wave

warnings.filterwarnings("ignore", message="file_cache is only supported")
logging.getLogger("googleapiclient.discovery_cache").setLevel(logging.ERROR)

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).parent
os.chdir(BASE_DIR)

LOG_QUEUE   = queue.Queue()
EVENT_QUEUE = queue.Queue()

class QueueHandler(logging.Handler):
    def emit(self, r): LOG_QUEUE.put(self.format(r))

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)
_fh = logging.FileHandler(BASE_DIR / "calendar_pa.log", encoding="utf-8")
_fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
_qh = QueueHandler()
_qh.setFormatter(logging.Formatter("%(asctime)s  %(message)s"))
log.addHandler(_fh); log.addHandler(_qh)

CONFIG_FILE = BASE_DIR / "config.json"
DEFAULT_CONFIG = {
    "provider": "google",
    "alert_minutes_before": [10, 5, 1],
    "sound_file": "alert.wav",
    "volume": 100,
    "repeat_sound": 3,
    "poll_interval_seconds": 30,
    "calendar_ids": ["primary"],
    "tts_enabled": False,
    "tts_language": "en",
    "remote_port": 8765,
    "remote_enabled": True,
}

def load_config():
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
        for k,v in DEFAULT_CONFIG.items(): cfg.setdefault(k,v)
        return cfg
    with open(CONFIG_FILE,"w",encoding="utf-8") as f:
        json.dump(DEFAULT_CONFIG,f,indent=2,ensure_ascii=False)
    return DEFAULT_CONFIG.copy()

def save_config(cfg):
    with open(CONFIG_FILE,"w",encoding="utf-8") as f:
        json.dump(cfg,f,indent=2,ensure_ascii=False)

def resolve_sound(sf):
    p = Path(sf)
    r = p if p.is_absolute() else BASE_DIR/p
    if not r.exists():
        auto = BASE_DIR/"alert.wav"
        _gen_wav(auto)
        return auto
    return r

def _gen_wav(out=None):
    if out is None: out = BASE_DIR/"alert.wav"
    sr,freq,dur = 44100,880.0,1.0
    n = int(sr*dur)
    with wave.open(str(out),"w") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        for i in range(n):
            fade = min(i,n-i,2000)/2000
            wf.writeframes(struct.pack("<h",int(32767*fade*math.sin(2*math.pi*freq*i/sr))))

def play_sound(sf, volume=100, repeat=1):
    path = str(resolve_sound(sf))
    for _ in range(repeat):
        try:
            if sys.platform=="win32":
                import winsound; winsound.PlaySound(path, winsound.SND_FILENAME)
            elif sys.platform=="darwin":
                subprocess.run(["afplay","-v",str(volume/100),path],check=True)
            else:
                for cmd in [["paplay",path],["aplay",path]]:
                    if subprocess.run(["which",cmd[0]],capture_output=True).returncode==0:
                        subprocess.run(cmd,check=True); break
            time.sleep(0.3)
        except Exception as e:
            log.error(f"Sound error: {e}")

def get_google_events(config):
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
    except ImportError:
        log.error("Run: pip install google-auth-oauthlib google-auth-httplib2 google-api-python-client")
        return []
    SCOPES=["https://www.googleapis.com/auth/calendar.readonly"]
    tf=BASE_DIR/"token_google.json"; cf=BASE_DIR/"credentials_google.json"; creds=None
    if tf.exists(): creds=Credentials.from_authorized_user_file(str(tf),SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token: creds.refresh(Request())
        else:
            if not cf.exists():
                log.error(f"Place credentials_google.json in: {BASE_DIR}"); return []
            creds=InstalledAppFlow.from_client_secrets_file(str(cf),SCOPES).run_local_server(port=0)
        with open(tf,"w") as f: f.write(creds.to_json())
    svc=build("calendar","v3",credentials=creds)
    now=datetime.datetime.utcnow()
    evts=[]
    for cal in config.get("calendar_ids",["primary"]):
        for e in svc.events().list(calendarId=cal,timeMin=now.isoformat()+"Z",
                timeMax=(now+datetime.timedelta(hours=24)).isoformat()+"Z",
                singleEvents=True,orderBy="startTime").execute().get("items",[]):
            evts.append({"title":e.get("summary","(No title)"),
                         "start":e["start"].get("dateTime",e["start"].get("date"))})
    return evts

def parse_dt(s):
    for fmt in ("%Y-%m-%dT%H:%M:%S%z","%Y-%m-%dT%H:%M:%SZ","%Y-%m-%d"):
        try:
            dt=datetime.datetime.strptime(s,fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
        except ValueError: pass
    raise ValueError(s)

def get_local_ip():
    try:
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        s.connect(("8.8.8.8",80)); ip=s.getsockname()[0]; s.close(); return ip
    except: return "127.0.0.1"

# ── Colors & Fonts ────────────────────────────────────────────────────────────
BG      = "#111111"
BG2     = "#1c1c1c"
BG3     = "#252525"
GREEN   = "#39ff14"
RED     = "#e0142a"
GRAY    = "#888888"
LGRAY   = "#cccccc"
WHITE   = "#f0f0f0"
BTN_BG  = "#2e2e2e"
BTN_HOV = "#3e3e3e"
FONT    = ("Courier New", 10)
FONT_B  = ("Courier New", 10, "bold")
FONT_SM = ("Courier New", 9)

def make_btn(parent, text, fg=LGRAY, cmd=None, bg=BTN_BG, width=14):
    b = tk.Button(parent, text=text, font=FONT_B, bg=bg, fg=fg,
                  activebackground=BTN_HOV, activeforeground=WHITE,
                  relief="flat", bd=0, cursor="hand2", width=width,
                  pady=6, command=cmd)
    b.bind("<Enter>", lambda e: b.config(bg=BTN_HOV))
    b.bind("<Leave>", lambda e: b.config(bg=BTN_BG))
    return b

# ── Remote HTML ───────────────────────────────────────────────────────────────
REMOTE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CalendarPA — Remote</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:#111;color:#f0f0f0;font-family:'Courier New',monospace;min-height:100vh;padding:20px}
  h1{color:#39ff14;font-size:1.4rem;letter-spacing:.15em;text-transform:uppercase;margin-bottom:6px}
  .sub{color:#888;font-size:.8rem;margin-bottom:28px}
  .card{background:#1c1c1c;border:1px solid #2e2e2e;border-radius:4px;padding:18px;margin-bottom:16px}
  .card h2{color:#888;font-size:.75rem;letter-spacing:.12em;text-transform:uppercase;margin-bottom:14px}
  .status-row{display:flex;align-items:center;gap:10px;margin-bottom:8px}
  .dot{width:10px;height:10px;border-radius:50%;background:#e0142a}
  .dot.on{background:#39ff14;box-shadow:0 0 8px #39ff14}
  .label{color:#888;font-size:.85rem;min-width:120px}
  .value{color:#f0f0f0;font-size:.85rem}
  .value.green{color:#39ff14}
  .value.red{color:#e0142a}
  .btn{display:inline-block;background:#2e2e2e;color:#f0f0f0;border:none;
       padding:10px 22px;font-family:'Courier New',monospace;font-size:.85rem;font-weight:bold;
       cursor:pointer;letter-spacing:.08em;margin:4px;border-radius:2px;transition:background .15s}
  .btn:hover{background:#3e3e3e}
  .btn.red{background:#7a0010;color:#fff}
  .btn.red:hover{background:#a0001a}
  .events{list-style:none}
  .events li{padding:8px 0;border-bottom:1px solid #252525;display:flex;gap:12px;font-size:.85rem}
  .events li:last-child{border-bottom:none}
  .evt-time{color:#39ff14;min-width:50px}
  .feedback{color:#39ff14;font-size:.8rem;margin-top:8px;min-height:16px}
  .row{display:flex;gap:8px;flex-wrap:wrap}
  .api-row{color:#888;font-size:.8rem;line-height:2}
  .method{color:#39ff14;display:inline-block;min-width:44px}
</style>
</head>
<body>
<h1>∞ CalendarPA &mdash; Remote</h1>
<div class="sub" id="ip-info">connecting...</div>

<div class="card">
  <h2>Status</h2>
  <div class="status-row">
    <div class="dot" id="dot"></div>
    <span class="label">Monitor:</span>
    <span class="value" id="status-txt">—</span>
  </div>
  <div class="status-row">
    <span class="label">Provider:</span>
    <span class="value" id="provider">—</span>
  </div>
  <div class="status-row">
    <span class="label">Sound file:</span>
    <span class="value" id="sound">—</span>
  </div>
  <div class="status-row">
    <span class="label">Alerts fired:</span>
    <span class="value green" id="fired-count">—</span>
  </div>
</div>

<div class="card">
  <h2>Upcoming Events</h2>
  <ul class="events" id="events-list">
    <li style="color:#888">Loading...</li>
  </ul>
</div>

<div class="card">
  <h2>Manual Control</h2>
  <div class="row">
    <button class="btn red" onclick="triggerSound()">&#128266; TRIGGER SOUND</button>
    <button class="btn" onclick="fetchStatus()">&#8635; Refresh</button>
  </div>
  <div class="feedback" id="fb"></div>
</div>

<div class="card">
  <h2>HTTP API</h2>
  <div class="api-row">
    <div><span class="method">GET</span> /api/status &mdash; monitor status and upcoming events</div>
    <div><span class="method">POST</span> /api/trigger &mdash; trigger the PA sound manually</div>
    <div><span class="method">POST</span> /api/start &mdash; start the monitor</div>
    <div><span class="method">POST</span> /api/stop &mdash; stop the monitor</div>
  </div>
</div>

<script>
async function fetchStatus() {
  try {
    const r = await fetch('/api/status');
    const d = await r.json();
    document.getElementById('status-txt').textContent = d.running ? 'MONITORING' : 'STOPPED';
    document.getElementById('status-txt').className = 'value ' + (d.running ? 'green' : 'red');
    document.getElementById('dot').className = 'dot ' + (d.running ? 'on' : '');
    document.getElementById('provider').textContent = d.provider || '—';
    document.getElementById('sound').textContent = d.sound_file || '—';
    document.getElementById('fired-count').textContent = d.alerts_fired + ' alert(s) today';
    document.getElementById('ip-info').textContent = 'Address: ' + window.location.host;
    const ul = document.getElementById('events-list');
    ul.innerHTML = '';
    if (!d.events || !d.events.length) {
      ul.innerHTML = '<li style="color:#888">No events in the next 24 hours</li>';
      return;
    }
    d.events.forEach(e => {
      const li = document.createElement('li');
      const badge = e.delta < 0 ? '&#10003;' : e.delta <= 5 ? '&#128308;' : e.delta <= 15 ? '&#128993;' : '&#128994;';
      li.innerHTML = '<span style="min-width:20px">' + badge + '</span>' +
                     '<span class="evt-time">' + e.time + '</span>' +
                     '<span>' + e.title + '</span>';
      ul.appendChild(li);
    });
  } catch(err) { console.error(err); }
}

async function triggerSound() {
  const fb = document.getElementById('fb');
  fb.textContent = 'Triggering...';
  try {
    const r = await fetch('/api/trigger', {method:'POST'});
    const d = await r.json();
    fb.textContent = d.ok ? '&#10003; Sound triggered!' : '&#10007; Error: ' + d.error;
  } catch(e) { fb.textContent = '&#10007; No connection'; }
  setTimeout(() => fb.textContent = '', 3000);
}

fetchStatus();
setInterval(fetchStatus, 15000);
</script>
</body>
</html>"""

# ── HTTP Server ───────────────────────────────────────────────────────────────
_app_ref = None

class PAHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json")
        self.send_header("Access-Control-Allow-Origin","*")
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/","/remote"):
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.end_headers(); self.wfile.write(REMOTE_HTML.encode())
        elif path=="/api/status":
            app = _app_ref
            events_out=[]
            if app:
                now=datetime.datetime.now(datetime.timezone.utc)
                for e in app.events_cache:
                    try:
                        dt=parse_dt(e["start"])
                        delta=(dt-now).total_seconds()/60
                        events_out.append({"title":e["title"],
                                           "time":dt.astimezone().strftime("%H:%M"),
                                           "delta":round(delta,1)})
                    except: pass
            self._json(200,{
                "running": app.running if app else False,
                "provider": app.config_data.get("provider","?") if app else "?",
                "sound_file": app.config_data.get("sound_file","?") if app else "?",
                "alerts_fired": len(app.fired) if app else 0,
                "events": events_out,
            })
        else:
            self.send_response(404); self.end_headers()

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        app = _app_ref
        if path=="/api/trigger":
            if app:
                threading.Thread(target=lambda: play_sound(
                    app.config_data["sound_file"],
                    app.config_data["volume"],
                    app.config_data["repeat_sound"]), daemon=True).start()
                log.info("Sound triggered remotely via API")
                EVENT_QUEUE.put(("alert","Remote trigger via API","-"))
                self._json(200,{"ok":True})
            else: self._json(500,{"ok":False,"error":"app not ready"})
        elif path=="/api/start":
            if app: app.after(0, app.start_monitoring)
            self._json(200,{"ok":True})
        elif path=="/api/stop":
            if app: app.after(0, app.stop_monitoring)
            self._json(200,{"ok":True})
        else: self.send_response(404); self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Access-Control-Allow-Methods","GET,POST,OPTIONS")
        self.end_headers()

def start_http_server(port):
    try:
        srv = http.server.HTTPServer(("0.0.0.0", port), PAHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        log.info(f"Remote API started at http://{get_local_ip()}:{port}/remote")
        return srv
    except Exception as e:
        log.error(f"Failed to start HTTP server: {e}"); return None

# ── GUI ───────────────────────────────────────────────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("CalendarPA Alert")
        self.geometry("760x540")
        self.minsize(700,480)
        self.configure(bg=BG)

        self.config_data = load_config()
        self.running = False
        self.fired = set()
        self.events_cache = []
        self._stop_evt = threading.Event()
        self._http_server = None

        global _app_ref
        _app_ref = self

        self._build()
        self._poll()
        self._refresh_events_ui()
        self._start_http()

        if (BASE_DIR/"token_google.json").exists():
            self.after(800, self.start_monitoring)

        self.protocol("WM_DELETE_WINDOW", self._close)

    def _start_http(self):
        if self.config_data.get("remote_enabled", True):
            port = self.config_data.get("remote_port", 8765)
            self._http_server = start_http_server(port)

    def _build(self):
        # Top bar
        top = tk.Frame(self, bg=BG2, pady=10)
        top.pack(fill="x")
        tk.Label(top, text="∞", font=("Courier New",18,"bold"),
                 bg=BG2, fg=GREEN).pack(side="left", padx=(14,6))
        tk.Label(top, text="CALENDAR  PA  ALERT", font=("Courier New",14,"bold"),
                 bg=BG2, fg=GREEN).pack(side="left")
        self.status_dot = tk.Label(top, text="●", font=("Courier New",18), bg=BG2, fg=RED)
        self.status_dot.pack(side="right", padx=(4,14))
        self.status_lbl = tk.Label(top, text="STOPPED", font=FONT_B, bg=BG2, fg=RED)
        self.status_lbl.pack(side="right")

        # Tab bar
        tabs = tk.Frame(self, bg=BG3)
        tabs.pack(fill="x")
        self._tab_btns = {}
        for name, label in [("dashboard","  DASHBOARD  "),("settings","  SETTINGS  "),("log","  LOG  ")]:
            b = tk.Label(tabs, text=label, font=FONT_B, bg=BG3, fg=GRAY,
                         cursor="hand2", pady=7, padx=4)
            b.bind("<Button-1>", lambda e,n=name: self._switch_tab(n))
            b.pack(side="left")
            self._tab_btns[name] = b

        # Content
        self.content = tk.Frame(self, bg=BG)
        self.content.pack(fill="both", expand=True)
        self._frames = {}
        self._build_dashboard()
        self._build_settings()
        self._build_log()
        self._switch_tab("dashboard")

        # Bottom bar
        bot = tk.Frame(self, bg=BG2, pady=7)
        bot.pack(fill="x", side="bottom")
        make_btn(bot,"▶  START", fg=GREEN, cmd=self.start_monitoring).pack(side="left", padx=(12,4))
        make_btn(bot,"■  STOP",  fg=RED,   cmd=self.stop_monitoring).pack(side="left", padx=4)
        make_btn(bot,"🔊  TEST SOUND", cmd=self.test_sound).pack(side="left", padx=4)
        self.remote_lbl = tk.Label(bot, text="", font=FONT_SM, bg=BG2, fg=GRAY)
        self.remote_lbl.pack(side="right", padx=12)
        self.after(500, self._update_remote_label)

    def _switch_tab(self, name):
        for n,b in self._tab_btns.items():
            b.config(fg=GREEN if n==name else GRAY, bg=BG if n==name else BG3)
        for n,f in self._frames.items(): f.pack_forget()
        self._frames[name].pack(fill="both", expand=True)

    def _build_dashboard(self):
        f = tk.Frame(self.content, bg=BG)
        self._frames["dashboard"] = f
        left = tk.Frame(f, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=(14,6), pady=12)
        tk.Label(left, text="UPCOMING EVENTS", font=FONT_SM, bg=BG, fg=GRAY).pack(anchor="w")
        self.events_frame = tk.Frame(left, bg=BG)
        self.events_frame.pack(fill="both", expand=True, pady=(6,0))
        right = tk.Frame(f, bg=BG, width=260)
        right.pack(side="right", fill="y", padx=(0,14), pady=12)
        right.pack_propagate(False)
        tk.Label(right, text="ALERTS FIRED", font=FONT_SM, bg=BG, fg=GRAY).pack(anchor="w")
        self.alerts_box = tk.Text(right, bg=BG2, fg=GREEN, font=FONT_SM,
                                  relief="flat", state="disabled", wrap="word")
        self.alerts_box.pack(fill="both", expand=True, pady=(6,0))

    def _build_settings(self):
        f = tk.Frame(self.content, bg=BG)
        self._frames["settings"] = f

        def lbl(parent, text):
            tk.Label(parent, text=text, font=FONT_SM, bg=BG, fg=GRAY,
                     anchor="w", width=26).pack(side="left")

        def row(parent):
            r = tk.Frame(parent, bg=BG, pady=5)
            r.pack(fill="x", padx=18)
            return r

        def entry(parent, var):
            e = tk.Entry(parent, textvariable=var, bg=BG2, fg=WHITE,
                         insertbackground=WHITE, relief="flat", font=FONT, bd=5)
            e.pack(side="left", fill="x", expand=True)
            return e

        pad = tk.Frame(f, bg=BG)
        pad.pack(fill="both", expand=True, pady=10)

        # Calendar
        tk.Label(pad, text="CALENDAR", font=FONT_B, bg=BG, fg=GREEN
                 ).pack(anchor="w", padx=18, pady=(8,4))
        self.provider_var = tk.StringVar(value=self.config_data["provider"])
        r = row(pad); lbl(r,"Provider")
        for val,txt in [("google","Google Calendar"),("outlook","Microsoft Outlook")]:
            tk.Radiobutton(r, text=txt, variable=self.provider_var, value=val,
                           bg=BG, fg=LGRAY, selectcolor=BG3,
                           activebackground=BG, font=FONT).pack(side="left", padx=8)

        # Alerts
        tk.Label(pad, text="ALERTS", font=FONT_B, bg=BG, fg=GREEN
                 ).pack(anchor="w", padx=18, pady=(14,4))
        self.alert_mins_var = tk.StringVar(
            value=", ".join(str(x) for x in self.config_data["alert_minutes_before"]))
        r = row(pad); lbl(r,"Minutes before (e.g. 10, 5, 1)"); entry(r, self.alert_mins_var)

        self.repeat_var = tk.IntVar(value=self.config_data["repeat_sound"])
        r = row(pad); lbl(r,"Sound repetitions")
        tk.Spinbox(r, from_=1, to=10, textvariable=self.repeat_var,
                   bg=BG2, fg=WHITE, font=FONT, relief="flat", width=5,
                   insertbackground=WHITE, buttonbackground=BG3).pack(side="left")

        self.poll_var = tk.IntVar(value=self.config_data["poll_interval_seconds"])
        r = row(pad); lbl(r,"Poll interval (seconds)")
        tk.Spinbox(r, from_=10, to=300, textvariable=self.poll_var,
                   bg=BG2, fg=WHITE, font=FONT, relief="flat", width=5,
                   insertbackground=WHITE, buttonbackground=BG3).pack(side="left")

        # Sound
        tk.Label(pad, text="SOUND", font=FONT_B, bg=BG, fg=GREEN
                 ).pack(anchor="w", padx=18, pady=(14,4))
        self.sound_var = tk.StringVar(value=self.config_data["sound_file"])
        r = row(pad); lbl(r,"WAV file")
        entry(r, self.sound_var)
        make_btn(r,"…",width=3,cmd=self._browse).pack(side="left",padx=(6,0))

        # Remote API
        tk.Label(pad, text="REMOTE API", font=FONT_B, bg=BG, fg=GREEN
                 ).pack(anchor="w", padx=18, pady=(14,4))
        self.port_var = tk.IntVar(value=self.config_data.get("remote_port",8765))
        r = row(pad); lbl(r,"HTTP Port")
        tk.Spinbox(r, from_=1024, to=65535, textvariable=self.port_var,
                   bg=BG2, fg=WHITE, font=FONT, relief="flat", width=7,
                   insertbackground=WHITE, buttonbackground=BG3).pack(side="left")

        make_btn(pad,"💾  SAVE SETTINGS",fg=GREEN,cmd=self.save_settings,width=22
                 ).pack(anchor="w",padx=18,pady=14)

    def _build_log(self):
        f = tk.Frame(self.content, bg=BG)
        self._frames["log"] = f
        sb = tk.Scrollbar(f, bg=BG2)
        sb.pack(side="right", fill="y")
        self.log_box = tk.Text(f, bg=BG, fg=GRAY, font=FONT_SM, relief="flat",
                               state="disabled", yscrollcommand=sb.set, wrap="word",
                               insertbackground=WHITE)
        self.log_box.pack(fill="both", expand=True, padx=8, pady=8)
        sb.config(command=self.log_box.yview)

    def _browse(self):
        p = filedialog.askopenfilename(filetypes=[("WAV files","*.wav")])
        if p: self.sound_var.set(p)

    def save_settings(self):
        try:
            mins=[int(x.strip()) for x in self.alert_mins_var.get().split(",") if x.strip()]
        except ValueError:
            messagebox.showerror("Error","Invalid minutes. Use comma-separated numbers.\nExample: 10, 5, 1")
            return
        self.config_data["provider"]=self.provider_var.get()
        self.config_data["alert_minutes_before"]=sorted(mins,reverse=True)
        self.config_data["repeat_sound"]=self.repeat_var.get()
        self.config_data["poll_interval_seconds"]=self.poll_var.get()
        self.config_data["sound_file"]=self.sound_var.get()
        self.config_data["remote_port"]=self.port_var.get()
        save_config(self.config_data)
        log.info("Settings saved.")
        messagebox.showinfo("Saved","Settings saved!\nRestart the monitor to apply changes.")

    def test_sound(self):
        threading.Thread(target=lambda: play_sound(
            self.config_data["sound_file"],
            self.config_data["volume"],
            self.config_data["repeat_sound"]), daemon=True).start()

    def start_monitoring(self):
        if self.running: return
        self.running=True; self._stop_evt.clear(); self.fired.clear()
        self._set_status(True)
        threading.Thread(target=self._loop, daemon=True).start()
        log.info(f"Monitor started | provider: {self.config_data['provider']} | "
                 f"alerts: {self.config_data['alert_minutes_before']} min before")

    def stop_monitoring(self):
        self.running=False; self._stop_evt.set()
        self._set_status(False); log.info("Monitor stopped.")

    def _set_status(self, on):
        c = GREEN if on else RED
        t = "MONITORING" if on else "STOPPED"
        self.status_dot.config(fg=c); self.status_lbl.config(text=t, fg=c)

    def _update_remote_label(self):
        if self._http_server:
            ip=get_local_ip(); port=self.config_data.get("remote_port",8765)
            self.remote_lbl.config(text=f"Remote: http://{ip}:{port}/remote")
        self.after(10000, self._update_remote_label)

    def _loop(self):
        # Precise scheduler: instead of checking on every poll if it's "close enough",
        # we calculate the exact seconds until each alert and schedule a one-shot timer.
        # This fires at the precise moment regardless of poll interval.
        while not self._stop_evt.is_set():
            try:
                evts = get_google_events(self.config_data)
                self.events_cache = evts
                now = datetime.datetime.now(datetime.timezone.utc)
                for e in evts:
                    try: start_dt = parse_dt(e["start"])
                    except: continue
                    for am in self.config_data["alert_minutes_before"]:
                        key = (e["title"], e["start"], am)
                        if key in self.fired:
                            continue
                        # Exact seconds until this alert should fire
                        alert_at = start_dt - datetime.timedelta(minutes=am)
                        seconds_until = (alert_at - now).total_seconds()
                        if seconds_until < 0:
                            # Already passed — skip
                            self.fired.add(key)
                            continue
                        # Schedule precise timer (fires even mid-poll)
                        self.fired.add(key)
                        title = e["title"]
                        def _fire(t=title, a=am, k=key):
                            if not self.running:
                                return
                            log.info(f"ALERT — '{t}' starting" + (f" in {a} min" if a > 0 else " now"))
                            EVENT_QUEUE.put(("alert", t, a if a > 0 else "now"))
                            play_sound(self.config_data["sound_file"],
                                       self.config_data["volume"],
                                       self.config_data["repeat_sound"])
                        timer = threading.Timer(seconds_until, _fire)
                        timer.daemon = True
                        timer.start()
                        log.info(f"Scheduled alert for '{e['title']}' in {seconds_until:.0f}s")
            except Exception as ex:
                log.error(f"Error: {ex}")
            self._stop_evt.wait(self.config_data["poll_interval_seconds"])

    def _refresh_events_ui(self):
        for w in self.events_frame.winfo_children(): w.destroy()
        now=datetime.datetime.now(datetime.timezone.utc)
        evts=self.events_cache
        if not evts:
            tk.Label(self.events_frame, text="No events in the next 24 hours",
                     bg=BG, fg=GRAY, font=FONT).pack(anchor="w",pady=4)
        else:
            for e in evts[:10]:
                try:
                    dt=parse_dt(e["start"]); delta=(dt-now).total_seconds()/60
                    ts=dt.astimezone().strftime("%H:%M")
                    if delta<0:    c,badge=GRAY,"✓"
                    elif delta<=5: c,badge=RED,"●"
                    elif delta<=15:c,badge="#facc15","●"
                    else:          c,badge=GREEN,"●"
                except: ts="??:??"; c=GRAY; badge="?"
                row=tk.Frame(self.events_frame,bg=BG2,pady=5,padx=10)
                row.pack(fill="x",pady=2)
                tk.Label(row,text=badge,bg=BG2,fg=c,font=FONT_B,width=2).pack(side="left")
                tk.Label(row,text=ts,bg=BG2,fg=c,font=FONT_B,width=6).pack(side="left")
                tk.Label(row,text=e["title"],bg=BG2,fg=WHITE,font=FONT).pack(side="left",padx=8)
        self.after(30000,self._refresh_events_ui)

    def _poll(self):
        while not LOG_QUEUE.empty():
            msg=LOG_QUEUE.get_nowait()
            self.log_box.config(state="normal")
            self.log_box.insert("end",msg+"\n")
            self.log_box.see("end")
            self.log_box.config(state="disabled")
        while not EVENT_QUEUE.empty():
            kind,title,info=EVENT_QUEUE.get_nowait()
            if kind=="alert":
                ts=datetime.datetime.now().strftime("%H:%M:%S")
                self.alerts_box.config(state="normal")
                line=f"[{ts}]  {title}" + (f"  —  {info} min" if str(info)!="-" else "") + "\n"
                self.alerts_box.insert("end",line)
                self.alerts_box.see("end")
                self.alerts_box.config(state="disabled")
                self.after(0,self._refresh_events_ui)
        self.after(400,self._poll)

    def _close(self):
        self.stop_monitoring(); self.destroy()


if __name__=="__main__":
    if not (BASE_DIR/"alert.wav").exists():
        _gen_wav()
    App().mainloop()
