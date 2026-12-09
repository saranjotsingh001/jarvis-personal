"""Single-user Windows companion. Run on the PC being controlled."""
import calendar
from datetime import date
import intelligence
import learning
import http.cookiejar
import json
import os
import re
import secrets
import subprocess
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import URLError, HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor

ORIGIN = "http://127.0.0.1:8766"
TOKEN = secrets.token_urlsafe(32)
PAGE = Path(__file__).with_name("index.html").read_text(encoding="utf-8")
APPS = {"notepad": "notepad.exe", "calculator": "calc.exe", "explorer": "explorer.exe"}
local = build_opener()
studio = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
lock = threading.Lock()
studio_url = ""
search_enabled = True


def api(client, url, data=None, origin=None):
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin
    body = json.dumps(data).encode() if data is not None else None
    with client.open(Request(url, body, headers), timeout=120) as response:
        return json.load(response)


def windows_apps():
    # Enumerate registered apps with a fixed command. User input is never shell code.
    system = Path(os.environ["WINDIR"]) / "System32"
    command = "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); ConvertTo-Json -Compress -InputObject @(Get-StartApps | Select-Object Name,AppID)"
    try:
        result = subprocess.run([str(system / "WindowsPowerShell/v1.0/powershell.exe"),
            "-NoProfile", "-NonInteractive", "-Command", command], capture_output=True,
            text=True, encoding="utf-8-sig", timeout=8, check=True)
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def open_app(name):
    name = name.strip().casefold()
    aliases = {"calander":"calendar", "calender":"calendar", "file explorer":"explorer",
               "chrome":"google chrome", "edge":"microsoft edge"}
    name = aliases.get(name, name)
    if name == "calendar":
        return "Jarvis Calendar"
    if name in APPS:
        root = Path(os.environ["WINDIR"])
        path = root / APPS[name] if name == "explorer" else root / "System32" / APPS[name]
        subprocess.Popen([str(path)])
        return "Requested " + name
    if name == "settings":
        os.startfile("ms-settings:")
        return "Requested Windows Settings"
    for variable in ("ProgramData", "APPDATA"):
        if variable not in os.environ:
            continue
        folder = Path(os.environ[variable]) / "Microsoft/Windows/Start Menu/Programs"
        for shortcut in folder.rglob("*.lnk"):
            if shortcut.stem.casefold() == name:
                os.startfile(shortcut)
                return "Requested " + shortcut.stem
    apps = windows_apps()
    for item in apps:
        if item["Name"].casefold() == name:
            subprocess.Popen([str(Path(os.environ["WINDIR"]) / "explorer.exe"),
                              "shell:AppsFolder" + chr(92) + item["AppID"]])
            return "Requested " + item["Name"]
    matches = sorted({item["Name"] for item in apps if name in item["Name"].casefold()})
    if matches:
        return "Try the full app name: " + ", ".join(matches[:6])
    return "Could not find " + name + " in the Windows Start menu. Try its installed name."


