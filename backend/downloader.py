import json
import os
import threading
import re
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

import yt_dlp
import requests
from mutagen.mp3 import MP3
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TALB, error as ID3Error
from mutagen.mp4 import MP4, MP4Cover
from mutagen.flac import FLAC

from database import (
    get_download,
    update_status,
    update_track,
    get_interrupted,
    get_retryable,
    add_track,
    list_downloads,
    get_subscription,
    update_subscription_last_checked,
    list_schedules,
    update_schedule_status,
)
from cover_art import get_album_cover_url

DOWNLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

executor = ThreadPoolExecutor(max_workers=4)
_active_tasks = {}
_paused = set()

_scheduler_stop = threading.Event()
_scheduler_thread = None


# Audio quality presets
QUALITY_PRESETS = {
    "standard": {
        "format": "bestaudio[abr<=128]/bestaudio[ext=m4a]/bestaudio/best",
        "audio_quality": "128",
    },
    "high": {
        "format": "bestaudio[abr<=256]/bestaudio[ext=m4a]/bestaudio/best",
        "audio_quality": "256",
    },
    "lossless": {
        "format": "bestaudio/best",
        "audio_quality": None,
    },
}

# Output formats supported by the FFmpeg audio extraction post-processor
OUTPUT_FORMATS = {"m4a", "mp3", "flac"}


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
    if download_id in _paused:
        raise yt_dlp.utils.DownloadCancelled("Paused by user")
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


def write_metadata(file_path, title=None, artist=None, album=None):
    """Write edited title/artist/album tags into the downloaded audio file."""
    if not os.path.exists(file_path):
        return
    try:
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".mp3":
            audio = MP3(file_path, ID3=ID3)
            try:
                audio.add_tags()
            except ID3Error:
                pass
            if title:
                audio.tags.add(TIT2(encoding=3, text=title))
            if artist:
                audio.tags.add(TPE1(encoding=3, text=artist))
            if album:
                audio.tags.add(TALB(encoding=3, text=album))
            audio.save()
        elif ext in [".m4a", ".mp4"]:
            audio = MP4(file_path)
            if title:
                audio["\xa9nam"] = [title]
            if artist:
                audio["\xa9ART"] = [artist]
            if album:
                audio["\xa9alb"] = [album]
            audio.save()
        elif ext == ".flac":
            audio = FLAC(file_path)
            if title:
                audio["title"] = [title]
            if artist:
                audio["artist"] = [artist]
            if album:
                audio["album"] = [album]
            audio.save()
    except Exception as e:
        print(f"Failed to write metadata: {e}")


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
            audio.tags.delall("APIC")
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
        elif ext == ".flac":
            audio = FLAC(file_path)
            audio.clear_pictures()
            from mutagen.flac import Picture
            pic = Picture()
            pic.type = 3
            pic.mime = "image/jpeg"
            pic.data = img_data
            audio.add_picture(pic)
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
        .replace("{index}", str(row["track_index"] + 1))
        .replace("{video_id}", row["video_id"] or "")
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

    fmt = output_format if output_format in OUTPUT_FORMATS else "m4a"
    pp = {"key": "FFmpegExtractAudio", "preferredcodec": fmt}
    if fmt != "flac" and preset.get("audio_quality"):
        pp["preferredquality"] = preset["audio_quality"]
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
        "writethumbnail": True,
        "postprocessors": postprocessors,
    }
    return opts, filename, artist, album, thumbnail_url


def _download_one(download_id):
    row = get_download(download_id)
    if not row:
        return

    # Already downloaded and file still present: nothing to do.
    if row["status"] == "completed" and row["file_path"] and os.path.exists(row["file_path"]):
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
                for ext in [f".{output_format}", ".m4a", ".mp3", ".flac", ".opus", ".webm", ".aac", ".wav"]:
                    if os.path.exists(base + ext):
                        file_path = base + ext
                        break

        # Apply edited metadata from the database, then embed cover art.
        if os.path.exists(file_path):
            write_metadata(
                file_path,
                title=row["track_title"],
                artist=row["artist"] or artist,
                album=row["album"],
            )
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
        if download_id in _paused:
            _paused.discard(download_id)
            update_status(download_id, "pending", progress=0, error_message="Paused")
        else:
            retry_count = (row["retry_count"] or 0) + 1
            update_status(
                download_id,
                "failed",
                error_message=str(exc),
                retry_count=retry_count,
            )
    finally:
        _paused.discard(download_id)
        if download_id in _active_tasks:
            del _active_tasks[download_id]


