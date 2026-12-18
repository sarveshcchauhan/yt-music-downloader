import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.path.join(os.path.dirname(__file__), "downloads.db")


def _now():
    return datetime.now(timezone.utc).isoformat()


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    try:
        # 1. Create table if it doesn't exist
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                playlist_id TEXT NOT NULL,
                track_index INTEGER NOT NULL,
                track_title TEXT NOT NULL,
                artist TEXT,
                album TEXT,
                video_id TEXT NOT NULL,
                track_url TEXT NOT NULL,
                thumbnail_url TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                progress INTEGER NOT NULL DEFAULT 0,
                file_path TEXT,
                error_message TEXT,
                retry_count INTEGER NOT NULL DEFAULT 0,
                max_retries INTEGER NOT NULL DEFAULT 3,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        # 2. Migration: Add missing columns if they don't exist (for existing DBs)
        cursor = conn.execute("PRAGMA table_info(downloads)")
        columns = [row["name"] for row in cursor.fetchall()]

        new_columns = [
            ("artist", "TEXT"),
            ("album", "TEXT"),
            ("thumbnail_url", "TEXT"),
            ("quality", "TEXT DEFAULT 'standard'"),
            ("output_format", "TEXT DEFAULT 'm4a'"),
            ("filename_pattern", "TEXT DEFAULT '{artist} - {title}'")
        ]
        for col_name, col_type in new_columns:
            if col_name not in columns:
                conn.execute(f"ALTER TABLE downloads ADD COLUMN {col_name} {col_type}")

        # 3. Clean up duplicates before creating the UNIQUE index
        # Keeps the earliest entry for each (playlist_id, video_id) pair
        conn.execute(
            """
            DELETE FROM downloads
            WHERE id NOT IN (
                SELECT MIN(id)
                FROM downloads
                GROUP BY playlist_id, video_id
            )
            """
        )

        # 4. Create indexes
        conn.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_downloads_playlist
                ON downloads(playlist_id);
            CREATE INDEX IF NOT EXISTS idx_downloads_status
                ON downloads(status);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_track
                ON downloads(playlist_id, video_id);
            """
        )
        conn.commit()
    finally:
        conn.close()

    # Initialize subscriptions and schedules tables
    init_subscriptions_table()
    init_schedules_table()


def add_track(playlist_id, track_index, track_title, video_id, track_url,
              artist=None, album=None, thumbnail_url=None, max_retries=3,
              quality="standard", output_format="m4a", filename_pattern="{artist} - {title}"):
    conn = get_conn()
    try:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO downloads
                (playlist_id, track_index, track_title, artist, album, video_id,
                 track_url, thumbnail_url, status, progress, retry_count, max_retries,
                 created_at, updated_at, quality, output_format, filename_pattern)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, 0, ?, ?, ?, ?, ?, ?)
            """,
            (
                playlist_id, track_index, track_title, artist, album, video_id,
                track_url, thumbnail_url, max_retries, _now(), _now(),
                quality, output_format, filename_pattern
            ),
        )
        conn.commit()
        if cur.rowcount == 0:
            # Track already existed; return the existing row
            return conn.execute(
                "SELECT * FROM downloads WHERE playlist_id = ? AND video_id = ?",
                (playlist_id, video_id),
            ).fetchone()
        return conn.execute(
            "SELECT * FROM downloads WHERE id = last_insert_rowid()"
        ).fetchone()
    finally:
        conn.close()


def get_download(download_id):
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT * FROM downloads WHERE id = ?", (download_id,)
        ).fetchone()
    finally:
        conn.close()


def list_downloads(playlist_id=None, status=None):
    conn = get_conn()
    try:
        query = "SELECT * FROM downloads"
        params = []
        conditions = []
        if playlist_id is not None:
            conditions.append("playlist_id = ?")
            params.append(playlist_id)
        if status is not None:
            conditions.append("status = ?")
            params.append(status)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY track_index ASC"
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def update_status(download_id, status, progress=None, file_path=None,
                  error_message=None, retry_count=None, artist=None,
                  album=None, thumbnail_url=None):
    conn = get_conn()
    try:
        fields = ["status = ?", "updated_at = ?"]
        params = [status, _now()]
        if progress is not None:
            fields.append("progress = ?")
            params.append(progress)
        if file_path is not None:
            fields.append("file_path = ?")
            params.append(file_path)
        if error_message is not None:
            fields.append("error_message = ?")
            params.append(error_message)
        if retry_count is not None:
            fields.append("retry_count = ?")
            params.append(retry_count)
        if artist is not None:
            fields.append("artist = ?")
            params.append(artist)
        if album is not None:
            fields.append("album = ?")
            params.append(album)
        if thumbnail_url is not None:
            fields.append("thumbnail_url = ?")
            params.append(thumbnail_url)
        params.append(download_id)
        conn.execute(
            f"UPDATE downloads SET {', '.join(fields)} WHERE id = ?", params
        )
        conn.commit()
    finally:
        conn.close()


