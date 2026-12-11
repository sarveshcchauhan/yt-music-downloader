import { useEffect, useState } from "react";
import { Play, Pause, RefreshCw, Download, CheckCircle2, AlertCircle, X } from "lucide-react";
import { api } from "../services/api";

const STATUS_COLORS = {
  pending: "bg-gray-100 text-gray-600",
  downloading: "bg-blue-100 text-blue-700",
  completed: "bg-green-100 text-green-700",
  failed: "bg-red-100 text-red-700",
};

export default function DownloadQueue({ playlistId }) {
  const [downloads, setDownloads] = useState([]);
  const [pollTimer, setPollTimer] = useState(null);

  useEffect(() => {
    fetchDownloads();
    const timer = setInterval(fetchDownloads, 2000);
    setPollTimer(timer);
    return () => clearInterval(timer);
  }, [playlistId]);

  const fetchDownloads = async () => {
    try {
      const res = await api.listDownloads({ playlist_id: playlistId });
      setDownloads(res.data);
    } catch (err) {
      console.error("Failed to fetch downloads", err);
    }
  };

  const handleStart = async () => {
    const ids = downloads.map((d) => d.id);
    await api.startDownloads(ids);
    fetchDownloads();
  };

  const handleRetry = async (id) => {
    await api.retryDownload(id);
    fetchDownloads();
  };

  const handleRetryAll = async () => {
    await api.retryAllFailed();
    fetchDownloads();
  };

  const handlePause = async (id) => {
    await api.pauseDownload(id);
    fetchDownloads();
  };

  const handleDelete = async (id) => {
    await api.deleteDownload(id);
    fetchDownloads();
  };

  const statusCount = (status) =>
    downloads.filter((d) => d.status === status).length;

  const hasPendingOrFailed =
    downloads.some((d) => d.status === "pending" || d.status === "failed");

  return (
    <div className="bg-white rounded-xl shadow overflow-hidden">
      <div className="border-b border-gray-200 bg-gray-50 px-4 py-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900">Download Queue</h2>
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium text-gray-500">
            {statusCount("completed")} done &bull;
            {statusCount("failed")} failed &bull;
            {statusCount("downloading")} downloading &bull;
            {statusCount("pending")} pending
          </span>
        </div>
      </div>

      {downloads.length === 0 ? (
        <div className="p-8 text-center text-gray-500">
          <Download className="mx-auto h-10 w-10 opacity-30 mb-3" />
          <p>No downloads yet. Import a playlist and select tracks.</p>
        </div>
      ) : (
        <div className="divide-y divide-gray-100 max-h-[600px] overflow-y-auto">
          {downloads.map((track) => (
            <div key={track.id} className="px-4 py-3 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <img
                    src={track.thumbnail || ""}
                    alt=""
                    className="h-8 w-8 rounded object-cover bg-gray-100"
                    onError={(e) => (e.target.style.display = "none")}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium text-gray-900 truncate">
                      {track.track_title}
                    </div>
                    <div className="text-xs text-gray-500 truncate">
                      {track.artist && track.album
                        ? `${track.artist} · ${track.album}`
                        : track.video_id || ""}
                    </div>
                  </div>
                </div>
              </div>

              {/* Progress / status column */}
              <div className="w-64">
                {track.status === "downloading" ? (
                  <>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs text-gray-500">Downloading</span>
                      <span className="text-xs font-medium text-blue-600">
                        {track.progress}%
                      </span>
                    </div>
                    <div className="w-full bg-gray-200 rounded-full h-2">
                      <div
                        className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                        style={{ width: `${track.progress}%` }}
                      />
                    </div>
                    <button
                      onClick={() => handlePause(track.id)}
                      className="mt-1.5 text-xs text-blue-600 hover:underline"
                    >
                      <Pause className="h-3 w-3 mr-1 inline" /> Pause
                    </button>
                  </>
                ) : track.status === "completed" ? (
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-green-600">
                      <CheckCircle2 className="h-3 w-3 inline mr-1" />
                      Completed
                    </span>
                  </div>
                ) : track.status === "failed" ? (
                  <div className="flex flex-col gap-1">
                    <span className="text-xs text-red-600">
                      <AlertCircle className="h-3 w-3 inline mr-1" />
                      Failed
                    </span>
                    {track.retry_count > 0 && (
                      <span className="text-xs text-gray-500">
                        Retry {track.retry_count}/{track.max_retries}
                      </span>
                    )}
                    <button
                      onClick={() => handleRetry(track.id)}
                      className="mt-1.5 text-xs text-red-600 hover:underline"
                    >
                      <RefreshCw className="h-3 w-3 mr-1 inline" /> Retry
                    </button>
                    {track.error_message && (
                      <div className="mt-1 text-[10px] text-red-500 truncate">
                        {track.error_message}
                      </div>
                    )}
                  </div>
                ) : (
                  // pending
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-gray-500">Pending</span>
                  </div>
                )}
              </div>

              {/* Action buttons */}
              <div className="flex items-center gap-2">
                {track.status === "pending" && (
                  <button
                    onClick={() => handleRetry(track.id)}
                    className="p-1.5 text-gray-400 hover:text-indigo-600"
                    title="Download"
                  >
                    <Download className="h-4 w-4" />
                  </button>
                )}
                {track.status === "failed" && (
                  <button
                    onClick={() => handleRetry(track.id)}
                    className="p-1.5 text-red-600 hover:bg-red-50 rounded"
                    title="Retry"
                  >
                    <RefreshCw className="h-4 w-4" />
                  </button>
                )}
                {track.status === "completed" && track.file_path && (
                  <a
                    href={`/files/${encodeURIComponent(
                      track.file_path.split("/").pop()
                    )}`}
                    download
                    className="p-1.5 text-green-600 hover:bg-green-50 rounded"
                    title="Download file"
                  >
                    <Download className="h-4 w-4" />
                  </a>
                )}
                <button
                  onClick={() => handleDelete(track.id)}
                  className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded"
                  title="Remove"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {downloads.length > 0 && hasPendingOrFailed && (
        <div className="border-t border-gray-200 bg-gray-50 px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <button
              onClick={handleStart}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 transition"
            >
              <Play className="h-4 w-4" /> Start selected downloads
            </button>
          </div>
          <button
            onClick={handleRetryAll}
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-red-100 text-red-700 text-sm font-medium hover:bg-red-200 transition"
          >
            <RefreshCw className="h-4 w-4" /> Retry all failed
          </button>
        </div>
      )}
    </div>
  );
}
