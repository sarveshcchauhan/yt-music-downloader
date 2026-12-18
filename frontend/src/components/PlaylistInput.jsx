import { useState } from "react";
import { Play, Copy, CheckCircle2, AlertCircle } from "lucide-react";
import { api } from "../services/api";

export default function PlaylistInput({ onPlaylistLoaded, url = "", onUrlChange, quality = "standard", outputFormat = "m4a", filenamePattern = "{artist} - {title}" }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);

  const setUrl = (value) => {
    if (onUrlChange) onUrlChange(value);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setSuccess(false);
    try {
      const res = await api.getPlaylist(url, quality, outputFormat, filenamePattern);
      const { playlist_id, playlist_title, tracks } = res.data;
      onPlaylistLoaded(playlist_id, playlist_title, tracks);
      setSuccess(true);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "Failed to load playlist");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
      <div className="flex flex-col md:flex-row gap-4">
        <form onSubmit={handleSubmit} className="flex-1 min-w-0">
          <div className="flex gap-2">
            <input
              id="playlist-url"
              type="text"
              placeholder="Paste YouTube Music playlist URL"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              className="flex-1 min-w-0 px-4 py-2.5 rounded-lg border border-gray-300 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100 focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none"
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !url.trim()}
              className="px-6 py-2.5 rounded-lg bg-indigo-600 text-white font-medium disabled:opacity-50 disabled:cursor-not-allowed hover:bg-indigo-700 transition"
            >
              {loading ? "Loading..." : "Import"}
            </button>
          </div>
        </form>
      </div>
      {error && (
        <div className="mt-3 flex items-start gap-2 text-sm text-red-600 bg-red-50 dark:bg-red-950 rounded-lg p-3">
          <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
          <p>{error}</p>
        </div>
      )}
      {success && (
        <div className="mt-3 flex items-center gap-2 text-sm text-green-600 bg-green-50 dark:bg-green-950 rounded-lg p-3">
          <CheckCircle2 className="h-4 w-4 flex-shrink-0" />
          <p>Playlist imported successfully</p>
        </div>
      )}
    </div>
  );
}