def task(prompt, allow_plan=True):
    prompt = " ".join(prompt.split()).strip()
    prompt = re.sub(r"^hey[, ]+jarvis[, ]+", "", prompt, flags=re.I)
    if prompt.lower() == "learning status":
        return learning.status()
    match = re.fullmatch(r"(?:write|save) (.+?) (?:in|as|to) ([\w -]{1,70}\.txt)", prompt, re.I | re.S)
    if match:
        folder = Path.home() / "Jarvis Notes"
        folder.mkdir(exist_ok=True)
        path = folder / match[2]
        with path.open("x", encoding="utf-8") as f:
            f.write(match[1])
        return str(path)
    match = re.fullmatch(r"(?:make|create) (\d+) clips? from (https://\S+)", prompt, re.I)
    if match or prompt.lower() == "list projects":
        if not studio_url:
            raise ValueError("Connect Clipswise first.")
        if match:
            result = api(studio, studio_url + "/api/jobs", {"count": int(match[1]), "url": match[2]}, studio_url)
            return "Queued Clipswise project " + result["id"]
        return json.dumps(api(studio, studio_url + "/api/jobs"), indent=2, ensure_ascii=False)
    if prompt.lower() in {"volume up", "volume down", "mute volume", "play pause"}:
        import ctypes
        keycode = {"volume up":175, "volume down":174, "mute volume":173, "play pause":179}[prompt.lower()]
        ctypes.windll.user32.keybd_event(keycode, 0, 0, 0)
        ctypes.windll.user32.keybd_event(keycode, 0, 2, 0)
        return "Sent " + prompt
    app = re.fullmatch(r"(?:please )?(?:open|launch|start) (?:the )?(.{1,100}?)\s*[.!?]?", prompt, re.I)
    if app and not re.search(r"\s(?:and|then)\s", app[1], re.I):
        return open_app(app[1])
    if allow_plan and (intelligence.key or prompt.lower().startswith("search google ")):
        return intelligence.answer(prompt, search_enabled)
    if not allow_plan:
        raise ValueError("Unsupported action in plan")
    base = os.environ.get("JARVIS_API", "http://127.0.0.1:8000/v1")
    model = os.environ.get("JARVIS_MODEL") or api(local, base + "/models")["data"][0]["id"]
    instruction = (
        "For requested actions return only a JSON array of up to six commands. "
        "Commands supported: Open calculator, Open notepad, Open explorer, "
        "Write CONTENT as NAME.txt, List projects, Make N clips from HTTPS_URL. "
        "Use only URLs supplied by the user. For questions or unsupported tasks "
        "give a plain text answer. Never claim to have performed an action."
    )
    instruction += "\n" + learning.guidance(prompt, model)
    result = api(local, base + "/chat/completions", {"model":model, "messages":[
        {"role":"system","content":instruction}, {"role":"user","content":prompt}
    ], "stream":False})
    reply = result["choices"][0]["message"]["content"].strip()
    try:
        actions = json.loads(reply)
    except ValueError:
        return reply
    if not isinstance(actions, list) or not 1 <= len(actions) <= 6:
        return reply
    completed = []
    for action in actions:
        try:
            if not isinstance(action, str) or any(url not in prompt.split() for url in re.findall(r"https://\S+", action)):
                raise ValueError("Use the exact video URL in your prompt.")
            completed.append(task(action, allow_plan=False))
        except Exception as error:
            completed.append("Stopped: " + str(error))
            break
    return "\n".join(completed)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, mime="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "SAMEORIGIN" if self.path == "/calendar" else "DENY")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        if self.headers.get("Host") != urlsplit(ORIGIN).netloc:
            return self.reply(404, "Unknown page")
        if self.path == "/calendar":
            today = date.today()
            month = calendar.HTMLCalendar().formatmonth(today.year, today.month)
            return self.reply(200, "<!doctype html><title>Jarvis Calendar</title><style>body{font:1.4rem system-ui;background:#101917;color:white}table{margin:12vh auto;text-align:center}td,th{padding:.5em}</style>" + month, "text/html")
        if self.path != "/":
            return self.reply(404, "Unknown page")
        self.reply(200, PAGE.replace("__TOKEN__", TOKEN), "text/html")

    def do_POST(self):
        global studio_url, search_enabled
        if self.headers.get("Origin") != ORIGIN or self.headers.get("X-Jarvis") != TOKEN:
            return self.reply(403, "Local console required")
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 32768:
                return self.reply(413, "Request too large")
            data = json.loads(self.rfile.read(size))
            with lock:
                if self.path == "/learn":
                    learning.remember(data["prompt"], data["correction"])
                    result = "Correction saved for similar local-model prompts."
                elif self.path == "/settings":
                    if data.get("key"):
                        intelligence.key = data["key"].strip()
                        intelligence.history.clear()
                    search_enabled = bool(data.get("search", True))
                    result = "AI settings applied for this session."
                elif self.path == "/connect":
                    url = urlsplit(data["url"].strip())
                    if url.scheme != "https" or not url.hostname or url.username or url.password or url.path.strip("/") or url.query or url.fragment:
                        raise ValueError("Enter the HTTPS homepage of your Clipswise site.")
                    origin = "https://" + url.netloc
                    client = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
                    api(client, origin + "/api/account/login", {"email":data["email"], "password":data["password"]}, origin)
                    global studio
                    studio, studio_url = client, origin
                    result = "Connected to Clipswise"
                elif self.path == "/run":
                    result = task(data["prompt"])
                else:
                    return self.reply(404, "Unknown action")
            self.reply(200, result)
        except HTTPError as error:
            self.reply(400, f"The service returned HTTP {error.code}.")
        except URLError:
            self.reply(503, "The requested service is offline. Calendar and desktop app commands still work locally.")
        except Exception as error:
            self.reply(400, str(error))


if __name__ == "__main__":
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 8766), Handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    ORIGIN = f"http://127.0.0.1:{server.server_port}"
    print("Jarvis Desktop - Calendar update | Open " + ORIGIN, flush=True)
    threading.Thread(target=learning.monitor,args=(api,local),daemon=True).start()
    webbrowser.open(ORIGIN)
    server.serve_forever()
