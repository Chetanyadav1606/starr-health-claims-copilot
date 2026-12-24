"""Runs the app on a host whose disk is wiped at every restart.

Start:   copy the newest valid database, the claim files and the policies from the private storage at /data.
Running: every 15 seconds, if something changed, save the database and new files back. Two copies are kept in turn, and
         a copy counts only when its checksum was written afterwards, so a crash in the middle loses seconds, not everything.
Stop:    save once more.
"""
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

STORE, DATA, DATASET = (Path(os.environ.get(k, d)) for k, d in (("STARR_STORE", "/data"), ("STARR_DATA_DIR", "/srv/data"), ("STARR_DATASET_DIR", "/srv/dataset")))
DB, SAVED = DATA / "starr.db", STORE / "backup"
MIN_CLAIMS = 60


def say(msg: str):
    print(f"[storage] {msg}", flush=True)


def digest(p: Path) -> str:
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stored_claims(p: Path) -> int:
    """Number of claims, or -1 if the file is not a healthy database."""
    try:
        d = sqlite3.connect(p)
        try:
            if d.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                return -1
            return d.execute("SELECT count(*) FROM claims WHERE source!='eval'").fetchone()[0]
        finally:
            d.close()
    except sqlite3.Error:
        return -1


def candidates() -> list[tuple[Path, str]]:
    """Saved copies, newest first, then the original upload."""
    found = []
    for m in SAVED.glob("slot-*.json"):
        try:
            j = json.loads(m.read_text())
            found.append((j["seq"], SAVED / j["file"], j["sha256"]))
        except (ValueError, KeyError, OSError):
            continue
    seed = STORE / "seed" / "starr.db"
    return [(p, h) for _, p, h in sorted(found, reverse=True)] + ([(seed, "")] if seed.exists() else [])


def restore() -> int:
    if not (STORE / "dataset" / "policies").is_dir():
        sys.exit(f"[storage] {STORE}/dataset/policies is missing. Is the private bucket mounted at {STORE}?")
    shutil.copytree(STORE / "dataset", DATASET, dirs_exist_ok=True)
    shutil.copytree(STORE / "files", DATA / "files", dirs_exist_ok=True)
    for src, want in candidates():
        try:
            for old in DATA.glob("starr.db*"):
                old.unlink()
            shutil.copyfile(src, DB)
            if want and digest(DB) != want:
                say(f"{src.name}: checksum differs, trying the next copy")
                continue
            n = stored_claims(DB)
            if n >= MIN_CLAIMS:
                say(f"restored {src.name} with {n} claims")
                return n
            say(f"{src.name}: only {n} claims, trying the next copy")
        except OSError as e:
            say(f"{src.name}: {type(e).__name__}, trying the next copy")
    sys.exit("[storage] no usable database copy found")


def version() -> tuple:
    d = sqlite3.connect(DB, timeout=30)
    try:
        return tuple(d.execute("SELECT (SELECT max(id) FROM audit_events), (SELECT count(*) FROM soap_events), (SELECT count(*) FROM jobs WHERE state='done')").fetchone())
    finally:
        d.close()


def save() -> None:
    SAVED.mkdir(parents=True, exist_ok=True)
    slots, seq = {n: SAVED / f"slot-{n}.json" for n in "ab"}, {}
    for k, p in slots.items():
        try:
            seq[k] = json.loads(p.read_text())["seq"]
        except (OSError, ValueError, KeyError):
            seq[k] = 0
    n = min(seq, key=seq.get)  # overwrite the older copy; counted, not timed, because the next machine's clock may differ
    for f in (DATA / "files").rglob("*"):  # files first: the database must never point at a file that was not saved
        to = STORE / "files" / f.relative_to(DATA / "files")
        if f.is_file() and not to.exists():
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, to)
    tmp = DATA / "snapshot.db"
    tmp.unlink(missing_ok=True)
    src, dst = sqlite3.connect(DB, timeout=30), sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    slots[n].unlink(missing_ok=True)  # the slot is invalid until its checksum is written again
    shutil.copyfile(tmp, SAVED / f"slot-{n}.db")
    slots[n].write_text(json.dumps({"seq": max(seq.values()) + 1, "file": f"slot-{n}.db", "sha256": digest(tmp)}))
    tmp.unlink()


def main():
    restore()
    procs = []
    if os.environ.get("STARR_LLM_BASE_URL") and shutil.which("ollama"):
        # lowest priority: a claim being read always gets the processor first
        procs.append(subprocess.Popen(["nice", "-n", "19", "ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    app = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log"],
                           env={**os.environ, "FORWARDED_ALLOW_IPS": "*"}, cwd=next(d / "backend" for d in Path(__file__).resolve().parents if (d / "backend").is_dir()))
    procs.append(app)
    stop = threading.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.set())
    last = None
    while not stop.wait(15) and app.poll() is None:
        try:
            now = version()
            if now != last:
                save()
                last = now
        except Exception as e:  # saving must never take the service down; it is tried again
            say(f"could not save: {type(e).__name__}: {e}")
    for p in reversed(procs):
        p.terminate()
    try:
        app.wait(15)
    except subprocess.TimeoutExpired:
        app.kill()
    try:
        save()
        say("saved before stopping")
    except Exception as e:
        say(f"could not save while stopping: {type(e).__name__}")
    sys.exit(0 if stop.is_set() else 1)


if __name__ == "__main__":
    main()
