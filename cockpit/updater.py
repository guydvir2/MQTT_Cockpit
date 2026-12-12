"""Self-update through the shared Home App Updater on the VM (Docker version).   Designed by Guy Dvir

The container has no git and no Docker access. It only asks the host service (app-updater) to:
  check     what GitHub has that we don't
  update    pull, back up, rebuild, health-check, auto-rollback if the new version doesn't come up
  rollback  go back to the version before the last update
Same function names and return shapes as the old git-based updater, so app.py and the page stay as they are.
Settings (cockpit.env, loaded by docker compose): UPDATER_TOKEN, optional UPDATER_URL.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ.get("UPDATER_URL", "http://host.docker.internal:8098/apps/mqtt-cockpit").rstrip("/")
TOKEN = os.environ.get("UPDATER_TOKEN", "")
STATUS_MAP = {"running": "updating", "done": "ok", "rolled_back": "rolled_back", "failed": "rolled_back"}


def _call(path: str, body: dict | None = None, timeout: float = 90) -> dict:
    if not TOKEN:
        raise RuntimeError("Updater not set up: UPDATER_TOKEN missing in cockpit.env")
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(URL + path, data=data, method="GET" if body is None else "POST",
                                 headers={"X-Updater-Token": TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("message", "")
        except Exception:
            msg = ""
        raise RuntimeError(msg or f"Updater answered {e.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(f"Updater not reachable ({e})") from None


def commit() -> str:
    """The commit this image was built from (baked in at build time)."""
    return os.environ.get("BUILD_COMMIT", "")


def read_state(data_dir: Path) -> dict:
    """Last update, in the page's words: updating | ok | rolled_back."""
    try:
        s = _call("/status", timeout=5)
    except Exception:
        return {}
    if s.get("state") in (None, "idle"):
        return {}
    st = {"status": STATUS_MAP.get(s["state"], s["state"]), "prev": s.get("prev", ""),
          "started": s.get("started"), "finished": s.get("finished"), "rollback": "rollback" in s.get("branch", "")}
    if s["state"] in ("rolled_back", "failed"):
        tail = [l for l in s.get("log", []) if l.strip()]
        st["error"] = ("Update failed - " if s["state"] == "failed" else "New version did not start - went back. ") + \
                      (tail[-1] if tail else "")
    return st


def check(fetch: bool = True) -> dict:
    """What GitHub has that we don't. Never changes anything."""
    info = _call("/check" + ("" if fetch else "?fetch=0"))
    info.pop("ok", None)
    info.pop("app", None)
    return info


def update(data_dir: Path, port: int) -> dict:
    info = check()
    if info.get("dirty"):
        raise RuntimeError("Files were changed on the VM (git status) - update refused so they aren't overwritten.")
    if not info.get("behind"):
        raise RuntimeError("Already up to date.")
    _call("/update", {})
    return {"prev": info.get("current", ""), "target": info.get("latest", "")}


def rollback(data_dir: Path, port: int) -> dict:
    prev = _call("/status", timeout=5).get("prev", "")
    _call("/rollback", {})
    return {"prev": commit(), "target": prev}
