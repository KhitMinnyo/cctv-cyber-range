from pathlib import Path
from typing import Literal
import os
import sys

# Publisher and API share one authoritative list of configured scene names.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(os.getenv("CAMERA_CONFIG_DIR", PROJECT_ROOT / "config"))
sys.path.insert(0, str(CONFIG_DIR))
sys.path.insert(0, str(PROJECT_ROOT / "streaming"))
from scenes import SCENE_PRESETS  # noqa: E402

from pydantic import BaseModel, ConfigDict, Field


class StreamConfiguration(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    compat_path: str
    pattern: Literal["cctv_hallway", "cctv_lobby", "cctv_parking", "cctv_warehouse", "cctv_server_room", "cctv_reception", "cctv_loading_bay", "cctv_perimeter", "cctv_office", "cctv_stairwell", "cctv_corridor", "cctv_retail"]
    hue: int = Field(ge=0, le=360)
    width: int = Field(ge=160, le=1920)
    height: int = Field(ge=120, le=1080)
    fps: int = Field(ge=1, le=30)


class StreamStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    rtsp: Literal["online", "offline", "unknown", "not_configured"]
    hls: Literal["online", "offline", "unknown", "not_configured"]
