import axios from "axios";

const API_BASE = "/api";

export const api = {
  getPlaylist: (url, quality = "standard", outputFormat = "m4a", filenamePattern = "{artist} - {title}") =>
    axios.post(`${API_BASE}/playlist`, { url, quality, output_format: outputFormat, filename_pattern: filenamePattern }),
  listDownloads: (params) => axios.get(`${API_BASE}/downloads`, { params }),
  startDownloads: (trackIds) =>
    axios.post(`${API_BASE}/downloads/start`, { track_ids: trackIds }),
  retryDownload: (id) => axios.post(`${API_BASE}/downloads/${id}/retry`),
  retryAllFailed: () => axios.post(`${API_BASE}/downloads/retry-failed`),
  pauseDownload: (id) => axios.post(`${API_BASE}/downloads/${id}/pause`),
  deleteDownload: (id) => axios.delete(`${API_BASE}/downloads/${id}`),
  clearPlaylist: (id) => axios.delete(`${API_BASE}/playlist/${encodeURIComponent(id)}`),
  batchUpdateMetadata: (updates) =>
    axios.put(`${API_BASE}/downloads/batch-metadata`, updates),
  updateTrackMetadata: (id, meta) =>
    axios.put(`${API_BASE}/downloads/${id}/metadata`, meta),
  updatePlaylistSettings: (playlistId, settings) =>
    axios.put(`${API_BASE}/playlist/settings`, { playlist_id: playlistId, ...settings }),
  scheduleDownloads: (trackIds, scheduledTime) =>
    axios.post(`${API_BASE}/downloads/schedule`, { track_ids: trackIds, scheduled_time: scheduledTime }),
  listSchedules: () => axios.get(`${API_BASE}/downloads/schedules`),
  listSubscriptions: () => axios.get(`${API_BASE}/subscriptions`),
  addSubscription: (payload) => axios.post(`${API_BASE}/subscriptions`, payload),
  deleteSubscription: (playlistId) =>
    axios.delete(`${API_BASE}/subscriptions/${encodeURIComponent(playlistId)}`),
  syncSubscription: (playlistId) =>
    axios.post(`${API_BASE}/subscriptions/sync/${encodeURIComponent(playlistId)}`),
  syncAllSubscriptions: () => axios.post(`${API_BASE}/subscriptions/sync-all`),
};
