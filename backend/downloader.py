import json
import os
import threading
import re
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

import yt_dlp
import requests
from mutagen.mp3 import MP3
from mutagen.id3 import ID3, APIC, error as ID3Error
from mutagen.mp4 import MP4, MP4Cover

from database import (
    get_download,
    update_status,
    get_interrupted,
    get_retryable,
    add_track,
    list_downloads,
    add_subscription,
    list_subscriptions,
    update_subscription_last_checked,
    init_schedules_table,
    add_schedule,
    list_schedules,
    update_schedule_status,
)
from cover_art import get_album_cover_url

DOWNLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

executor = ThreadPoolExecutor(max_workers=4)
_active_tasks = {}

_scheduler_stop = threading.Event()
_scheduler_thread = None


# Audio quality presets
QUALITY_PRESETS = {
    "standard": {"format": "bestaudio[ext=m4a]/bestaudio/best"},
    "high": {"format": "bestaudio[ext=m4a]/bestaudio/best"},
    "lossless": {"format": "bestaudio/best"},
}

# Output format -> (codec, bitrate_kbps) for FFmpeg audio extraction
OUTPUT_FORMATS = {
    "m4a": None,  # native m4a, no conversion needed
    "mp3": ("mp3", None),  # convert to mp3 (bitrate handled by quality preset default)
    "flac": ("flac", None),  # convert to flac (lossless)
}


def clean_title(title):
    # Split by common delimiters and take first part
    parts = re.split(r"\s*[\|\-\(\)\[\]•·]\s*", title)
    return parts[0].strip().replace('"', "").strip()


def extract_artist_album(title):
    """Try to extract artist/album from video title.
    Common patterns: 'Title | Artist | Album' or 'Title - Artist'"""
    # Split by |
    parts = [p.strip() for p in title.split("|")]
    if len(parts) >= 2:
        artist = parts[1]
        album = parts[2] if len(parts) >= 3 else None
        return artist, album
    # Split by -
    parts = [p.strip() for p in title.split("-")]
    if len(parts) >= 2:
        artist = parts[1]
        return artist, None
    return None, None


def _progress_hook(d, download_id):
    if d.get("status") == "downloading":
        # yt-dlp's _percent_str is reliable even when total_bytes is 0
        # (common for audio-only formats). Fall back to computed progress.
        percent_str = d.get("_percent_str")
        if percent_str:
            try:
                progress = int(float(percent_str.replace("%", "").strip()))
            except ValueError:
                progress = 0
        else:
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            progress = int(downloaded / total * 100) if total else 0
        update_status(download_id, "downloading", progress=progress)
    elif d.get("status") == "finished":
        update_status(download_id, "downloading", progress=100)


def embed_cover_art(file_path, image_url):
    if not image_url:
        return
    try:
        img_resp = requests.get(image_url, timeout=10)
        if img_resp.status_code != 200:
            return
        img_data = img_resp.content

        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".mp3":
            audio = MP3(file_path, ID3=ID3)
            try:
                audio.add_tags()
            except ID3Error:
                pass
            audio.tags.add(
                APIC(
                    encoding=3,
                    mime="image/jpeg",
                    type=3,
                    desc="Cover",
                    data=img_data,
                )
            )
            audio.save()
        elif ext in [".m4a", ".mp4"]:
            audio = MP4(file_path)
            audio["covr"] = [MP4Cover(img_data, imageformat=MP4Cover.FORMAT_JPEG)]
            audio.save()
    except Exception as e:
        print(f"Failed to embed cover art: {e}")


def _get_ydl_opts(row, quality="standard", output_format="m4a"):
    preset = QUALITY_PRESETS.get(quality, QUALITY_PRESETS["standard"])
    title = clean_title(row["track_title"])
    artist = row["artist"] or "Unknown Artist"
    album = row["album"] or "Unknown Album"
    thumbnail_url = row["thumbnail_url"]

    pattern = row["filename_pattern"] if "filename_pattern" in row.keys() else "{artist} - {title}"
    if not pattern:
        pattern = "{artist} - {title}"

    # Format the filename based on the pattern
    filename = (
        pattern.replace("{artist}", artist)
        .replace("{title}", title)
        .replace("{album}", album)
    )
    # Sanitize filename characters
    filename = re.sub(r'[\\/*?:"<>|]', "", filename).strip()

    # Try to fetch high-res cover art from MusicBrainz / Cover Art Archive first
    if artist and artist != "Unknown Artist":
        mb_cover = get_album_cover_url(artist, title)
        if mb_cover:
            thumbnail_url = mb_cover

    postprocessors = [
        {"key": "FFmpegMetadata", "add_metadata": True},
        {"key": "EmbedThumbnail", "already_have_thumbnail": False},
    ]

    fmt_conf = OUTPUT_FORMATS.get(output_format)
    if fmt_conf:
        codec, bitrate = fmt_conf
        if codec and codec != "m4a":
            pp = {"key": "FFmpegExtractAudio", "preferredcodec": codec}
            if bitrate:
                pp["preferredquality"] = str(bitrate)
            postprocessors.insert(0, pp)

    opts = {
        "format": preset["format"],
        "outtmpl": os.path.join(DOWNLOAD_DIR, f"{filename}.%(ext)s"),
        "quiet": False,
        "no_warnings": False,
        "continue_dl": True,
        "socket_timeout": 30,
        "retries": 10,
        "progress_hooks": [lambda d: _progress_hook(d, row["id"])],
        "js_runtimes": {"node": {"path": "", "legacy": False}},
        "cookiesfrombrowser": ("chrome", "firefox"),
        "embedmetadata": True,
        "writethumbnail": True,
        "postprocessors": postprocessors,
    }
    return opts, filename, artist, album, thumbnail_url


