import axios from "axios";

const API_BASE = "/api";

export const api = {
  getPlaylist: (url, quality = "standard", output_format = "m4a") =>
    axios.post(`${API_BASE}/playlist`, { url, quality, output_format }),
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
  scheduleDownloads: (trackIds, scheduledTime) =>
    axios.post(`${API_BASE}/downloads/schedule/${encodeURIComponent(scheduledTime)}`, { track_ids: trackIds }),
  listSchedules: () => axios.get(`${API_BASE}/downloads/schedules`),
};
