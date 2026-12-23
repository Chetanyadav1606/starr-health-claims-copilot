"""Run the app on this computer and give it a public HTTPS address. Stop it with Ctrl+C.

1. Tailscale Funnel, if Tailscale is installed and signed in: a permanent address, and the encryption ends on this computer.
2. Otherwise a Cloudflare quick tunnel: no account, but the address changes whenever the tunnel restarts.

An address is announced only after it has answered from the internet. It is also written to data/public_url.txt.
The app and the tunnel are restarted if they stop, and the computer is kept awake while this runs."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA, PORT = ROOT / "data", 8000
EXE = DATA / "tools" / "cloudflared.exe"
URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
LOCAL = f"http://127.0.0.1:{PORT}"
TAILSCALE = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"


def healthy(base: str, timeout=8) -> bool:
    try:
        req = urllib.request.Request(base + "/api/health", headers={"User-Agent": "starr-monitor"})
        return urllib.request.urlopen(req, timeout=timeout).status == 200
    except Exception:
        return False


def say(msg: str):
    line = f"{time.strftime('%d %b %H:%M:%S')}  {msg}"
    print(line, flush=True)
    with open(DATA / "public.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def start_app():
    env = {**os.environ, "STARR_ENV": "production", "STARR_EVAL_ALLOW_PRIVATE_HOSTS": "false"}
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
                         cwd=ROOT / "backend", env=env, stdout=open(DATA / "server.log", "a"), stderr=subprocess.STDOUT)
    for _ in range(60):
        if healthy(LOCAL, 2):
            say("App is running")
            return p
        time.sleep(1)
    say("App did not start. See data/server.log")
    return p


def announce(url: str) -> bool:
    """New names need a moment in DNS. Asking too early makes the router remember "does not exist", so wait first."""
    time.sleep(15)
    for _ in range(8):
        if healthy(url, 10):
            (DATA / "public_url.txt").write_text(url)
            say(f"PUBLIC ADDRESS, tested: {url}")
            return True
        time.sleep(10)
    say(f"{url} does not answer from the internet, so it is not used")
    return False


def start_funnel() -> str | None:
    if not Path(TAILSCALE).exists():
        return None
    try:
        me = json.loads(subprocess.run([TAILSCALE, "status", "--json"], capture_output=True, text=True, timeout=20).stdout or "{}")
        if me.get("BackendState") != "Running":
            say("Tailscale is installed but not signed in")
            return None
        r = subprocess.run([TAILSCALE, "funnel", "--bg", str(PORT)], capture_output=True, text=True, timeout=40)
        if r.returncode:
            say("Tailscale Funnel said: " + (r.stderr or r.stdout).strip()[:400])
            return None
    except subprocess.TimeoutExpired:  # it waits when Funnel must first be allowed on the website
        say("Tailscale Funnel must be allowed once. Run this and open the link it shows: tailscale funnel 8000")
        return None
    url = "https://" + me["Self"]["DNSName"].rstrip(".")
    return url if announce(url) else None


def start_tunnel():
    """Returns (process or None, address or None). Tailscale runs as a service, so it has no process here."""
    (DATA / "public_url.txt").unlink(missing_ok=True)
    if url := start_funnel():
        return None, url
    log = DATA / "tunnel.log"
    log.unlink(missing_ok=True)
    p = subprocess.Popen([str(EXE), "tunnel", "--no-autoupdate", "--url", LOCAL, "--logfile", str(log)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", log.read_text(errors="ignore")) if log.exists() else None
        if m:
            if announce(m[0]):
                return p, m[0]
            break
        if p.poll() is not None:
            break
        time.sleep(1)
    stop(p)
    say("No public address yet. Trying again in 2 minutes")
    time.sleep(120)
    return None, None


def stop(p):
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()


def main():
    if not EXE.exists():
        EXE.parent.mkdir(parents=True, exist_ok=True)
        say("Downloading cloudflared from Cloudflare's GitHub releases")
        part = EXE.with_suffix(".part")
        urllib.request.urlretrieve(URL, part)
        part.rename(EXE)
    if healthy(LOCAL, 2):
        sys.exit(f"Something already runs on port {PORT}. Close it first.")
    if os.name == "nt":  # no sleep while this window is open; Windows settings are not changed
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    app, (tunnel, url) = start_app(), start_tunnel()
    app_bad = net_bad = 0
    try:
        while True:
            time.sleep(20)
            app_bad = 0 if healthy(LOCAL) else app_bad + 1
            if app.poll() is not None or app_bad >= 6:
                say("App stopped answering; restarting it")
                stop(app)
                app, app_bad = start_app(), 0
            # a tunnel recovers by itself after a short network loss and keeps its address, so be patient
            net_bad = 0 if url and healthy(url, 15) else net_bad + 1
            if url is None or (tunnel and tunnel.poll() is not None) or net_bad >= 45:
                if url:
                    say("The public address stopped answering; starting again")
                stop(tunnel)
                (tunnel, url), net_bad = start_tunnel(), 0
    except KeyboardInterrupt:
        say("Stopping")
    finally:
        stop(tunnel)
        stop(app)


if __name__ == "__main__":
    main()
