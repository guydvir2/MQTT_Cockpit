"""Self-update from git: check, update (pull + restart), roll back.

Flow of an update:
  1. git fetch, compare HEAD with origin/<branch>  (check)
  2. git pull --ff-only; pip install if requirements.txt changed
  3. a small helper, started OUTSIDE this process, restarts the app and waits
     for /api/version to report the new commit. If it doesn't come up within
     HEALTH_WAIT_S, the helper resets git to the previous commit and restarts
     again (automatic rollback).
State is kept in data/update_state.json so the page can show what happened.
Refuses to run when tracked files were edited locally (never overwrites edits).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HEALTH_WAIT_S = 45


def _git(*args: str, timeout: float = 60) -> str:
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"git {args[0]} failed")
    return r.stdout.strip()


def commit() -> str:
    try:
        return _git("rev-parse", "--short", "HEAD")
    except Exception:
        return ""


def _state_path(data_dir: Path) -> Path:
    return data_dir / "update_state.json"


def read_state(data_dir: Path) -> dict:
    try:
        return json.loads(_state_path(data_dir).read_text())
    except Exception:
        return {}


def _write_state(data_dir: Path, st: dict) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    _state_path(data_dir).write_text(json.dumps(st, indent=1))


def check(fetch: bool = True) -> dict:
    """What GitHub has that we don't. Never changes local files."""
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    if fetch:
        _git("fetch", "--quiet", "origin", branch, timeout=60)
    upstream = f"origin/{branch}"
    behind = int(_git("rev-list", "--count", f"HEAD..{upstream}") or 0)
    log = _git("log", "--format=%h|%cs|%s", f"HEAD..{upstream}") if behind else ""
    dirty = _git("status", "--porcelain", "--untracked-files=no")
    return {"branch": branch, "current": commit(), "latest": _git("rev-parse", "--short", upstream),
            "behind": behind, "dirty": bool(dirty), "checked": time.time(),
            "changes": [dict(zip(("commit", "date", "title"), l.split("|", 2))) for l in log.splitlines()]}


def _unit() -> str:
    """systemd unit this process runs in ('' when started by hand)."""
    try:
        cg = Path("/proc/self/cgroup").read_text().strip().split("/")[-1]
        return cg if cg.endswith(".service") else ""
    except Exception:
        return ""


_HELPER = r'''
import json, os, signal, subprocess, sys, time, urllib.request
repo, unit, pid, port, prev, target, py, state_file, wait = sys.argv[1:10]
pid, port, wait = int(pid), int(port), float(wait)

def save(**kw):
    try: st = json.load(open(state_file))
    except Exception: st = {}
    st.update(kw); json.dump(st, open(state_file, "w"), indent=1)

def restart():
    if unit:
        subprocess.run(["systemctl", "--user", "restart", unit], timeout=60)
        return
    try: os.kill(pid, signal.SIGTERM)
    except ProcessLookupError: pass
    for _ in range(50):
        try: os.kill(pid, 0); time.sleep(0.2)
        except ProcessLookupError: break
    out = open(os.path.join(os.path.dirname(state_file), "cockpit.out"), "a")
    subprocess.Popen([py, "-m", "cockpit"], cwd=repo, stdout=out, stderr=out, start_new_session=True)

def up(want):
    end = time.time() + wait
    while time.time() < end:
        try:
            v = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/version", timeout=2))
            if v.get("commit") == want: return True
        except Exception: pass
        time.sleep(1.5)
    return False

time.sleep(1)                      # let the HTTP reply reach the browser
restart()
if up(target):
    save(status="ok", finished=time.time())
else:
    subprocess.run(["git", "-C", repo, "reset", "--hard", prev])
    save(status="rolled_back", finished=time.time(),
         error=f"new version {target} did not start within {int(wait)}s - went back to {prev}")
    restart()
'''


def _launch_helper(data_dir: Path, port: int, prev: str, target: str) -> None:
    script = Path(tempfile.gettempdir()) / "cockpit_update_helper.py"
    script.write_text(_HELPER)
    unit = _unit()
    args = [str(REPO), unit, str(os.getpid()), str(port), prev, target, sys.executable,
            str(_state_path(data_dir).resolve()), str(HEALTH_WAIT_S)]
    if unit:
        # Separate transient unit, so restarting our unit doesn't kill the helper.
        cmd = ["systemd-run", "--user", "--collect", "--quiet", "--unit", f"cockpit-update-{int(time.time())}",
               sys.executable, str(script), *args]
        subprocess.run(cmd, check=True, timeout=30)
    else:
        subprocess.Popen([sys.executable, str(script), *args], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def update(data_dir: Path, port: int) -> dict:
    info = check()
    if info["dirty"]:
        raise RuntimeError("Files were changed on this machine (git status) - update refused so they aren't overwritten.")
    if not info["behind"]:
        raise RuntimeError("Already up to date.")
    prev = _git("rev-parse", "--short", "HEAD")
    _git("pull", "--ff-only", "--quiet", timeout=120)
    target = _git("rev-parse", "--short", "HEAD")
    if _git("diff", "--name-only", prev, target, "--", "requirements.txt"):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(REPO / "requirements.txt")],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            _git("reset", "--hard", prev)
            raise RuntimeError("Installing new packages failed - nothing changed:\n" + r.stderr[-400:])
    _write_state(data_dir, {"status": "updating", "prev": prev, "target": target, "started": time.time(),
                            "changes": info["changes"]})
    _launch_helper(data_dir, port, prev, target)
    return {"prev": prev, "target": target}


def rollback(data_dir: Path, port: int) -> dict:
    st = read_state(data_dir)
    prev = st.get("prev")
    if not prev:
        raise RuntimeError("No earlier version recorded.")
    if _git("status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("Files were changed on this machine - roll back refused.")
    cur = _git("rev-parse", "--short", "HEAD")
    _git("reset", "--hard", prev)
    _write_state(data_dir, {"status": "updating", "prev": cur, "target": prev, "started": time.time(),
                            "rollback": True})
    _launch_helper(data_dir, port, cur, prev)
    return {"prev": cur, "target": prev}