def start_download(download_id):
    if download_id in _active_tasks:
        return
    _paused.discard(download_id)
    future = executor.submit(_download_one, download_id)
    _active_tasks[download_id] = future


def pause_download(download_id):
    """Request an in-flight download to stop and leave the track pending."""
    _paused.add(download_id)
    if download_id not in _active_tasks:
        # Nothing in flight; just reset the record.
        _paused.discard(download_id)
        update_status(download_id, "pending", progress=0)


def fetch_playlist(playlist_url):
    ydl_opts = {
        "extract_flat": True,  # Fast flat extraction for playlists
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 30,
        "js_runtimes": {"node": {"path": "", "legacy": False}},
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(playlist_url, download=False)

    if info.get("_type") == "playlist":
        entries = info.get("entries") or []
    else:
        entries = [info]

    tracks = []
    for entry in entries:
        if not entry:
            continue
        full_title = entry.get("title") or "Untitled"
        artist, album = extract_artist_album(full_title)
        if not artist:
            artist = entry.get("artist") or entry.get("creator") or entry.get("uploader")
        title = clean_title(full_title)
        thumbs = entry.get("thumbnails") or []
        thumbnail = entry.get("thumbnail") or (thumbs[-1].get("url") if thumbs else None)
        video_id = entry.get("id")
        url = entry.get("url") or entry.get("webpage_url")
        if not url or not str(url).startswith("http"):
            url = f"https://youtube.com/watch?v={video_id}"

        tracks.append(
            {
                "video_id": video_id,
                "title": title,
                "artist": artist,
                "album": album,
                "thumbnail": thumbnail,
                "url": url,
            }
        )
    return info.get("title") or info.get("playlist_title") or "Untitled", tracks


def _extract_playlist_id(value):
    match = re.search(r"[?&]list=([A-Za-z0-9_-]+)", value or "")
    return match.group(1) if match else value


def sync_subscription(playlist_id):
    """Check a subscribed playlist/channel for new videos and add them as downloads."""
    sub = get_subscription(playlist_id)
    source_url = None
    if sub and sub["channel_url"]:
        source_url = sub["channel_url"]
        if not source_url.rstrip("/").endswith(("/videos", "/streams", "/shorts")):
            source_url = source_url.rstrip("/") + "/videos"
    if not source_url:
        source_url = f"https://www.youtube.com/playlist?list={_extract_playlist_id(playlist_id)}"

    try:
        title, tracks = fetch_playlist(source_url)
    except Exception as exc:
        print(f"Failed to sync subscription {playlist_id}: {exc}")
        return []

    # Get existing video IDs for this playlist
    existing = list_downloads(playlist_id=playlist_id)
    existing_video_ids = {row["video_id"] for row in existing}

    new_tracks = []
    for track in tracks:
        if track["video_id"] and track["video_id"] not in existing_video_ids:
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

def _parse_time(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (TypeError, ValueError):
        return None


def _run_due_schedules():
    now = datetime.now(timezone.utc)
    for row in list_schedules(status="pending"):
        scheduled = _parse_time(row["scheduled_time"])
        if scheduled is None or scheduled > now:
            continue
        track_ids = json.loads(row["track_ids"]) if isinstance(row["track_ids"], str) else row["track_ids"]
        for tid in track_ids:
            track = get_download(tid)
            if not track or track["status"] == "completed":
                continue
            update_status(tid, "pending", progress=0, error_message=None)
            start_download(tid)
        update_schedule_status(row["id"], "executed")


def _scheduler_loop():
    while not _scheduler_stop.is_set():
        try:
            _run_due_schedules()
        except Exception as exc:
            print(f"Scheduler error: {exc}")
        _scheduler_stop.wait(30)


def start_scheduler():
    global _scheduler_thread
    if _scheduler_thread is None or not _scheduler_thread.is_alive():
        _scheduler_stop.clear()
        _scheduler_thread = threading.Thread(target=_scheduler_loop, daemon=True)
        _scheduler_thread.start()


def stop_scheduler():
    global _scheduler_thread
    _scheduler_stop.set()
    _scheduler_thread = None
