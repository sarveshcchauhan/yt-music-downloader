import { useState } from "react";
import { Save, Pencil } from "lucide-react";
import { api } from "../services/api";

export default function MetadataEditor({
  tracks,
  onClose,
  onSaved,
}) {
  const [edits, setEdits] = useState(new Map());
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  const handleChange = (id, field, value) => {
    const next = new Map(edits);
    next.set(id, { ...(next.get(id) || {}), [field]: value });
    setEdits(next);
    setSaved(false);
  };

  const handleSave = async () => {
    const updates = Array.from(edits.entries()).map(([id, changes]) => ({
      id,
      ...changes,
    }));
    setSaving(true);
    try {
      await api.batchUpdateMetadata(updates);
      setSaved(true);
      setEdits(new Map());
      if (onSaved) onSaved();
      setTimeout(() => setSaved(false), 2000);
    } catch (err) {
      console.error("Failed to save metadata", err);
    } finally {
      setSaving(false);
    }
  };

  if (!tracks || tracks.length === 0) return null;

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 border border-indigo-100 dark:border-gray-600">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Pencil className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
          <h3 className="font-semibold text-gray-900 dark:text-white">Bulk Metadata Editor</h3>
        </div>
        <button
          onClick={onClose}
          className="text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 underline"
        >
          Close
        </button>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 dark:bg-gray-700">
            <tr>
              <th className="px-3 py-2 text-left text-gray-500 dark:text-gray-300">Title</th>
              <th className="px-3 py-2 text-left text-gray-500 dark:text-gray-300">Artist</th>
              <th className="px-3 py-2 text-left text-gray-500 dark:text-gray-300">Album</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
            {tracks.map((track) => {
              const edit = edits.get(track.id) || {};
              return (
                <tr key={track.id} className="hover:bg-gray-50 dark:hover:bg-gray-700 group">
                  <td className="px-3 py-2">
                    <input
                      type="text"
                      value={edit.track_title ?? track.track_title ?? ""}
                      onChange={(e) => handleChange(track.id, "track_title", e.target.value)}
                      className="w-full min-w-[160px] px-2 py-1 bg-gray-100 dark:bg-gray-700 dark:text-gray-100 border border-gray-300 dark:border-gray-600 rounded focus:ring-2 focus:ring-indigo-500 focus:bg-white dark:focus:bg-gray-600 outline-none"
                      placeholder="Title"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="text"
                      value={edit.artist ?? track.artist ?? ""}
                      onChange={(e) =>
                        handleChange(track.id, "artist", e.target.value)
                      }
                      className="w-full px-2 py-1 bg-gray-100 dark:bg-gray-700 dark:text-gray-100 border border-gray-300 dark:border-gray-600 rounded focus:ring-2 focus:ring-indigo-500 focus:bg-white dark:focus:bg-gray-600 outline-none"
                      placeholder="Artist"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="text"
                      value={edit.album ?? track.album ?? ""}
                      onChange={(e) =>
                        handleChange(track.id, "album", e.target.value)
                      }
                      className="w-full px-2 py-1 bg-gray-100 dark:bg-gray-700 dark:text-gray-100 border border-gray-300 dark:border-gray-600 rounded focus:ring-2 focus:ring-indigo-500 focus:bg-white dark:focus:bg-gray-600 outline-none"
                      placeholder="Album"
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex items-center gap-2">
        {saved && (
          <span className="text-xs text-green-600 flex items-center gap-1">
            <Save className="h-3 w-3" /> Saved
          </span>
        )}
        <button
          onClick={handleSave}
          disabled={edits.size === 0 || saving}
          className="ml-auto px-4 py-2 bg-indigo-600 text-white rounded hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition"
        >
          {saving ? "Saving..." : "Save All Changes"}
        </button>
      </div>
    </div>
  );
}
