"""FastAPI app: REST API + live WebSocket. Run: python -m cockpit"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
import csv
import io

from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import __author__, __build__, __version__
from .mqtt_bridge import MqttBridge
from .parser import parse
from .ratewatch import RateWatch
from .settings import Settings
from .store import Store

log = logging.getLogger("cockpit")

BATCH_MAX = 500          # rows per transaction
BATCH_WAIT_S = 0.5       # max delay before a batch is written


class Hub:
    """Owns store, MQTT bridge, rate watch and connected browsers."""

    def __init__(self, settings: Settings, store: Store | None = None):
        self.s = settings
        self.store = store or Store(settings.db_path)
        self.rw = RateWatch(settings.rate_min_per_min, settings.rate_factor,
                            settings.repeat_threshold, settings.repeat_window_s, settings.rate_ignore)
        self.queue: asyncio.Queue = asyncio.Queue()
        self.clients: set[WebSocket] = set()
        self.bridge: MqttBridge | None = None
        self.started = time.time()
        self._tasks: list[asyncio.Task] = []
        self._purged_day = ""

    # ---- lifecycle ----
    async def start(self, with_mqtt: bool = True) -> None:
        loop = asyncio.get_running_loop()
        self._tasks = [asyncio.create_task(self._consume()), asyncio.create_task(self._minute())]
        if with_mqtt:
            self.bridge = MqttBridge(self.s, loop, self.queue)
            self.bridge.start()

    async def stop(self) -> None:
        if self.bridge:
            self.bridge.stop()
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await t
        self.store.close()

    @property
    def connected(self) -> bool:
        return bool(self.bridge and self.bridge.connected)

    # ---- pipeline ----
    async def _consume(self) -> None:
        while True:
            batch = [await self.queue.get()]
            deadline = time.monotonic() + BATCH_WAIT_S
            while len(batch) < BATCH_MAX:
                timeout = deadline - time.monotonic()
                if timeout <= 0:
                    break
                try:
                    batch.append(await asyncio.wait_for(self.queue.get(), timeout))
                except asyncio.TimeoutError:
                    break
            try:
                await self._handle(batch)
            except Exception:  # never let one bad batch kill the pipeline
                log.exception("batch failed")

    async def _handle(self, batch: list[tuple]) -> None:
        msgs, events = [], []
        for item in batch:
            if item[0] == "msg":
                _, src, payload, ts = item
                msgs.append(parse(payload, src, ts))
            elif item[0] == "conn":
                _, event, detail, ts = item
                self.store.add_connection_event(event, detail, ts)
                events.append({"type": "conn", "event": event, "detail": detail, "ts": ts})
        if msgs:
            ids = await asyncio.to_thread(self.store.add_messages, msgs)
            for m, i in zip(msgs, ids):
                m["id"] = i
                for a in self.rw.observe(m["topic"], m["message"], m["recv_ts"]):
                    events.append({"type": "alert", **a})
            events.append({"type": "msgs", "items": msgs})
        for e in events:
            await self.broadcast(e)

    async def _minute(self) -> None:
        while True:
            await asyncio.sleep(60)
            for a in self.rw.tick_minute(time.time()):
                await self.broadcast({"type": "alert_end", **a})
            await self.broadcast({"type": "rate", **self.rw.snapshot(time.time())})
            today = time.strftime("%Y-%m-%d")
            if today != self._purged_day:           # once a day
                self._purged_day = today
                await asyncio.to_thread(self.store.purge_older_than, self.s.retention_days)

    async def broadcast(self, data: dict) -> None:
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    # ---- stats ----
    def connection_stats(self, window_s: float = 86400) -> dict:
        now = time.time()
        events = list(reversed(self.store.connection_events(since=now - window_s)))
        drops = sum(1 for e in events if e["event"] == "DISCONNECTED")
        offline, down_since, longest = 0.0, None, 0.0
        for e in events:
            if e["event"] == "DISCONNECTED" and down_since is None:
                down_since = e["ts"]
            elif e["event"] == "CONNECTED" and down_since is not None:
                d = e["ts"] - down_since
                offline += d; longest = max(longest, d); down_since = None
        if down_since is not None:
            d = now - down_since
            offline += d; longest = max(longest, d)
        return {"connected": self.connected, "broker": f"{self.s.mqtt_host}:{self.s.mqtt_port}",
                "uptime_s": round(now - self.started), "drops_24h": drops,
                "offline_s_24h": round(offline), "longest_offline_s": round(longest),
                "events": events[-50:]}


class PublishIn(BaseModel):
    topic: str = Field(min_length=1, max_length=512)
    payload: str = Field(max_length=65536)
    retain: bool = False
    qos: int = Field(0, ge=0, le=2)


def create_app(settings: Settings | None = None, *, with_mqtt: bool = True, store: Store | None = None) -> FastAPI:
    settings = settings or Settings.load()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        hub = Hub(settings, store)
        app.state.hub = hub
        await hub.start(with_mqtt=with_mqtt)
        log.info("MQTT Cockpit %s — designed by %s", __version__, __author__)
        yield
        await hub.stop()

    app = FastAPI(title="MQTT Cockpit", version=__version__, lifespan=lifespan,
                  description=f"Designed by {__author__}")

    def hub() -> Hub:
        return app.state.hub

    @app.get("/api/version")
    def version():
        return {"name": "MQTT Cockpit", "version": __version__, "build": __build__, "designed_by": __author__}

    @app.get("/api/messages")
    def messages(topic: str | None = None, source: str | None = None, q: str | None = None,
                 since: float | None = None, until: float | None = None,
                 before_id: int | None = None, limit: int = 200):
        return hub().store.query(topic=topic, source=source, q=q, since=since, until=until,
                                 before_id=before_id, limit=limit)

    @app.get("/api/export.csv")
    def export_csv(topic: str | None = None, source: str | None = None, q: str | None = None,
                   since: float | None = None, until: float | None = None, limit: int = 2000):
        rows = hub().store.query(topic=topic, source=source, q=q, since=since, until=until, limit=limit)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Timestamp", "From", "Topic", "Message"])
        for r in reversed(rows):
            w.writerow([time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(r["ts"])), r["source"], r["topic"], r["message"]])
        name = time.strftime("mqtt_cockpit_%Y%m%d_%H%M.csv")
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f"attachment; filename={name}"})

    @app.get("/api/topics")
    def topics(since: float | None = None):
        return hub().store.topics(since)

    @app.get("/api/stats")
    def stats():
        h = hub()
        return {**h.connection_stats(), "total_messages": h.store.count(),
                "subscriptions": h.s.topics, "version": __version__}

    @app.get("/api/ratewatch")
    def ratewatch():
        return hub().rw.snapshot(time.time())

    @app.get("/api/sent")
    def sent(limit: int = 100):
        return hub().store.sent_log(limit)

    @app.post("/api/publish")
    def publish(p: PublishIn):
        h = hub()
        try:
            if not h.bridge:
                raise RuntimeError("MQTT disabled")
            h.bridge.publish(p.topic, p.payload, p.retain, p.qos)
        except RuntimeError as e:
            h.store.add_sent(p.topic, p.payload, False, str(e))
            raise HTTPException(503, str(e))
        h.store.add_sent(p.topic, p.payload, True)
        return {"ok": True}

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        h = hub()
        await websocket.accept()
        h.clients.add(websocket)
        await websocket.send_json({"type": "hello", "version": __version__,
                                   "connected": h.connected, **h.rw.snapshot(time.time())})
        try:
            while True:
                await websocket.receive_text()   # keepalive / future commands
        except WebSocketDisconnect:
            pass
        finally:
            h.clients.discard(websocket)

    @app.get("/", response_class=HTMLResponse)
    def index():
        page = Path(__file__).parent / "web" / "index.html"
        if page.exists():
            return page.read_text(encoding="utf-8")
        return (f"<h1>MQTT Cockpit {__version__}</h1><p>Backend is running. Web UI file missing. "
                f"Try the <a href='/docs'>API docs</a>.</p><p><i>Designed by {__author__}</i></p>")

    return app
