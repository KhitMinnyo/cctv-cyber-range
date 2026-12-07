from contextlib import asynccontextmanager
import hmac
from pathlib import Path
import re
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from .camera_config import camera_by_id, load_cameras, nvr_control_password
from .nvr_engine import NvrEngine
from .nvr_models import RecordingPolicyInput
from .nvr_store import NvrStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = NvrEngine(NvrStore(), load_cameras())
    await engine.start()
    app.state.engine = engine
    try:
        yield
    finally:
        await engine.stop()


app = FastAPI(title="CCTV NVR Service", version="0.1.0", lifespan=lifespan)


def engine() -> NvrEngine:
    return app.state.engine


def require_internal_token(x_nvr_token: Optional[str] = Header(default=None)):
    expected = nvr_control_password()
    if not x_nvr_token or not hmac.compare_digest(x_nvr_token, expected):
        raise HTTPException(status_code=401, detail="Invalid NVR service token")


@app.get("/health")
def health():
    return {"status": "ok", "service": "nvr"}


@app.get("/status", dependencies=[Depends(require_internal_token)])
def status(service: NvrEngine = Depends(engine)):
    return service.status()


@app.get("/storage", dependencies=[Depends(require_internal_token)])
def storage(service: NvrEngine = Depends(engine)):
    return service.storage()


@app.get("/recordings", dependencies=[Depends(require_internal_token)])
def recordings(
    camera_id: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    limit: int = Query(default=500, ge=1, le=1000),
    service: NvrEngine = Depends(engine),
):
    if camera_id and not camera_by_id(camera_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    return service.recordings(camera_id.upper() if camera_id else None, start, end, limit)


@app.get("/recordings/{recording_id}", dependencies=[Depends(require_internal_token)])
def recording(recording_id: str, service: NvrEngine = Depends(engine)):
    result = service.recording(recording_id)
    if not result:
        raise HTTPException(status_code=404, detail="Recording not found")
    return result


@app.get("/recordings/{recording_id}/media", dependencies=[Depends(require_internal_token)])
def recording_media(recording_id: str, request: Request, service: NvrEngine = Depends(engine)):
    result = service.recording(recording_id)
    if not result or result["status"] != "completed":
        raise HTTPException(status_code=404, detail="Completed recording not found")
    path = service.file_for(result)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Recording media is missing")
    size = path.stat().st_size
    start, end = 0, size - 1
    status_code = 200
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
    range_header = request.headers.get("range")
    if range_header:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
        if not match or not any(match.groups()):
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        first, last = match.groups()
        if first:
            start = int(first)
            end = int(last) if last else size - 1
        else:
            length = int(last)
            start = max(0, size - length)
        if start >= size or end < start:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        end = min(end, size - 1)
        status_code = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    length = end - start + 1
    headers["Content-Length"] = str(length)

    def file_chunks():
        with path.open("rb") as recording_file:
            recording_file.seek(start)
            remaining = length
            while remaining:
                chunk = recording_file.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(file_chunks(), status_code=status_code, media_type="video/mp4", headers=headers)


@app.put("/cameras/{camera_id}/policy", dependencies=[Depends(require_internal_token)])
async def update_policy(camera_id: str, policy: RecordingPolicyInput, service: NvrEngine = Depends(engine)):
    if not camera_by_id(camera_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    return await service.set_policy(camera_id.upper(), policy.model_dump())


@app.get("/cameras/{camera_id}/snapshot", dependencies=[Depends(require_internal_token)])
async def snapshot(camera_id: str, service: NvrEngine = Depends(engine)):
    try:
        path: Path = await service.snapshot(camera_id.upper())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Camera not found") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
