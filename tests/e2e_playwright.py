"""Playwright end-to-end UI tests with a mocked API backend.

Prerequisites: frontend dev server running (npm run dev) and Python playwright installed.
Run from repository root:
    python tests/e2e_playwright.py
"""
import json
import os
import unittest
from urllib.parse import unquote, urlparse

from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:5173")

NOTIFICATION_STUB = """
window.__notifications = [];
class MockNotification {
  static permission = 'granted';
  static requestPermission = () => Promise.resolve('granted');
  constructor(title, opts) {
    window.__notifications.push({ title, body: (opts || {}).body || '' });
  }
}
window.Notification = MockNotification;
"""


def initial_state():
    return {
        "tracks": [
            {
                "id": 101,
                "playlist_id": "mock-pl",
                "track_index": 0,
                "track_title": "Mock Song One",
                "artist": "Mock Artist",
                "album": "Mock Album",
                "video_id": "m1",
                "track_url": "https://youtube.com/watch?v=m1",
                "thumbnail_url": "",
                "status": "pending",
                "progress": 0,
                "file_path": None,
                "error_message": None,
                "retry_count": 0,
                "max_retries": 3,
                "quality": "standard",
                "output_format": "m4a",
                "filename_pattern": "{artist} - {title}",
            },
            {
                "id": 102,
                "playlist_id": "mock-pl",
                "track_index": 1,
                "track_title": "Mock Song Two",
                "artist": "Mock Artist",
                "album": "Mock Album",
                "video_id": "m2",
                "track_url": "https://youtube.com/watch?v=m2",
                "thumbnail_url": "",
                "status": "pending",
                "progress": 0,
                "file_path": None,
                "error_message": None,
                "retry_count": 0,
                "max_retries": 3,
                "quality": "standard",
                "output_format": "m4a",
                "filename_pattern": "{artist} - {title}",
            },
        ],
        "requests": [],
        "subscriptions": [],
    }


def make_handler(state):
    def handler(route, request):
        url = urlparse(request.url)
        path = unquote(url.path)
        method = request.method
        body = None
        if request.post_data:
            try:
                body = json.loads(request.post_data)
            except (ValueError, TypeError):
                body = request.post_data
        state["requests"].append({"method": method, "path": path, "body": body})

        payload = {}
        if method == "POST" and path == "/api/playlist":
            payload = {
                "playlist_id": "mock-pl",
                "playlist_title": "Mock Playlist",
                "tracks": state["tracks"],
            }
        elif method == "GET" and path == "/api/downloads":
            payload = state["tracks"]
        elif method == "PUT" and path == "/api/playlist/settings":
            payload = {"updated": len(state["tracks"])}
        elif method == "PUT" and path == "/api/downloads/batch-metadata":
            updates = body if isinstance(body, list) else []
            for item in updates:
                for track in state["tracks"]:
                    if track["id"] == item.get("id"):
                        for key in ("track_title", "artist", "album"):
                            if key in item:
                                track[key] = item[key]
            payload = {"updated": [u.get("id") for u in updates if u.get("id")]}
        elif method == "PUT" and path.startswith("/api/downloads/") and path.endswith("/metadata"):
            payload = {"status": "updated"}
        elif method == "POST" and path == "/api/downloads/start":
            payload = {"started": body.get("track_ids", []) if isinstance(body, dict) else []}
        elif method == "POST" and path == "/api/downloads/schedule":
            payload = {"id": 1, "status": "scheduled"}
        elif method == "GET" and path == "/api/downloads/schedules":
            payload = []
        elif method == "POST" and path == "/api/downloads/retry-failed":
            payload = {"started": []}
        elif method == "POST" and (path.endswith("/retry") or path.endswith("/pause")):
            payload = {"status": "ok"}
        elif method == "DELETE" and path.startswith("/api/downloads/"):
            payload = {"status": "deleted"}
        elif method == "DELETE" and path.startswith("/api/playlist/"):
            payload = {"status": "cleared"}
        elif method == "GET" and path == "/api/subscriptions":
            payload = state["subscriptions"]
        elif method == "POST" and path == "/api/subscriptions":
            item = dict(body)
            item.setdefault("id", len(state["subscriptions"]) + 1)
            item.setdefault("last_checked", None)
            existing = [s for s in state["subscriptions"] if s["playlist_id"] == item["playlist_id"]]
            if existing:
                state["subscriptions"].remove(existing[0])
            state["subscriptions"].append(item)
            payload = item
        elif method == "DELETE" and path.startswith("/api/subscriptions/"):
            sub_id = path[len("/api/subscriptions/"):]
            state["subscriptions"] = [s for s in state["subscriptions"] if s["playlist_id"] != sub_id]
            payload = {"status": "removed"}
        elif method == "POST" and path == "/api/subscriptions/sync-all":
            payload = {"synced": len(state["subscriptions"]), "results": []}
        elif method == "POST" and path.startswith("/api/subscriptions/sync/"):
            payload = {"playlist_id": path[len("/api/subscriptions/sync/"):], "new_tracks": []}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))

    return handler