def _download_one(download_id):
    row = get_download(download_id)
    if not row:
        return

    quality = row["quality"] if "quality" in row.keys() else "standard"
    output_format = row["output_format"] if "output_format" in row.keys() else "m4a"
    opts, title, artist, album, thumbnail_url = _get_ydl_opts(row, quality, output_format)

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(row["track_url"], download=True)
            file_path = ydl.prepare_filename(info)
            # yt-dlp may change extension via post-processor; verify existence
            if not os.path.exists(file_path):
                base, _ = os.path.splitext(file_path)
                for ext in [".m4a", ".mp3", ".opus", ".webm"]:
                    if os.path.exists(base + ext):
                        file_path = base + ext
                        break

        # Fallback / explicit high-quality cover art embedding via Mutagen
        if thumbnail_url and os.path.exists(file_path):
            embed_cover_art(file_path, thumbnail_url)

        # Persist artist/album (from DB row, already set during playlist fetch)
        update_status(
            download_id,
            "completed",
            progress=100,
            file_path=file_path,
            artist=artist,
            album=album,
            thumbnail_url=thumbnail_url,
        )

    except Exception as exc:
        update_status(download_id, "failed", error_message=str(exc))
    finally:
        if download_id in _active_tasks:
            del _active_tasks[download_id]


def start_download(download_id):
    if download_id in _active_tasks:
        return
    future = executor.submit(_download_one, download_id)
    _active_tasks[download_id] = future


def pause_download(download_id):
    # Mark as paused so the frontend reflects it; the in-flight yt-dlp
    # download will complete but the record stays pending for a manual retry.
    if download_id in _active_tasks:
        del _active_tasks[download_id]


def fetch_playlist(playlist_url):
    ydl_opts = {
        "extract_flat": True,  # Fast flat extraction for playlists
        "quiet": False,
        "socket_timeout": 30,
        "js_runtimes": {"node": {"path": "", "legacy": False}},
        "cookiesfrombrowser": ("chrome", "firefox"),
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = yt_dlp.YoutubeDL(ydl_opts).extract_info(playlist_url, download=False)

    tracks = []
    for entry in info.get("entries", []):
        if not entry:
            continue
        full_title = entry.get("title", "Untitled")
        artist, album = extract_artist_album(full_title)
        title = clean_title(full_title)

        tracks.append(
            {
                "video_id": entry.get("id"),
                "title": title,
                "artist": artist,
                "album": album,
                "thumbnail": entry.get("thumbnail"),
                "url": f"https://youtube.com/watch?v={entry.get('id')}",
            }
        )
    return info.get("title", "Untitled"), tracks


def sync_subscription(playlist_id):
    """Check a subscribed playlist for new videos and add them as downloads."""
    # Fetch current playlist info
    try:
        title, tracks = fetch_playlist(
            f"https://www.youtube.com/playlist?list={playlist_id}"
        )
    except Exception as exc:
        print(f"Failed to sync subscription {playlist_id}: {exc}")
        return []

    # Get existing video IDs for this playlist
    existing = list_downloads(playlist_id=playlist_id)
    existing_video_ids = {row["video_id"] for row in existing}

    new_tracks = []
    for track in tracks:
        if track["video_id"] not in existing_video_ids:
            db_row = add_track(
                playlist_id=playlist_id,
                track_index=len(existing) + len(new_tracks),
                track_title=track["title"],
                video_id=track["video_id"],
                track_url=track["url"],
                artist=track.get("artist"),
                album=track.get("album"),
                thumbnail_url=track.get("thumbnail"),
            )
            new_tracks.append(dict(db_row))

    update_subscription_last_checked(playlist_id)
    return new_tracks


def resume_interrupted():
    for row in get_interrupted():
        start_download(row["id"])
    for row in get_retryable():
        start_download(row["id"])


# --- Download Scheduling ---

def _scheduler_loop():
    while not _scheduler_stop.is_set():
        _scheduler_stop.wait(30)
        now = datetime.now(timezone.utc).isoformat()
        for row in list_schedules(status="pending"):
            if row["scheduled_time"] <= now:
                track_ids = json.loads(row["track_ids"]) if isinstance(row["track_ids"], str) else row["track_ids"]
                for tid in track_ids:
                    start_download(tid)
                update_schedule_status(row["id"], "executed")


def start_scheduler():
    global _scheduler_thread
    if _scheduler_thread is None:
        _scheduler_stop.clear()
        _scheduler_thread = threading.Thread(target=_scheduler_loop, daemon=True)
        _scheduler_thread.start()


def stop_scheduler():
    global _scheduler_thread
    _scheduler_stop.set()
    _scheduler_thread = None
