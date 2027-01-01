import asyncio
import logging
import secrets
from pathlib import Path
from threading import Event
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import speakers
from .audio import STEP, FlacEncoder, Passage, Storm, Weather, encoder

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
sessions: dict[str, Passage] = {}


class Play(BaseModel):
    storm: Storm
    speaker: str | None = None


@app.middleware("http")
async def same_site(request: Request, call_next):
    if request.headers.get("sec-fetch-site") == "cross-site" and request.url.path.startswith(
        "/api/"
    ):
        return Response(status_code=403)
    return await call_next(request)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/speakers")
def devices():
    try:
        return speakers.speakers()
    except Exception as error:
        raise HTTPException(503, "Speaker discovery failed. Check network access.") from error


def find(key):
    passage = sessions.get(key)
    if not passage or passage.stopped:
        raise HTTPException(404, "Playback has ended")
    return passage


@app.post("/api/play")
async def play(data: Play):
    now = monotonic()
    for key, item in list(sessions.items()):
        if item.stopped or (not item.listeners and now - item.last_seen > 60):
            sessions.pop(key)
    if len(sessions) >= 16:
        raise HTTPException(429, "Too many active streams")
    key = secrets.token_urlsafe(24)
    passage = sessions[key] = Passage(data.storm)
    passage.connected = {"mp3": Event(), "flac": Event()}
    if data.speaker:
        try:
            await asyncio.to_thread(speakers.cast, data.speaker, key, passage)
        except speakers.CastError as error:
            passage.stopped = True
            logging.getLogger(__name__).warning("Cast playback: %s", error)
            raise HTTPException(502, str(error)) from error
        except Exception as error:
            passage.stopped = True
            logging.getLogger(__name__).warning(
                "Could not start Cast playback: %s", type(error).__name__
            )
            raise HTTPException(
                502, "Could not connect. Check the speaker and stream address."
            ) from error
    return {"id": key}


@app.put("/api/play/{key}")
async def change(key: str, storm: Storm):
    find(key).update(storm)
    return {"duration": storm.duration}


@app.get("/api/play/{key}")
async def status(key: str):
    item = find(key)
    storm, position, left = item.state(monotonic())
    if left <= 0 or (not item.listeners and monotonic() - item.last_seen > 30):
        raise HTTPException(404, "Playback has ended")
    return storm.model_copy(update={"position": position, "sleep": left if storm.sleep else 0})


@app.get("/api/play/{key}/lightning")
async def lightning(key: str):
    item = find(key)
    now = monotonic()
    if not item.listeners and now - item.last_seen > 30:
        raise HTTPException(404, "Playback has ended")
    return {
        "next": max(0.5, min(12, item.next_strike - now + 0.15)),
        "strikes": [
            {"age": now - s.at, "x": s.x, "y": s.y}
            for s in item.strikes
            if 0 <= now - s.at < 40
        ],
    }


@app.delete("/api/play/{key}")
async def stop(key: str):
    find(key).stopped = True
    return {"stopped": True}


async def generate(item, extension):
    item.listeners += 1
    try:
        weather = await asyncio.to_thread(Weather)
        codec = FlacEncoder() if extension == "flac" else encoder()
        scheduled = monotonic()
        while not item.stopped:
            storm, position, left = item.state(scheduled)
            if left <= 0:
                break
            arrivals = item.lightning(scheduled, storm, position)
            pcm = await asyncio.to_thread(weather.block, storm, position, left, arrivals)
            chunk = codec.encode(pcm)
            if chunk:
                item.connected[extension].set()
                yield bytes(chunk)
            scheduled = max(scheduled + STEP, monotonic())
            lead = 2.5 if extension == "flac" else 1
            await asyncio.sleep(max(0, scheduled - monotonic() - lead))
        yield bytes(codec.flush())
    finally:
        item.listeners -= 1
        item.last_seen = monotonic()


@app.api_route("/stream/{key}.{extension}", methods=["GET", "HEAD", "OPTIONS"])
async def stream(key: str, extension: str, request: Request):
    types = {"mp3": "audio/mpeg", "flac": "audio/flac"}
    if extension not in types:
        raise HTTPException(404)
    item = find(key)
    headers = {
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
        "Access-Control-Allow-Headers": "Range, Content-Type, Accept-Encoding",
        "Accept-Ranges": "none",
        "X-Accel-Buffering": "no",
    }
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=headers)
    if request.method == "HEAD":
        return StreamingResponse(iter(()), media_type=types[extension], headers=headers)
    if item.listeners >= 3:
        raise HTTPException(429)
    return StreamingResponse(
        generate(item, extension), media_type=types[extension], headers=headers
    )


dist = Path(__file__).resolve().parent.parent / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
