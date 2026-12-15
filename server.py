"""RAYDEN Universal Animation MCP — Stage 3 control-plane foundation.
Accepts and stores animation jobs. It does NOT render video yet.
"""
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

DATA_DIR = Path(os.getenv("RAYDEN_DATA_DIR", "./rayden_data"))
DB_PATH = DATA_DIR / "rayden_jobs.sqlite3"
mcp = FastMCP("RAYDEN Universal Animation MCP",
              host="0.0.0.0", port=int(os.getenv("PORT", "8000")))

STYLES = [
    {"id": "roblox_3d", "name": "Roblox 3D", "engine": "3d", "status": "adapter_planned"},
    {"id": "anime_2d", "name": "Anime 2D", "engine": "2d", "status": "adapter_planned"},
    {"id": "miniature_3d", "name": "Miniature 3D", "engine": "3d", "status": "adapter_planned"},
    {"id": "colored_stickman", "name": "Colored Stickman", "engine": "2d", "status": "adapter_planned"},
    {"id": "flat_2d_cartoon", "name": "Flat 2D Cartoon", "engine": "2d", "status": "adapter_planned"},
    {"id": "silhouette", "name": "Silhouette Animation", "engine": "2d", "status": "adapter_planned"},
    {"id": "whiteboard", "name": "Whiteboard Doodle", "engine": "2d", "status": "adapter_planned"},
    {"id": "motion_comic", "name": "Motion Comic", "engine": "2d", "status": "adapter_planned"},
]

def now():
    return datetime.now(timezone.utc).isoformat()

def db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS jobs (
        job_id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
        style_id TEXT NOT NULL, aspect_ratio TEXT NOT NULL,
        duration_seconds INTEGER, project_json TEXT NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        renderer_status TEXT NOT NULL, preview_url TEXT, video_url TEXT
    )""")
    conn.commit()
    return conn

def required(value, field, maximum):
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{field} wajib diisi.")
    if len(value) > maximum:
        raise ValueError(f"{field} maksimal {maximum} karakter.")
    return value

@mcp.tool()
def health_check() -> dict[str, Any]:
    """Check MCP and database readiness."""
    with db() as conn:
        conn.execute("SELECT 1").fetchone()
    return {"service": "RAYDEN", "status": "online",
            "database": "ready", "renderer": "not_connected"}

@mcp.tool()
def list_animation_styles() -> dict[str, Any]:
    """List available style IDs and adapter implementation status."""
    return {"styles": STYLES,
            "note": "Pilihan gaya sudah terdaftar; adapter render belum dibuat."}

@mcp.tool()
def submit_animation_job(
    title: str,
    story: str,
    style_id: str = "roblox_3d",
    aspect_ratio: str = "9:16",
    voiceover_text: str = "",
    duration_seconds: int = 60,
    language: str = "id",
    subtitles: bool = True,
    music_and_sfx: bool = True,
) -> dict[str, Any]:
    """Save a universal animation job; rendering waits for a connected renderer."""
    title = required(title, "title", 160)
    story = required(story, "story", 100000)
    if style_id not in [s["id"] for s in STYLES]:
        raise ValueError("style_id tidak dikenal. Panggil list_animation_styles.")
    if aspect_ratio not in ("9:16", "16:9", "1:1"):
        raise ValueError("aspect_ratio harus 9:16, 16:9, atau 1:1.")
    if not isinstance(duration_seconds, int) or not 1 <= duration_seconds <= 7200:
        raise ValueError("duration_seconds harus bilangan bulat 1–7200.")
    if len(voiceover_text) > 100000:
        raise ValueError("voiceover_text maksimal 100000 karakter.")

    job_id = "rayden_" + uuid.uuid4().hex[:12]
    timestamp = now()
    project = {
        "schema_version": "1.0",
        "project_id": job_id,
        "title": title,
        "story": story,
        "voiceover": {"text": voiceover_text, "language": language},
        "style": {"id": style_id},
        "video": {"aspect_ratio": aspect_ratio,
                  "duration_seconds": duration_seconds, "format": "mp4"},
        "production": {
            "character_consistency": True, "environment_consistency": True,
            "multi_scene_storyboard": True, "multi_camera": True,
            "camera_motion": True, "subtitles": bool(subtitles),
            "music_and_sfx": bool(music_and_sfx)
        },
        "renderer": {"status": "not_connected"}
    }
    with db() as conn:
        conn.execute("""INSERT INTO jobs
            (job_id,title,status,style_id,aspect_ratio,duration_seconds,
             project_json,created_at,updated_at,renderer_status)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (job_id,title,"waiting_for_renderer",style_id,aspect_ratio,
             duration_seconds,json.dumps(project, ensure_ascii=False),
             timestamp,timestamp,"not_connected"))
    return {"job_id": job_id, "status": "waiting_for_renderer",
            "saved": True, "renderer_status": "not_connected",
            "message": "Spesifikasi tersimpan. MP4 belum dibuat karena mesin render belum terhubung."}

@mcp.tool()
def check_job_status(job_id: str) -> dict[str, Any]:
    """Check the status of an animation job."""
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if row is None:
        return {"job_id": job_id, "found": False}
    result = dict(row)
    result.pop("project_json", None)
    return result

@mcp.tool()
def get_job_specification(job_id: str) -> dict[str, Any]:
    """Retrieve the complete normalized project specification."""
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if row is None:
        return {"job_id": job_id, "found": False}
    result = dict(row)
    result["project"] = json.loads(result.pop("project_json"))
    return result

@mcp.tool()
def list_recent_jobs(limit: int = 10) -> dict[str, Any]:
    """List the latest animation jobs."""
    if not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ValueError("limit harus 1–50.")
    with db() as conn:
        rows = conn.execute("""SELECT job_id,title,status,style_id,aspect_ratio,
            created_at,renderer_status FROM jobs ORDER BY created_at DESC LIMIT ?""",
            (limit,)).fetchall()
    return {"jobs": [dict(row) for row in rows], "count": len(rows)}

@mcp.tool()
def get_render_preview(job_id: str) -> dict[str, Any]:
    """Return a preview URL if a render worker has created one."""
    with db() as conn:
        row = conn.execute("SELECT status,preview_url,renderer_status FROM jobs WHERE job_id=?",
                           (job_id,)).fetchone()
    if row is None:
        return {"job_id": job_id, "found": False, "preview_url": None}
    return {"job_id": job_id, "found": True, **dict(row)}

@mcp.tool()
def download_final_video(job_id: str) -> dict[str, Any]:
    """Return the final MP4 URL if rendering has completed."""
    with db() as conn:
        row = conn.execute("SELECT status,video_url,renderer_status FROM jobs WHERE job_id=?",
                           (job_id,)).fetchone()
    if row is None:
        return {"job_id": job_id, "found": False, "video_url": None}
    return {"job_id": job_id, "found": True, **dict(row)}

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
    
