import os
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import database
import downloader

app = FastAPI(title="YouTube Music Playlist Downloader")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve downloaded files
DOWNLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
app.mount("/files", StaticFiles(directory=DOWNLOAD_DIR), name="files")


class PlaylistRequest(BaseModel):
    url: str
    quality: str | None = "standard"
    output_format: str | None = "m4a"


class SubscriptionRequest(BaseModel):
    playlist_id: str
    playlist_title: str
    channel_id: str | None = None
    channel_url: str | None = None


class TrackMetadata(BaseModel):
    artist: str | None = None
    album: str | None = None
    track_title: str | None = None


class TrackSelect(BaseModel):
    track_ids: list[int]


@app.on_event("startup")
def startup():
    database.init_db()
    downloader.resume_interrupted()


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/playlist")
def get_playlist(req: PlaylistRequest):
    try:
        title, tracks = downloader.fetch_playlist(req.url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Persist each track as a pending download
    playlist_id = req.url
    saved = []
    for idx, track in enumerate(tracks):
        row = database.add_track(
            playlist_id=playlist_id,
            track_index=idx,
            track_title=track["title"],
            video_id=track["video_id"],
            track_url=track["url"],
            artist=track.get("artist"),
            album=track.get("album"),
            thumbnail_url=track.get("thumbnail"),
            quality=req.quality,
            output_format=req.output_format,
        )
        saved.append(dict(row))
    return {
        "playlist_id": playlist_id,
        "playlist_title": title,
        "tracks": saved,
    }


@app.post("/api/playlist/subscribe")
def subscribe_to_playlist(req: SubscriptionRequest):
    row = database.add_subscription(
        playlist_id=req.playlist_id,
        playlist_title=req.playlist_title,
        channel_id=req.channel_id,
        channel_url=req.channel_url,
    )
    return dict(row)


@app.get("/api/downloads")
def list_downloads(playlist_id: str | None = None, status: str | None = None):
    rows = database.list_downloads(playlist_id=playlist_id, status=status)
    return [dict(r) for r in rows]


@app.post("/api/downloads/start")
def start_downloads(select: TrackSelect, background: BackgroundTasks):
    started = []
    for did in select.track_ids:
        row = database.get_download(did)
        if not row:
            continue
        if row["status"] in ("downloading", "completed"):
            continue
        downloader.start_download(did)
        started.append(did)
    return {"started": started}


@app.post("/api/downloads/schedule/{scheduled_time}")
def schedule_downloads_at(scheduled_time: str, select: TrackSelect):
    """Schedule selected downloads at given ISO time."""
    schedule_row = database.add_schedule(select.track_ids, scheduled_time)
    downloader.start_scheduler()
    return {"id": schedule_row["id"], "status": "scheduled"}


@app.get("/api/downloads/schedules")
def list_schedules_route(status: str | None = None):
    rows = database.list_schedules(status=status)
    return [dict(r) for r in rows]


@app.on_event("startup")
def startup():
    database.init_db()
    downloader.resume_interrupted()


@app.post("/api/downloads/{download_id}/retry")
def retry_download(download_id: int):
    row = database.get_download(download_id)
    if not row:
        raise HTTPException(status_code=404, detail="Download not found")
    database.update_status(
        download_id,
        "pending",
        progress=0,
        error_message=None,
        retry_count=row["retry_count"],
    )
    downloader.start_download(download_id)
    return {"status": "retrying"}


@app.post("/api/downloads/retry-failed")
def retry_all_failed():
    started = []
    for row in downloader.get_retryable():
        database.update_status(
            row["id"],
            "pending",
            progress=0,
            error_message=None,
            retry_count=row["retry_count"],
        )
        downloader.start_download(row["id"])
        started.append(row["id"])
    return {"started": started}


@app.post("/api/downloads/{download_id}/pause")
def pause_download(download_id: int):
    downloader.pause_download(download_id)
    database.update_status(download_id, "pending")
    return {"status": "paused"}


@app.delete("/api/playlist/{playlist_id:path}")
def remove_playlist(playlist_id: str):
    database.clear_playlist(playlist_id)
    return {"status": "cleared"}


# --- Subscription routes ---

@app.post("/api/subscriptions")
def add_subscription(req: SubscriptionRequest):
    row = database.add_subscription(
        playlist_id=req.playlist_id,
        playlist_title=req.playlist_title,
        channel_id=req.channel_id,
        channel_url=req.channel_url,
    )
    return dict(row)


@app.post("/api/subscriptions/sync-all")
def sync_all_subscriptions():
    """Sync all active subscriptions: check for new videos and queue downloads."""
    subs = database.list_subscriptions(is_active=1)
    all_new = []
    for sub in subs:
        new_tracks = downloader.sync_subscription(sub["playlist_id"])
        all_new.append(
            {"playlist_id": sub["playlist_id"], "new_tracks": new_tracks}
        )
    return {"synced": len(subs), "results": all_new}


@app.get("/api/subscriptions")
def list_subscriptions(is_active: bool | None = None):
    rows = database.list_subscriptions(is_active=is_active)
    return [dict(r) for r in rows]


@app.get("/api/subscriptions/{playlist_id:path}")
def get_subscription_route(playlist_id: str):
    row = database.get_subscription(playlist_id)
    if not row:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return dict(row)


@app.delete("/api/subscriptions/{playlist_id:path}")
def remove_subscription_route(playlist_id: str):
    database.remove_subscription(playlist_id)
    return {"status": "removed"}


@app.delete("/api/downloads/{download_id}")
def remove_download(download_id: int):
    database.delete_download(download_id)
    return {"status": "deleted"}


# --- Bulk metadata editing routes ---

@app.put("/api/downloads/{download_id}/metadata")
def update_track_metadata(download_id: int, meta: TrackMetadata):
    row = database.get_download(download_id)
    if not row:
        raise HTTPException(status_code=404, detail="Download not found")
    database.update_status(
        download_id,
        row["status"],
        artist=meta.artist,
        album=meta.album,
        thumbnail_url=row["thumbnail_url"],
    )
    return {"status": "updated"}


@app.put("/api/downloads/batch-metadata")
def batch_update_metadata(updates: list[dict]):
    """Update metadata for multiple tracks at once.
    Each item: {id, artist?, album?, track_title?}
    """
    results = []
    for item in updates:
        did = item.get("id")
        if not did:
            continue
        row = database.get_download(did)
        if not row:
            continue
        database.update_status(
            did,
            row["status"],
            artist=item.get("artist"),
            album=item.get("album"),
        )
        results.append(did)
    return {"updated": results}
