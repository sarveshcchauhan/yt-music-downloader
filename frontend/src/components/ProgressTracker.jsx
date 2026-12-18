const STATUS_COLORS = {
  pending: "text-gray-600 bg-gray-100",
  downloading: "text-blue-600 bg-blue-100",
  completed: "text-green-600 bg-green-100",
  failed: "text-red-600 bg-red-100",
};

export default function ProgressTracker({ downloads }) {
  const total = downloads.length;
  const completed = downloads.filter((d) => d.status === "completed").length;
  const failed = downloads.filter((d) => d.status === "failed").length;
  const downloading = downloads.filter((d) => d.status === "downloading").length;
  const pending = downloads.filter((d) => d.status === "pending").length;

  const pct = total === 0 ? 0 : Math.round(((completed + failed) / total) * 100);

  if (total === 0) {
    return null;
  }

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 mb-6">
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Overall Progress</span>
        <span className="text-sm font-semibold text-gray-900 dark:text-white">
          {pct}%
        </span>
      </div>
      <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-3">
        <div
          className="bg-indigo-600 h-3 rounded-full transition-all duration-500"
          style={{ width: `${pct}%` }}
        />
      </div>
      <div className="mt-2 flex flex-wrap gap-4 text-xs">
        <span className={`flex items-center gap-1 ${STATUS_COLORS.pending}`}>
          {pending} pending
        </span>
        <span className={`flex items-center gap-1 ${STATUS_COLORS.downloading}`}>
          {downloading} downloading
        </span>
        <span className={`flex items-center gap-1 ${STATUS_COLORS.completed}`}>
          {completed} completed
        </span>
        <span className={`flex items-center gap-1 ${STATUS_COLORS.failed}`}>
          {failed} failed
        </span>
      </div>
    </div>
  );
}