def update_track(download_id, track_title=None, artist=None, album=None,
                 thumbnail_url=None, quality=None, output_format=None,
                 filename_pattern=None):
    """Update editable track fields. Only non-None values are written."""
    conn = get_conn()
    try:
        fields = []
        params = []
        for name, value in (
            ("track_title", track_title),
            ("artist", artist),
            ("album", album),
            ("thumbnail_url", thumbnail_url),
            ("quality", quality),
            ("output_format", output_format),
            ("filename_pattern", filename_pattern),
        ):
            if value is not None:
                fields.append(f"{name} = ?")
                params.append(value)
        if not fields:
            return
        fields.append("updated_at = ?")
        params.append(_now())
        params.append(download_id)
        conn.execute(
            f"UPDATE downloads SET {', '.join(fields)} WHERE id = ?", params
        )
        conn.commit()
    finally:
        conn.close()


def update_playlist_settings(playlist_id, quality=None, output_format=None,
                             filename_pattern=None, only_incomplete=True):
    """Apply quality/format/naming settings to every track in a playlist."""
    conn = get_conn()
    try:
        fields = []
        params = []
        for name, value in (
            ("quality", quality),
            ("output_format", output_format),
            ("filename_pattern", filename_pattern),
        ):
            if value is not None:
                fields.append(f"{name} = ?")
                params.append(value)
        if not fields:
            return 0
        fields.append("updated_at = ?")
        params.append(_now())
        params.append(playlist_id)
        query = f"UPDATE downloads SET {', '.join(fields)} WHERE playlist_id = ?"
        if only_incomplete:
            query += " AND status != 'completed'"
        cur = conn.execute(query, params)
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def get_interrupted():
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT * FROM downloads WHERE status = 'downloading' ORDER BY id ASC"
        ).fetchall()
    finally:
        conn.close()


def get_retryable():
    conn = get_conn()
    try:
        return conn.execute(
            """
            SELECT * FROM downloads
            WHERE status = 'failed' AND retry_count < max_retries
            ORDER BY id ASC
        """
        ).fetchall()
    finally:
        conn.close()


def delete_download(download_id):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM downloads WHERE id = ?", (download_id,))
        conn.commit()
    finally:
        conn.close()


def clear_playlist(playlist_id):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM downloads WHERE playlist_id = ?", (playlist_id,))
        conn.commit()
    finally:
        conn.close()


# --- Subscription management for playlist/channel tracking ---

def init_subscriptions_table():
    """Create the subscriptions table if it doesn't exist."""
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                playlist_id TEXT NOT NULL UNIQUE,
                playlist_title TEXT NOT NULL,
                channel_id TEXT,
                channel_url TEXT,
                last_checked TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def add_subscription(playlist_id, playlist_title, channel_id=None,
                     channel_url=None, is_active=1):
    """Add or update a subscription for a playlist/channel."""
    conn = get_conn()
    try:
        now = _now()
        cur = conn.execute(
            """
            INSERT INTO subscriptions
                (playlist_id, playlist_title, channel_id, channel_url,
                 last_checked, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(playlist_id) DO UPDATE SET
                playlist_title = excluded.playlist_title,
                channel_id = COALESCE(excluded.channel_id, subscriptions.channel_id),
                channel_url = COALESCE(excluded.channel_url, subscriptions.channel_url),
                is_active = excluded.is_active
            """,
            (playlist_id, playlist_title, channel_id, channel_url,
             None, is_active, now),
        )
        conn.commit()
        return conn.execute(
            "SELECT * FROM subscriptions WHERE playlist_id = ?", (playlist_id,)
        ).fetchone()
    finally:
        conn.close()


def list_subscriptions(is_active=None):
    """List all subscriptions, optionally filtered by active status."""
    conn = get_conn()
    try:
        query = "SELECT * FROM subscriptions"
        params = []
        if is_active is not None:
            query += " WHERE is_active = ?"
            params.append(is_active)
        query += " ORDER BY created_at DESC"
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def get_subscription(playlist_id):
    """Get a single subscription by playlist ID."""
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT * FROM subscriptions WHERE playlist_id = ?", (playlist_id,)
        ).fetchone()
    finally:
        conn.close()


def update_subscription_last_checked(playlist_id):
    """Update the last_checked timestamp for a subscription."""
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE subscriptions SET last_checked = ? WHERE playlist_id = ?",
            (_now(), playlist_id),
        )
        conn.commit()
    finally:
        conn.close()


def remove_subscription(playlist_id):
    """Delete a subscription by playlist ID."""
    conn = get_conn()
    try:
        cur = conn.execute(
            "DELETE FROM subscriptions WHERE playlist_id = ?", (playlist_id,)
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


# --- Download Scheduling ---

def init_schedules_table():
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                track_ids TEXT NOT NULL,
                scheduled_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def add_schedule(track_ids, scheduled_time):
    conn = get_conn()
    try:
        import json
        cur = conn.execute(
            """
            INSERT INTO schedules (track_ids, scheduled_time, status, created_at)
            VALUES (?, ?, 'pending', ?)
            """,
            (json.dumps(track_ids), scheduled_time, _now()),
        )
        conn.commit()
        return conn.execute(
            "SELECT * FROM schedules WHERE id = last_insert_rowid()"
        ).fetchone()
    finally:
        conn.close()


def list_schedules(status=None):
    conn = get_conn()
    try:
        query = "SELECT * FROM schedules"
        params = []
        if status:
            query += " WHERE status = ?"
            params.append(status)
        query += " ORDER BY scheduled_time ASC"
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def update_schedule_status(schedule_id, status):
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE schedules SET status = ? WHERE id = ?",
            (status, schedule_id),
        )
        conn.commit()
    finally:
        conn.close()