def requests_matching(state, method, path, predicate=None):
    return [
        r for r in state["requests"]
        if r["method"] == method and r["path"] == path and (predicate is None or predicate(r["body"]))
    ]


def selected_count_text(page):
    loc = page.locator("text=Selected:").locator("xpath=following-sibling::span")
    return loc.first.inner_text().strip()


class E2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.state = initial_state()
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        self.page_errors = []
        self.page.on("pageerror", lambda err: self.page_errors.append(str(err)))
        self.page.add_init_script(NOTIFICATION_STUB)
        self.page.route("**/api/**", make_handler(self.state))
        self.page.goto(BASE_URL, wait_until="load")

    def tearDown(self):
        self.assertEqual(self.page_errors, [], f"uncaught page errors: {self.page_errors}")
        self.context.close()

    def import_playlist(self):
        self.page.get_by_placeholder("Paste YouTube Music playlist URL").fill(
            "https://music.youtube.com/playlist?list=mock"
        )
        self.page.get_by_role("button", name="Import").click()
        self.page.get_by_text("Mock Playlist", exact=True).first.wait_for(timeout=5000)

    def test_page_load_and_theme_toggle_persistence(self):
        self.assertIn("YT Music Downloader", self.page.content())
        self.assertFalse(self.page.evaluate("document.documentElement.classList.contains('dark')"))

        self.page.get_by_role("button", name="Dark").click()
        self.assertTrue(self.page.evaluate("document.documentElement.classList.contains('dark')"))
        self.assertEqual(self.page.evaluate("localStorage.getItem('theme')"), "dark")

        self.page.reload(wait_until="load")
        self.assertTrue(self.page.evaluate("document.documentElement.classList.contains('dark')"))

        self.page.get_by_role("button", name="Light").click()
        self.assertFalse(self.page.evaluate("document.documentElement.classList.contains('dark')"))
        self.assertEqual(self.page.evaluate("localStorage.getItem('theme')"), "light")

    def test_import_track_selection_and_settings_sync(self):
        self.import_playlist()
        self.assertIn("2 tracks", self.page.content())
        self.assertIn("Mock Song One", self.page.content())

        self.assertEqual(selected_count_text(self.page), "0")

        checkboxes = self.page.locator("input[type=checkbox]")
        self.assertEqual(checkboxes.count(), 3)
        checkboxes.nth(1).click()
        self.assertEqual(selected_count_text(self.page), "1")
        checkboxes.nth(1).click()
        self.assertEqual(selected_count_text(self.page), "0")

        checkboxes.nth(0).click()
        self.assertEqual(selected_count_text(self.page), "2")
        checkboxes.nth(0).click()
        self.assertEqual(selected_count_text(self.page), "0")

        self.page.wait_for_timeout(300)
        selects = self.page.locator("select")
        selects.nth(0).select_option("high")
        selects.nth(1).select_option("mp3")
        selects.nth(2).select_option("{title}")
        self.page.wait_for_timeout(500)

        reqs = requests_matching(self.state, "PUT", "/api/playlist/settings")
        self.assertTrue(reqs, "settings sync request was not sent")
        bodies = [r["body"] for r in reqs]
        self.assertTrue(any(b.get("quality") == "high" for b in bodies))
        self.assertTrue(any(b.get("output_format") == "mp3" for b in bodies))
        self.assertTrue(any(b.get("filename_pattern") == "{title}" for b in bodies))

    def test_bulk_metadata_editor(self):
        self.import_playlist()
        self.page.get_by_role("button", name="Edit Metadata").click()
        self.page.locator('input[placeholder="Title"]').first.fill("Edited Song")
        self.page.locator('input[placeholder="Artist"]').first.fill("Edited Artist")
        self.page.locator('input[placeholder="Album"]').first.fill("Edited Album")
        self.page.get_by_role("button", name="Save All Changes").click()
        self.page.get_by_text("Saved", exact=True).wait_for(timeout=5000)

        reqs = requests_matching(self.state, "PUT", "/api/downloads/batch-metadata")
        self.assertEqual(len(reqs), 1)
        self.assertEqual(reqs[0]["body"][0]["id"], 101)
        self.assertEqual(reqs[0]["body"][0]["track_title"], "Edited Song")
        self.assertEqual(reqs[0]["body"][0]["artist"], "Edited Artist")
        self.assertEqual(reqs[0]["body"][0]["album"], "Edited Album")
        self.page.get_by_role("button", name="Close").click()

    def test_notification_on_completion_transition(self):
        self.import_playlist()
        self.page.wait_for_timeout(2500)
        self.assertEqual(self.page.evaluate("window.__notifications.length"), 0)

        self.state["tracks"][0]["status"] = "completed"
        self.page.wait_for_function("window.__notifications.length === 1", timeout=6000)
        notifications = self.page.evaluate("window.__notifications")
        self.assertEqual(notifications[0]["title"], "Download Complete")
        self.assertIn("Mock Song One", notifications[0]["body"])

        self.page.wait_for_timeout(2500)
        self.assertEqual(self.page.evaluate("window.__notifications.length"), 1)

    def test_download_queue_start_and_schedule(self):
        self.import_playlist()
        checkboxes = self.page.locator("input[type=checkbox]")
        checkboxes.nth(1).click()
        self.page.get_by_role("button", name="Start selected downloads").click()
        self.page.wait_for_timeout(300)
        start_reqs = requests_matching(self.state, "POST", "/api/downloads/start")
        self.assertEqual(start_reqs[-1]["body"]["track_ids"], [101])

        self.state["tracks"][0]["status"] = "completed"
        self.page.wait_for_timeout(2300)
        checkboxes = self.page.locator("input[type=checkbox]")
        checkboxes.nth(1).click()
        self.assertEqual(selected_count_text(self.page), "0")

        self.page.locator('input[type="datetime-local"]').fill("2026-12-19T10:00")
        self.page.get_by_role("button", name="Schedule").click()
        self.page.wait_for_timeout(300)
        sched_reqs = requests_matching(self.state, "POST", "/api/downloads/schedule")
        self.assertTrue(sched_reqs)
        self.assertEqual(sched_reqs[-1]["body"]["track_ids"], [102])
        self.assertTrue(sched_reqs[-1]["body"]["scheduled_time"].endswith("Z"))

    def test_subscription_manager(self):
        self.import_playlist()
        self.page.get_by_role("button", name="Track current playlist").click()
        self.page.wait_for_timeout(300)
        add_reqs = requests_matching(self.state, "POST", "/api/subscriptions")
        self.assertTrue(add_reqs)
        self.assertEqual(add_reqs[-1]["body"]["playlist_id"], "mock-pl")

        self.page.locator('button[title="Remove subscription"]').first.click()
        self.page.wait_for_timeout(300)
        del_reqs = requests_matching(self.state, "DELETE", "/api/subscriptions/mock-pl")
        self.assertTrue(del_reqs)
        self.page.get_by_text("No tracked playlists or channels yet.").wait_for(timeout=3000)

        self.page.get_by_placeholder("Playlist or channel URL").fill("https://www.youtube.com/@MockChannel")
        self.page.get_by_placeholder("Title (optional)").fill("Mock Channel")
        self.page.get_by_role("button", name="Subscribe").click()
        self.page.wait_for_timeout(300)
        add_reqs = requests_matching(self.state, "POST", "/api/subscriptions")
        channel_req = [r for r in add_reqs if r["body"].get("playlist_title") == "Mock Channel"]
        self.assertTrue(channel_req)
        self.assertEqual(channel_req[-1]["body"]["channel_url"], "https://www.youtube.com/@MockChannel")

    def test_subscription_row_fills_playlist_url(self):
        self.import_playlist()
        self.page.get_by_role("button", name="Track current playlist").click()
        self.page.wait_for_timeout(300)
        self.page.locator('li[title="Load this URL in the playlist input"]').first.click()
        url_input = self.page.get_by_placeholder("Paste YouTube Music playlist URL")
        self.assertEqual(
            url_input.input_value(),
            "https://music.youtube.com/playlist?list=mock-pl",
        )

    def test_polling_stops_after_all_downloads_complete(self):
        self.import_playlist()
        for track in self.state["tracks"]:
            track["status"] = "completed"
        self.page.wait_for_timeout(2600)
        self.page.get_by_text("2 done").wait_for(timeout=3000)
        count = len(requests_matching(self.state, "GET", "/api/downloads"))
        self.page.wait_for_timeout(2500)
        self.assertEqual(len(requests_matching(self.state, "GET", "/api/downloads")), count)


if __name__ == "__main__":
    unittest.main(verbosity=2)
