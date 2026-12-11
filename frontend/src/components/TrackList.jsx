import { Music2, Download, Image } from "lucide-react";

export default function TrackList({
  tracks,
  selectedIds,
  onToggleTrack,
  onToggleAll,
}) {
  if (!tracks || tracks.length === 0) {
    return (
      <div className="bg-white rounded-xl shadow p-6 text-center text-gray-500">
        <Music2 className="mx-auto h-12 w-12 opacity-20 mb-3" />
        <p>No tracks yet. Import a playlist to get started.</p>
      </div>
    );
  }

  const allSelected = tracks.length > 0 && tracks.every((t) => selectedIds.has(t.id));

  return (
    <div className="bg-white rounded-xl shadow overflow-hidden">
      <div className="border-b border-gray-200 bg-gray-50 px-4 py-3 flex items-center justify-between">
        <label className="flex items-center gap-2 cursor-pointer select-none" onClick={onToggleAll}>
          <input
            type="checkbox"
            checked={allSelected}
            onChange={onToggleAll}
            className="rounded text-indigo-600 focus:ring-indigo-500"
          />
          <span className="text-sm font-medium text-gray-700">Select all ({tracks.length})</span>
        </label>
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <Image className="h-3 w-3" /> <span>Title</span>
          <Download className="h-3 w-3 ml-4" /> <span>Action</span>
        </div>
      </div>
      <div className="divide-y divide-gray-100 max-h-[500px] overflow-y-auto">
        {tracks.map((track) => {
          const isSelected = selectedIds.has(track.id);
          return (
            <div
              key={track.id}
              className="px-4 py-3 flex items-center gap-3 hover:bg-gray-50 transition group"
            >
              <label className="flex items-center gap-2 cursor-pointer select-none" onClick={() => onToggleTrack(track.id)}>
                <input
                  type="checkbox"
                  checked={isSelected}
                  onChange={() => onToggleTrack(track.id)}
                  className="rounded text-indigo-600 focus:ring-indigo-500"
                />
              </label>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  {track.thumbnail && (
                    <img
                      src={track.thumbnail}
                      alt=""
                      className="h-10 w-10 rounded object-cover bg-gray-100"
                    />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium text-gray-900 truncate">
                      {track.track_title || track.title}
                    </div>
                    <div className="text-xs text-gray-500 truncate">
                      {track.artist && track.album
                        ? `${track.artist} · ${track.album}`
                        : track.video_id || ""}
                    </div>
                  </div>
                </div>
              </div>
              <div className="text-right">
                <span className="text-xs font-medium text-gray-400">
                  {track.duration ? Math.floor(track.duration / 60) + ":" + String(track.duration % 60).padStart(2, "0") : "--:--"}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
