import { useCallback, useEffect, useRef, useState } from "react";
import { Music2 } from "lucide-react";
import PlaylistInput from "./components/PlaylistInput";
import TrackList from "./components/TrackList";
import DownloadQueue from "./components/DownloadQueue";
import ProgressTracker from "./components/ProgressTracker";
import DownloadHistory from "./components/DownloadHistory";
import MetadataEditor from "./components/MetadataEditor";
import SubscriptionManager from "./components/SubscriptionManager";
import { api } from "./services/api";

export default function App() {
  const [playlistId, setPlaylistId] = useState(null);
  const [playlistTitle, setPlaylistTitle] = useState(null);
  const [playlistUrl, setPlaylistUrl] = useState("");
  const [tracks, setTracks] = useState([]);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [metadataEditorOpen, setMetadataEditorOpen] = useState(false);
  const [quality, setQuality] = useState("standard");
  const [outputFormat, setOutputFormat] = useState("m4a");
  const [filenamePattern, setFilenamePattern] = useState("{artist} - {title}");
  const [theme, setTheme] = useState(() => {
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("theme");
      if (saved) return saved;
      return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    return "light";
  });

  useEffect(() => {
    localStorage.setItem("theme", theme);
    if (theme === "dark") {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  }, [theme]);

  const [refreshTick, setRefreshTick] = useState(0);

  const refreshTracks = useCallback(async () => {
    if (!playlistId) return null;
    try {
      const res = await api.listDownloads({ playlist_id: playlistId });
      setTracks(res.data);
      return res.data;
    } catch (err) {
      console.error("Failed to load downloads", err);
      return null;
    }
  }, [playlistId]);

  const requestRefresh = useCallback(() => {
    setRefreshTick((n) => n + 1);
  }, []);

  // Poll only while downloads are active/pending; stop once every track is completed or failed.
  useEffect(() => {
    if (!playlistId) return;
    let cancelled = false;
    let timer = null;
    const tick = async () => {
      const data = await refreshTracks();
      if (cancelled) return;
      const stillActive =
        data === null ||
        data.some((t) => t.status === "downloading" || t.status === "pending");
      if (stillActive) {
        timer = setTimeout(tick, 2000);
      }
    };
    tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [playlistId, refreshTick, refreshTracks]);

  // Apply quality/format/naming changes to pending tracks of the loaded playlist.
  const skipSettingsSync = useRef(true);
  useEffect(() => {
    if (!playlistId) return;
    if (skipSettingsSync.current) {
      skipSettingsSync.current = false;
      return;
    }
    api
      .updatePlaylistSettings(playlistId, {
        quality,
        output_format: outputFormat,
        filename_pattern: filenamePattern,
      })
      .catch((err) => console.error("Failed to update playlist settings", err));
  }, [quality, outputFormat, filenamePattern, playlistId]);

  useEffect(() => {
    // Feature 8: Notification system
    if (!("Notification" in window)) return;
    if (Notification.permission === "default") {
      Notification.requestPermission();
    }
  }, []);

  const notifiedRef = useRef(new Set());
  const prevStatusRef = useRef(new Map());

  useEffect(() => {
    // Notify when a track transitions to completed
    if (!("Notification" in window)) return;
    const prev = prevStatusRef.current;
    tracks.forEach((track) => {
      const wasCompleted = prev.get(track.id) === "completed";
      if (
        track.status === "completed" &&
        prev.has(track.id) &&
        !wasCompleted &&
        !notifiedRef.current.has(track.id) &&
        Notification.permission === "granted"
      ) {
        notifiedRef.current.add(track.id);
        new Notification("Download Complete", {
          body: `${track.track_title || track.title || "Track"} has been downloaded successfully.`,
        });
      }
      prev.set(track.id, track.status);
    });
  }, [tracks]);

  const handlePlaylistLoaded = async (id, title, trackList) => {
    setPlaylistId(id);
    setPlaylistTitle(title);
    setTracks(trackList);
    setSelectedIds(new Set());
    notifiedRef.current = new Set();
    prevStatusRef.current = new Map();
  };

  const handleSelectSubscription = (url) => {
    setPlaylistUrl(url);
    requestAnimationFrame(() => {
      const input = document.getElementById("playlist-url");
      input?.focus();
      input?.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  };

  const handleToggleTrack = (id) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelectedIds(next);
  };

  const handleToggleAll = () => {
    if (tracks.length > 0 && tracks.every((t) => selectedIds.has(t.id))) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(tracks.map((t) => t.id)));
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      <header className="bg-indigo-600 shadow-sm dark:bg-indigo-800">
        <div className="max-w-6xl mx-auto px-4 py-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <Music2 className="h-8 w-8 text-white" />
              <div>
                <h1 className="text-xl font-bold text-white">YT Music Downloader</h1>
                <p className="text-indigo-100 text-sm mt-1">
                  Batch download YouTube Music playlists with resume on failure
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-2">
                <label className="text-xs text-indigo-100 hidden sm:block">Theme:</label>
                <button
                  onClick={() => setTheme(theme === "light" ? "dark" : "light")}
                  className="text-xs bg-indigo-500 text-white px-2 py-1 rounded hover:bg-indigo-400 transition"
                >
                  {theme === "light" ? "🌙 Dark" : "☀️ Light"}
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <label className="text-indigo-100 hidden sm:block">Quality:</label>
                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value)}
                  className="text-xs bg-indigo-500 text-white border-indigo-300 rounded px-2 py-1 focus:ring-indigo-300"
                >
                  <option value="standard">Standard</option>
                  <option value="high">High</option>
                  <option value="lossless">Lossless</option>
                </select>
                <label className="text-indigo-100 hidden sm:block ml-1">Format:</label>
                <select
                  value={outputFormat}
                  onChange={(e) => setOutputFormat(e.target.value)}
                  className="text-xs bg-indigo-500 text-white border-indigo-300 rounded px-2 py-1 focus:ring-indigo-300"
                >
                  <option value="m4a">M4A</option>
                  <option value="mp3">MP3</option>
                  <option value="flac">FLAC</option>
                </select>
                <label className="text-indigo-100 hidden sm:block ml-1">Filename:</label>
                <select
                  value={filenamePattern}
                  onChange={(e) => setFilenamePattern(e.target.value)}
                  className="text-xs bg-indigo-500 text-white border-indigo-300 rounded px-2 py-1 focus:ring-indigo-300"
                >
                  <option value="{artist} - {title}">Artist - Title</option>
                  <option value="{title} - {artist}">Title - Artist</option>
                  <option value="{title}">Title Only</option>
                  <option value="{index} - {title}">{"{index} - Title"}</option>
                  <option value="{artist} - {album} - {title}">{"{artist} - {album} - {title}"}</option>
                </select>
              </div>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-6 space-y-6">
        <PlaylistInput
          onPlaylistLoaded={handlePlaylistLoaded}
          url={playlistUrl}
          onUrlChange={setPlaylistUrl}
          quality={quality}
          outputFormat={outputFormat}
          filenamePattern={filenamePattern}
        />

        <SubscriptionManager
          playlistId={playlistId}
          playlistTitle={playlistTitle}
          onSelectSubscription={handleSelectSubscription}
        />

        {playlistId && (
          <>
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 mb-2 flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <div className="text-indigo-600 dark:text-indigo-400">🎵</div>
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
                      {playlistTitle}
                    </h2>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      {tracks.length} track{tracks.length !== 1 ? "s" : ""}
                    </p>
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 text-sm">
                <span className="text-gray-600 dark:text-gray-300">Selected:</span>
                <span className="font-medium text-indigo-600 dark:text-indigo-400">
                  {selectedIds.size}
                </span>
              </div>
              <button
                onClick={() => setMetadataEditorOpen(true)}
                className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 dark:bg-gray-700 dark:hover:bg-gray-600 text-gray-700 dark:text-gray-200 text-xs rounded transition"
              >
                Edit Metadata
              </button>
              <div className="flex items-center gap-2">
                <label className="text-xs text-gray-600 dark:text-gray-300 hidden sm:block">Quality:</label>
                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value)}
                  className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-100 border border-gray-300 dark:border-gray-600 rounded px-2 py-1 focus:ring-indigo-500 focus:border-indigo-500"
                >
                  <option value="standard">Standard</option>
                  <option value="high">High</option>
                  <option value="lossless">Lossless</option>
                </select>
              </div>
              <div className="flex items-center gap-2">
                <label className="text-xs text-gray-600 dark:text-gray-300 hidden sm:block">Format:</label>
                <select
                  value={outputFormat}
                  onChange={(e) => setOutputFormat(e.target.value)}
                  className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-100 border border-gray-300 dark:border-gray-600 rounded px-2 py-1 focus:ring-indigo-500 focus:border-indigo-500"
                >
                  <option value="m4a">M4A</option>
                  <option value="mp3">MP3</option>
                  <option value="flac">FLAC</option>
                </select>
              </div>
              <div className="flex items-center gap-2">
                <label className="text-xs text-gray-600 dark:text-gray-300 hidden sm:block">Filename:</label>
                <select
                  value={filenamePattern}
                  onChange={(e) => setFilenamePattern(e.target.value)}
                  className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-100 border border-gray-300 dark:border-gray-600 rounded px-2 py-1 focus:ring-indigo-500 focus:border-indigo-500"
                >
                  <option value="{artist} - {title}">Artist - Title</option>
                  <option value="{title} - {artist}">Title - Artist</option>
                  <option value="{title}">Title Only</option>
                  <option value="{index} - {title}">{"{index} - Title"}</option>
                  <option value="{artist} - {album} - {title}">{"{artist} - {album} - {title}"}</option>
                </select>
              </div>
            </div>

            <TrackList
              tracks={tracks}
              selectedIds={selectedIds}
              onToggleTrack={handleToggleTrack}
              onToggleAll={handleToggleAll}
            />

            <ProgressTracker downloads={tracks} />

            <DownloadQueue
              playlistId={playlistId}
              downloads={tracks}
              selectedIds={selectedIds}
              onRefresh={requestRefresh}
            />
            <DownloadHistory
              playlistId={playlistId}
              downloads={tracks}
              onCleared={() => {
                setPlaylistId(null);
                setPlaylistTitle(null);
                setTracks([]);
                setSelectedIds(new Set());
              }}
            />

            {metadataEditorOpen && (
              <MetadataEditor
                tracks={tracks}
                onClose={() => setMetadataEditorOpen(false)}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}
