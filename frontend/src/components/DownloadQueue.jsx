import { useState } from "react";
import { Play, Pause, RefreshCw, Download, CheckCircle2, AlertCircle, X, Clock } from "lucide-react";
import { api } from "../services/api";

export default function DownloadQueue({ playlistId, downloads = [], selectedIds = new Set(), onRefresh = () => {} }) {
  const [scheduledAt, setScheduledAt] = useState("");
  const [scheduleMsg, setScheduleMsg] = useState("");

  const handleStart = async () => {
    const all = downloads
      .filter((d) => d.status !== "downloading" && d.status !== "completed")
      .map((d) => d.id);
    const selected = selectedIds && selectedIds.size > 0
      ? downloads.filter((d) => selectedIds.has(d.id)).map((d) => d.id)
      : all;
    const ids = selected.length > 0 ? selected : all;
    if (ids.length === 0) return;
    await api.startDownloads(ids);
    onRefresh();
  };

  const handleRetry = async (id) => {
    await api.retryDownload(id);
    onRefresh();
  };

  const handleRetryAll = async () => {
    await api.retryAllFailed();
    onRefresh();
  };

  const handlePause = async (id) => {
    await api.pauseDownload(id);
    onRefresh();
  };

  const handleDelete = async (id) => {
    await api.deleteDownload(id);
    onRefresh();
  };

  const handleSchedule = async () => {
    if (!scheduledAt) return;
    const all = downloads
      .filter((d) => d.status !== "downloading" && d.status !== "completed")
      .map((d) => d.id);
    const selected = selectedIds && selectedIds.size > 0
      ? downloads.filter((d) => selectedIds.has(d.id)).map((d) => d.id)
      : all;
    const ids = selected.length > 0 ? selected : all;
    if (ids.length === 0) return;
    try {
      await api.scheduleDownloads(ids, new Date(scheduledAt).toISOString());
      setScheduleMsg(`Scheduled ${ids.length} track(s)`);
      setTimeout(() => setScheduleMsg(""), 3000);
      onRefresh();
    } catch (err) {
      setScheduleMsg(err.response?.data?.detail || "Scheduling failed");
    }
  };

  const statusCount = (status) =>
    downloads.filter((d) => d.status === status).length;

  const hasPendingOrFailed =
    downloads.some((d) => d.status === "pending" || d.status === "failed");

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
      <div className="border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-700 px-4 py-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Download Queue</h2>
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium text-gray-500 dark:text-gray-300">
            {statusCount("completed")} done &bull;
            {statusCount("failed")} failed &bull;
            {statusCount("downloading")} downloading &bull;
            {statusCount("pending")} pending
          </span>
        </div>
      </div>

      {downloads.length === 0 ? (
        <div className="p-8 text-center text-gray-500 dark:text-gray-400">
          <Download className="mx-auto h-10 w-10 opacity-30 mb-3" />
          <p>No downloads yet. Import a playlist and select tracks.</p>
        </div>
      ) : (
        <div className="divide-y divide-gray-100 dark:divide-gray-700 max-h-[600px] overflow-y-auto">
          {downloads.map((track) => (
            <div key={track.id} className="px-4 py-3 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <img
                    src={track.thumbnail_url || track.thumbnail || ""}
                    alt=""
                    className="h-8 w-8 rounded object-cover bg-gray-100"
                    onError={(e) => (e.target.style.display = "none")}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">
                      {track.track_title}
                    </div>
                    <div className="text-xs text-gray-500 dark:text-gray-400 truncate">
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
                      <span className="text-xs text-gray-500 dark:text-gray-400">Downloading</span>
                      <span className="text-xs font-medium text-blue-600">
                        {track.progress}%
                      </span>
                    </div>
                    <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-2">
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
                      <span className="text-xs text-gray-500 dark:text-gray-400">
                        Retry {track.retry_count}/{track.max_retries}
                      </span>
                    )}
                    {track.error_message && (
                      <div className="mt-1 text-[10px] text-red-500 truncate" title={track.error_message}>
                        {track.error_message}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-gray-500 dark:text-gray-400">Pending</span>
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
                      track.file_path.split(/[\\/]/).pop()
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

      {downloads.length > 0 && (
        <div className="border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-700 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              onClick={handleStart}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 transition"
            >
              <Play className="h-4 w-4" /> Start {selectedIds && selectedIds.size > 0 ? "selected" : "pending"} downloads
            </button>
            {hasPendingOrFailed && (
              <button
                onClick={handleRetryAll}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-red-100 text-red-700 text-sm font-medium hover:bg-red-200 transition"
              >
                <RefreshCw className="h-4 w-4" /> Retry all failed
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-gray-500 dark:text-gray-300" />
            <input
              type="datetime-local"
              value={scheduledAt}
              onChange={(e) => setScheduledAt(e.target.value)}
              className="text-xs px-2 py-1.5 rounded border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
            />
            <button
              onClick={handleSchedule}
              disabled={!scheduledAt}
              className="px-3 py-1.5 rounded-lg bg-indigo-100 text-indigo-700 text-xs font-medium hover:bg-indigo-200 disabled:opacity-50 transition"
            >
              Schedule
            </button>
            {scheduleMsg && (
              <span className="text-xs text-indigo-600 dark:text-indigo-300">{scheduleMsg}</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
