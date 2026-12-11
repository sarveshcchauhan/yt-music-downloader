import { useEffect, useState } from "react";
import { Clock, Download, AlertCircle, Trash2 } from "lucide-react";
import { api } from "../services/api";

export default function DownloadHistory({ playlistId, onCleared }) {
  const [downloads, setDownloads] = useState([]);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await api.listDownloads({ playlist_id: playlistId });
        setDownloads(res.data);
      } catch (err) {
        console.error("Failed to load history", err);
      }
    };
    load();
  }, [playlistId]);

  const completed = downloads.filter((d) => d.status === "completed");
  const failed = downloads.filter((d) => d.status === "failed");

  const handleClearHistory = async () => {
    if (window.confirm("Are you sure you want to clear the playlist and history?")) {
      try {
        await api.clearPlaylist(playlistId);
        if (onCleared) onCleared();
      } catch (err) {
        console.error("Failed to clear history", err);
      }
    }
  };

  return (
    <div className="bg-white rounded-xl shadow overflow-hidden">
      <div className="border-b border-gray-200 bg-gray-50 px-4 py-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900">Download History</h2>
        {downloads.length > 0 && (
          <button
            onClick={handleClearHistory}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-red-600 bg-red-50 hover:bg-red-100 rounded-lg transition"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear History / Reset
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 p-4">
        <div className="bg-green-50 border border-green-100 rounded-lg p-4">
          <div className="flex items-center gap-2 mb-2">
            <Download className="h-5 w-5 text-green-600" />
            <span className="text-sm font-medium text-green-800">Completed ({completed.length})</span>
          </div>
          {completed.length === 0 ? (
            <p className="text-sm text-green-600">No completed downloads yet.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {completed.map((d) => (
                <li key={d.id} className="flex items-center justify-between">
                  <span className="text-gray-700 truncate max-w-[200px]" title={d.track_title}>
                    {d.track_title}
                  </span>
                  {d.file_path && (
                    <a
                      href={`/files/${encodeURIComponent(d.file_path.split("/").pop())}`}
                      download
                      className="text-xs text-indigo-600 hover:underline"
                    >
                      Save
                    </a>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="bg-red-50 border border-red-100 rounded-lg p-4">
          <div className="flex items-center gap-2 mb-2">
            <AlertCircle className="h-5 w-5 text-red-600" />
            <span className="text-sm font-medium text-red-800">Failed ({failed.length})</span>
          </div>
          {failed.length === 0 ? (
            <p className="text-sm text-red-600">No failed downloads.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {failed.map((d) => (
                <li key={d.id} className="flex flex-col gap-1">
                  <span className="text-gray-700 truncate max-w-[200px]" title={d.track_title}>
                    {d.track_title}
                  </span>
                  <span className="text-xs text-red-500 truncate" title={d.error_message}>
                    {d.error_message || "Unknown error"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
