"""Automated feature tests for the YouTube Music Playlist Downloader backend.

Run from the repository root:
    python -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)


class BackendTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="ytmusic_test_")
        cls.db_path = os.path.join(cls.tmpdir, "test.db")
        import database
        import downloader
        import main

        cls.database = database
        cls.downloader = downloader
        cls.main = main
        cls._orig_db = database.DB_PATH
        database.DB_PATH = cls.db_path

    @classmethod
    def tearDownClass(cls):
        cls.database.DB_PATH = cls._orig_db
        cls.downloader.stop_scheduler()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def setUp(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        self.database.init_db()

    def add_sample_track(self, **overrides):
        data = dict(
            playlist_id="pl-test",
            track_index=0,
            track_title="Sample Title",
            video_id="vid123",
            track_url="https://youtube.com/watch?v=vid123",
            artist="Sample Artist",
            album="Sample Album",
            thumbnail_url="https://example.com/thumb.jpg",
            quality="high",
            output_format="mp3",
            filename_pattern="{artist} - {title}",
        )
        data.update(overrides)
        return self.database.add_track(**data)


class CoreDatabaseTests(BackendTestBase):
    def test_add_track_persists_all_columns(self):
        row = self.add_sample_track()
        self.assertIsNotNone(row)
        self.assertEqual(row["track_title"], "Sample Title")
        self.assertEqual(row["quality"], "high")
        self.assertEqual(row["output_format"], "mp3")
        self.assertEqual(row["filename_pattern"], "{artist} - {title}")
        self.assertEqual(row["status"], "pending")

    def test_duplicate_track_is_ignored(self):
        first = self.add_sample_track()
        second = self.add_sample_track(track_title="Different Title")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(self.database.list_downloads(playlist_id="pl-test")), 1)

    def test_update_status_and_retry_count(self):
        row = self.add_sample_track()
        self.database.update_status(row["id"], "failed", error_message="boom", retry_count=2)
        updated = self.database.get_download(row["id"])
        self.assertEqual(updated["status"], "failed")
        self.assertEqual(updated["error_message"], "boom")
        self.assertEqual(updated["retry_count"], 2)
        self.assertEqual(len(self.database.get_retryable()), 1)

    def test_clear_playlist_and_delete_download(self):
        row = self.add_sample_track()
        self.database.clear_playlist("pl-test")
        self.assertIsNone(self.database.get_download(row["id"]))
        row = self.add_sample_track()
        self.database.delete_download(row["id"])
        self.assertIsNone(self.database.get_download(row["id"]))


class SubscriptionFeatureTests(BackendTestBase):
    """Feature 1: Playlist/Channel tracking."""

    def test_extract_playlist_id(self):
        url = "https://music.youtube.com/playlist?list=PLQwn33iD1cho&si=abc"
        self.assertEqual(self.downloader._extract_playlist_id(url), "PLQwn33iD1cho")
        self.assertEqual(self.downloader._extract_playlist_id("PLQwn33iD1cho"), "PLQwn33iD1cho")

    def test_subscription_crud_and_upsert(self):
        first = self.database.add_subscription("PLTEST", "My Playlist")
        self.assertEqual(first["playlist_title"], "My Playlist")
        second = self.database.add_subscription("PLTEST", "Renamed Playlist", channel_id="UC1")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["playlist_title"], "Renamed Playlist")
        self.assertEqual(second["channel_id"], "UC1")
        self.assertEqual(self.database.get_subscription("PLTEST")["channel_id"], "UC1")
        self.assertEqual(len(self.database.list_subscriptions()), 1)
        self.database.remove_subscription("PLTEST")
        self.assertIsNone(self.database.get_subscription("PLTEST"))

    def test_sync_subscription_adds_only_new_tracks(self):
        self.database.add_subscription("PLSYNC", "Sync Playlist")
        fake_tracks = [
            {"video_id": "a1", "title": "One", "artist": "A", "album": None,
             "thumbnail": None, "url": "https://youtube.com/watch?v=a1"},
            {"video_id": "a2", "title": "Two", "artist": "B", "album": None,
             "thumbnail": None, "url": "https://youtube.com/watch?v=a2"},
        ]
        with patch.object(self.downloader, "fetch_playlist", return_value=("Sync Playlist", fake_tracks)) as mocked:
            new_tracks = self.downloader.sync_subscription("PLSYNC")
            self.assertEqual(len(new_tracks), 2)
            self.assertEqual(mocked.call_args[0][0], "https://www.youtube.com/playlist?list=PLSYNC")
            second = self.downloader.sync_subscription("PLSYNC")
            self.assertEqual(len(second), 0)
        sub = self.database.get_subscription("PLSYNC")
        self.assertIsNotNone(sub["last_checked"])

    def test_channel_url_is_used_for_channel_subscription(self):
        self.database.add_subscription(
            "https://www.youtube.com/@SomeChannel", "Channel", channel_url="https://www.youtube.com/@SomeChannel"
        )
        fake = []
        with patch.object(self.downloader, "fetch_playlist", return_value=("Channel", fake)) as mocked:
            self.downloader.sync_subscription("https://www.youtube.com/@SomeChannel")
            self.assertEqual(mocked.call_args[0][0], "https://www.youtube.com/@SomeChannel/videos")


class MetadataFeatureTests(BackendTestBase):
    """Feature 2: Bulk metadata editing."""

    def test_update_track_updates_title_artist_album(self):
        row = self.add_sample_track()
        self.database.update_track(row["id"], track_title="New", artist="New Artist", album="New Album")
        updated = self.database.get_download(row["id"])
        self.assertEqual(updated["track_title"], "New")
        self.assertEqual(updated["artist"], "New Artist")
        self.assertEqual(updated["album"], "New Album")

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_write_metadata_embeds_tags_for_all_formats(self):
        from mutagen.mp3 import MP3
        from mutagen.mp4 import MP4
        from mutagen.flac import FLAC

        for ext, reader in (("mp3", MP3), ("m4a", MP4), ("flac", FLAC)):
            path = os.path.join(self.tmpdir, f"meta_test.{ext}")
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                 "-t", "0.2", path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            self.downloader.write_metadata(path, "Edited Title", "Edited Artist", "Edited Album")
            audio = reader(path)
            if ext == "mp3":
                self.assertEqual(str(audio.tags["TIT2"]), "Edited Title")
                self.assertEqual(str(audio.tags["TPE1"]), "Edited Artist")
                self.assertEqual(str(audio.tags["TALB"]), "Edited Album")
            elif ext == "m4a":
                self.assertEqual(audio["\xa9nam"], ["Edited Title"])
                self.assertEqual(audio["\xa9ART"], ["Edited Artist"])
                self.assertEqual(audio["\xa9alb"], ["Edited Album"])
            else:
                self.assertEqual(audio["title"], ["Edited Title"])
                self.assertEqual(audio["artist"], ["Edited Artist"])
                self.assertEqual(audio["album"], ["Edited Album"])


class QualityFormatNamingTests(BackendTestBase):
    """Features 3, 4 and 6: quality selection, format support, file naming."""

    def make_row(self, **overrides):
        row = dict(
            id=1, playlist_id="pl", track_index=2, track_title="My: Song?",
            artist="Artist X", album="Album Y", video_id="vid9",
            thumbnail_url=None, quality="standard", output_format="m4a",
            filename_pattern="{artist} - {title}",
        )
        row.update(overrides)
        from types import SimpleNamespace
        class Row(dict):
            def keys(self):
                return super().keys()
        return Row(row)

    def test_quality_presets_are_distinct(self):
        presets = self.downloader.QUALITY_PRESETS
        self.assertIn("abr<=128", presets["standard"]["format"])
        self.assertIn("abr<=256", presets["high"]["format"])
        self.assertEqual(presets["standard"]["audio_quality"], "128")
        self.assertEqual(presets["high"]["audio_quality"], "256")
        self.assertIsNone(presets["lossless"]["audio_quality"])
        self.assertEqual(len({presets[q]["format"] for q in presets}), 3)

    def test_ydl_opts_quality_and_formats(self):
        with patch.object(self.downloader, "get_album_cover_url", return_value=None):
            opts, filename, artist, album, _ = self.downloader._get_ydl_opts(
                self.make_row(quality="standard", output_format="mp3"),
                quality="standard", output_format="mp3",
            )
            self.assertIn("abr<=128", opts["format"])
            pp = opts["postprocessors"][0]
            self.assertEqual(pp["key"], "FFmpegExtractAudio")
            self.assertEqual(pp["preferredcodec"], "mp3")
            self.assertEqual(pp["preferredquality"], "128")

            opts, *_ = self.downloader._get_ydl_opts(
                self.make_row(quality="high", output_format="m4a"),
                quality="high", output_format="m4a",
            )
            pp = opts["postprocessors"][0]
            self.assertEqual(pp["preferredcodec"], "m4a")
            self.assertEqual(pp["preferredquality"], "256")

            opts, *_ = self.downloader._get_ydl_opts(
                self.make_row(quality="lossless", output_format="flac"),
                quality="lossless", output_format="flac",
            )
            pp = opts["postprocessors"][0]
            self.assertEqual(pp["preferredcodec"], "flac")
            self.assertNotIn("preferredquality", pp)

    def test_filename_pattern_and_sanitization(self):
        with patch.object(self.downloader, "get_album_cover_url", return_value=None):
            opts, filename, *_ = self.downloader._get_ydl_opts(
                self.make_row(filename_pattern="{index} - {artist} - {title} - {video_id}")
            )
            self.assertEqual(filename, "3 - Artist X - My Song - vid9")
            self.assertIn("3 - Artist X - My Song - vid9.%(ext)s", opts["outtmpl"])
            opts, filename, *_ = self.downloader._get_ydl_opts(
                self.make_row(filename_pattern="{title}", track_title='Bad/Name:*?"<>|')
            )
            self.assertEqual(filename, "BadName")

    def test_playlist_settings_update_applies_to_completed_tracks(self):
        row = self.add_sample_track()
        self.database.update_status(row["id"], "completed")
        updated = self.database.update_playlist_settings(
            "pl-test", quality="lossless", output_format="flac",
            filename_pattern="{title}", only_incomplete=False,
        )
        self.assertEqual(updated, 1)
        fresh = self.database.get_download(row["id"])
        self.assertEqual(fresh["quality"], "lossless")
        self.assertEqual(fresh["output_format"], "flac")
        self.assertEqual(fresh["filename_pattern"], "{title}")


class SchedulingFeatureTests(BackendTestBase):
    """Feature 5: Download scheduling."""

    def test_parse_time_variants(self):
        self.assertIsNotNone(self.downloader._parse_time("2026-12-18T16:00:00Z"))
        self.assertIsNotNone(self.downloader._parse_time("2026-12-18T16:00:00"))
        self.assertIsNone(self.downloader._parse_time("not-a-date"))

    def test_due_schedules_execute_and_future_wait(self):
        here = self.add_sample_track()
        other = self.add_sample_track(video_id="vid456", track_index=1)
        past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        past_schedule = self.database.add_schedule([here["id"]], past)
        future_schedule = self.database.add_schedule([other["id"]], future)

        started = []
        with patch.object(self.downloader, "start_download", side_effect=started.append):
            self.downloader._run_due_schedules()

        self.assertEqual(started, [here["id"]])
        schedules = {r["id"]: r for r in self.database.list_schedules()}
        self.assertEqual(schedules[past_schedule["id"]]["status"], "executed")
        self.assertEqual(schedules[future_schedule["id"]]["status"], "pending")

    def test_completed_tracks_are_skipped_by_scheduler(self):
        row = self.add_sample_track()
        self.database.update_status(row["id"], "completed")
        past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        schedule = self.database.add_schedule([row["id"]], past)
        started = []
        with patch.object(self.downloader, "start_download", side_effect=started.append):
            self.downloader._run_due_schedules()
        self.assertEqual(started, [])
        status = {r["id"]: r["status"] for r in self.database.list_schedules()}
        self.assertEqual(status[schedule["id"]], "executed")


class MoreSourcesFeatureTests(unittest.TestCase):
    """Feature 7: Support for more sources via yt-dlp."""

    def test_yt_dlp_has_multiple_source_extractors(self):
        import yt_dlp.extractor
        names = {ie.IE_NAME.lower() for ie in yt_dlp.extractor.gen_extractors()}
        for expected in ("youtube", "soundcloud", "bandcamp", "vimeo"):
            self.assertTrue(
                any(expected == n or n.startswith(expected + ":") for n in names),
                f"missing extractor for {expected}",
            )

    def test_fetch_playlist_uses_generic_ytdlp(self):
        sys.path.insert(0, BACKEND)
        import downloader
        fake_info = {"_type": "playlist", "title": "SC Set", "entries": [
            {"id": "1", "title": "Song - Artist", "url": "https://soundcloud.com/x/song",
             "thumbnails": [{"url": "https://img/1.jpg"}]}
        ]}
        fake_ydl = MagicMock()
        fake_ydl.__enter__.return_value.extract_info.return_value = fake_info
        fake_ydl.__exit__.return_value = False
        with patch.object(downloader.yt_dlp, "YoutubeDL", return_value=fake_ydl) as cls:
            title, tracks = downloader.fetch_playlist("https://soundcloud.com/user/sets/test")
            cls.assert_called_once()
            self.assertEqual(title, "SC Set")
            self.assertEqual(tracks[0]["url"], "https://soundcloud.com/x/song")
            self.assertEqual(tracks[0]["artist"], "Artist")
            self.assertEqual(tracks[0]["thumbnail"], "https://img/1.jpg")


class ApiRouteTests(BackendTestBase):
    """Exercise FastAPI routes against the temporary database."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from fastapi.testclient import TestClient
        cls.client = TestClient(cls.main.app)

    def test_health_and_playlist_import_and_settings(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        fake_tracks = [
            {"video_id": "v1", "title": "Track One", "artist": "Art", "album": "Alb",
             "thumbnail": "https://img", "url": "https://youtube.com/watch?v=v1"}
        ]
        with patch.object(self.downloader, "fetch_playlist", return_value=("My PL", fake_tracks)):
            r = self.client.post("/api/playlist", json={
                "url": "https://music.youtube.com/playlist?list=PLROUTE",
                "quality": "high", "output_format": "flac",
                "filename_pattern": "{title}",
            })
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["playlist_title"], "My PL")
        self.assertEqual(len(data["tracks"]), 1)
        track_id = data["tracks"][0]["id"]
        self.assertEqual(data["tracks"][0]["quality"], "high")

        r = self.client.put("/api/playlist/settings", json={
            "playlist_id": data["playlist_id"], "quality": "standard",
            "output_format": "mp3", "filename_pattern": "{artist} - {title}",
        })
        self.assertEqual(r.json()["updated"], 1)

        r = self.client.put(f"/api/downloads/{track_id}/metadata", json={
            "track_title": "Edited", "artist": "A2", "album": "B2",
        })
        self.assertEqual(r.status_code, 200)
        row = self.database.get_download(track_id)
        self.assertEqual(row["track_title"], "Edited")

        r = self.client.put("/api/downloads/batch-metadata", json=[
            {"id": track_id, "track_title": "Batch", "artist": "A3", "album": "B3"}
        ])
        self.assertEqual(r.json()["updated"], [track_id])
        row = self.database.get_download(track_id)
        self.assertEqual(row["track_title"], "Batch")
        self.assertEqual(row["artist"], "A3")
        self.assertEqual(row["album"], "B3")
        self.assertEqual(self.client.get("/api/downloads", params={"playlist_id": data["playlist_id"]}).status_code, 200)

    def test_start_retry_pause_delete_routes(self):
        row = self.add_sample_track()
        with patch.object(self.downloader, "start_download") as started:
            r = self.client.post("/api/downloads/start", json={"track_ids": [row["id"]]})
            self.assertEqual(r.json()["started"], [row["id"]])
            self.client.post(f"/api/downloads/{row['id']}/retry")
            self.assertEqual(started.call_count, 2)
        with patch.object(self.downloader, "pause_download") as paused:
            r = self.client.post(f"/api/downloads/{row['id']}/pause")
            self.assertEqual(r.status_code, 200)
            paused.assert_called_once_with(row["id"])
        r = self.client.delete(f"/api/downloads/{row['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(self.database.get_download(row["id"]))

    def test_subscription_and_schedule_routes(self):
        r = self.client.post("/api/subscriptions", json={
            "playlist_id": "https://music.youtube.com/playlist?list=PLSUB", "playlist_title": "Sub",
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["playlist_id"], "PLSUB")
        self.assertEqual(len(self.client.get("/api/subscriptions").json()), 1)
        self.assertEqual(self.client.get("/api/subscriptions/PLSUB").status_code, 200)
        self.assertEqual(self.client.delete("/api/subscriptions/PLSUB").status_code, 200)

        row = self.add_sample_track()
        r = self.client.post("/api/downloads/schedule", json={
            "track_ids": [row["id"]], "scheduled_time": "2030-01-01T00:00:00Z",
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "scheduled")
        schedules = self.client.get("/api/downloads/schedules").json()
        self.assertEqual(len(schedules), 1)
        self.assertEqual(self.client.get("/api/downloads/schedules", params={"status": "pending"}).json()[0]["id"], schedules[0]["id"])

    def test_clear_playlist_route(self):
        self.add_sample_track()
        r = self.client.delete("/api/playlist/pl-test")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/downloads", params={"playlist_id": "pl-test"}).json(), [])


if __name__ == "__main__":
    unittest.main()
