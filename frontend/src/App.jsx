import { useState, useEffect } from "react";
import { Music2 } from "lucide-react";
import PlaylistInput from "./components/PlaylistInput";
import TrackList from "./components/TrackList";
import DownloadQueue from "./components/DownloadQueue";
import ProgressTracker from "./components/ProgressTracker";
import DownloadHistory from "./components/DownloadHistory";
import MetadataEditor from "./components/MetadataEditor";
import { api } from "./services/api";

export default function App() {
  const [playlistId, setPlaylistId] = useState(null);
  const [playlistTitle, setPlaylistTitle] = useState(null);
  const [tracks, setTracks] = useState([]);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [metadataEditorOpen, setMetadataEditorOpen] = useState(false);
  const [quality, setQuality] = useState("standard");
  const [outputFormat, setOutputFormat] = useState("m4a");

  useEffect(() => {
    if (!playlistId) return;
    const load = async () => {
      try {
        const res = await api.listDownloads({ playlist_id: playlistId });
        setTracks(res.data);
      } catch (err) {
        console.error("Failed to load downloads", err);
      }
    };
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [playlistId]);

  const handlePlaylistLoaded = async (id, title, trackList) => {
    setPlaylistId(id);
    setPlaylistTitle(title);
    setTracks(trackList);
    setSelectedIds(new Set());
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
    <div className="min-h-screen bg-gray-50">
      <header className="bg-indigo-600 shadow-sm">
        <div className="max-w-6xl mx-auto px-4 py-4">
          <div className="flex items-center gap-3">
            <Music2 className="h-8 w-8 text-white" />
            <h1 className="text-xl font-bold text-white">YT Music Downloader</h1>
          </div>
          <p className="text-indigo-100 text-sm mt-1">
            Batch download YouTube Music playlists with resume on failure
          </p>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-6 space-y-6">
        <PlaylistInput onPlaylistLoaded={handlePlaylistLoaded} quality={quality} outputFormat={outputFormat} />

        {playlistId && (
          <>
            <div className="bg-white rounded-xl shadow p-4 mb-2 flex items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <div className="text-indigo-600">🎵</div>
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">
                      {playlistTitle}
                    </h2>
                    <p className="text-sm text-gray-500">
                      {tracks.length} track{tracks.length !== 1 ? "s" : ""}
                    </p>
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 text-sm">
                <span className="text-gray-600">Selected:</span>
                <span className="font-medium text-indigo-600">
                  {selectedIds.size}
                </span>
              </div>
              <button
                onClick={() => setMetadataEditorOpen(true)}
                className="px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-700 text-xs rounded transition"
              >
                Edit Metadata
              </button>
              <div className="flex items-center gap-2">
                <label className="text-xs text-gray-600 hidden sm:block">Quality:</label>
                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value)}
                  className="text-xs bg-gray-100 border border-gray-300 rounded px-2 py-1 focus:ring-indigo-500 focus:border-indigo-500"
                >
                  <option value="standard">Standard</option>
                  <option value="high">High</option>
                  <option value="lossless">Lossless</option>
                </select>
              </div>
              <div className="flex items-center gap-2">
                <label className="text-xs text-gray-600 hidden sm:block">Format:</label>
                <select
                  value={outputFormat}
                  onChange={(e) => setOutputFormat(e.target.value)}
                  className="text-xs bg-gray-100 border border-gray-300 rounded px-2 py-1 focus:ring-indigo-500 focus:border-indigo-500"
                >
                  <option value="m4a">M4A</option>
                  <option value="mp3">MP3</option>
                  <option value="flac">FLAC</option>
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

            <DownloadQueue playlistId={playlistId} />
            <DownloadHistory
              playlistId={playlistId}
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
