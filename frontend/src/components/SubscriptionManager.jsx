import { useEffect, useState } from "react";
import { Bell, RefreshCw, Trash2, Plus } from "lucide-react";
import { api } from "../services/api";

export default function SubscriptionManager({ playlistId, playlistTitle, onSelectSubscription }) {
  const [subscriptions, setSubscriptions] = useState([]);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const res = await api.listSubscriptions();
      setSubscriptions(res.data);
    } catch (err) {
      console.error("Failed to load subscriptions", err);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const flash = (text) => {
    setMessage(text);
    setTimeout(() => setMessage(""), 4000);
  };

  const subscriptionUrl = (sub) => {
    if (sub.channel_url) return sub.channel_url;
    if (/^https?:\/\//i.test(sub.playlist_id)) return sub.playlist_id;
    return `https://music.youtube.com/playlist?list=${encodeURIComponent(sub.playlist_id)}`;
  };

  const handleRowSelect = (sub) => {
    if (onSelectSubscription) onSelectSubscription(subscriptionUrl(sub));
  };

  const addSubscription = async (pid, ptitle, channelUrl = null) => {
    if (!pid) return;
    try {
      const payload = { playlist_id: pid, playlist_title: ptitle || pid };
      if (channelUrl) payload.channel_url = channelUrl;
      await api.addSubscription(payload);
      await load();
      flash("Subscribed");
    } catch (err) {
      flash(err.response?.data?.detail || "Failed to subscribe");
    }
  };

  const handleSubscribeCurrent = async () => {
    if (!playlistId) return;
    await addSubscription(playlistId, playlistTitle || playlistId);
  };

  const handleSubscribeManual = async (e) => {
    e.preventDefault();
    if (!url.trim()) return;
    const value = url.trim();
    const isChannel = /youtube\.com\/(@|channel\/|c\/|user\/)/.test(value) && !value.includes("list=");
    if (isChannel) {
      await addSubscription(value, title.trim() || value, value);
    } else {
      await addSubscription(value, title.trim() || value);
    }
    setUrl("");
    setTitle("");
  };

  const handleSync = async (pid) => {
    setBusy(true);
    try {
      const res = await api.syncSubscription(pid);
      flash(`Synced: ${res.data.new_tracks?.length || 0} new track(s)`);
      await load();
    } catch (err) {
      flash(err.response?.data?.detail || "Sync failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSyncAll = async () => {
    setBusy(true);
    try {
      const res = await api.syncAllSubscriptions();
      const total = res.data.results.reduce((n, r) => n + (r.new_tracks?.length || 0), 0);
      flash(`Synced ${res.data.synced} subscription(s), ${total} new track(s)`);
      await load();
    } catch (err) {
      flash(err.response?.data?.detail || "Sync failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRemove = async (pid) => {
    await api.deleteSubscription(pid);
    await load();
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 mb-6">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <Bell className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Playlist / Channel Tracking</h2>
        </div>
        <div className="flex items-center gap-2">
          {playlistId && (
            <button
              onClick={handleSubscribeCurrent}
              className="text-xs px-3 py-1.5 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 transition"
            >
              Track current playlist
            </button>
          )}
          {subscriptions.length > 0 && (
            <button
              onClick={handleSyncAll}
              disabled={busy}
              className="text-xs px-3 py-1.5 rounded-lg bg-indigo-100 text-indigo-700 hover:bg-indigo-200 disabled:opacity-50 transition"
            >
              <RefreshCw className={`h-3 w-3 inline mr-1 ${busy ? "animate-spin" : ""}`} />
              Sync all
            </button>
          )}
        </div>
      </div>

      <form onSubmit={handleSubscribeManual} className="flex flex-wrap gap-2 mb-3">
        <input
          type="text"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="Playlist or channel URL"
          className="flex-1 min-w-[200px] px-3 py-1.5 text-sm rounded-lg border border-gray-300 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100 outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Title (optional)"
          className="w-44 px-3 py-1.5 text-sm rounded-lg border border-gray-300 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100 outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <button
          type="submit"
          disabled={!url.trim()}
          className="px-3 py-1.5 text-xs font-medium rounded-lg bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-600 disabled:opacity-50 transition"
        >
          <Plus className="h-3 w-3 inline mr-1" /> Subscribe
        </button>
      </form>

      {subscriptions.length === 0 ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">No tracked playlists or channels yet.</p>
      ) : (
        <ul className="divide-y divide-gray-100 dark:divide-gray-700">
          {subscriptions.map((sub) => (
            <li
              key={sub.playlist_id}
              onClick={() => handleRowSelect(sub)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  handleRowSelect(sub);
                }
              }}
              role="button"
              tabIndex={0}
              title="Load this URL in the playlist input"
              className="py-2 px-2 -mx-2 rounded-lg flex items-center justify-between gap-3 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-700/50 focus:outline-none focus:ring-2 focus:ring-indigo-500 transition"
            >
              <div className="min-w-0">
                <div className="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">
                  {sub.playlist_title}
                </div>
                <div className="text-xs text-gray-500 dark:text-gray-400 truncate">
                  {sub.channel_url || sub.playlist_id}
                  {sub.last_checked ? ` · checked ${new Date(sub.last_checked).toLocaleString()}` : ""}
                </div>
              </div>
              <div
                className="flex items-center gap-1"
                onClick={(e) => e.stopPropagation()}
                onKeyDown={(e) => e.stopPropagation()}
              >
                <button
                  onClick={() => handleSync(sub.playlist_id)}
                  disabled={busy}
                  className="p-1.5 text-indigo-600 hover:bg-indigo-50 rounded disabled:opacity-50"
                  title="Sync now"
                >
                  <RefreshCw className="h-4 w-4" />
                </button>
                <button
                  onClick={() => handleRemove(sub.playlist_id)}
                  className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded"
                  title="Remove subscription"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {message && <p className="mt-2 text-xs text-indigo-600 dark:text-indigo-300">{message}</p>}
    </div>
  );
}
