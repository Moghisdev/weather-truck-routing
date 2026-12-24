// Mirrors backend/planner/risk.py level order.
export const LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"];
export const COLORS = ["#2e9e5b", "#e8c21c", "#f08a24", "#d63c2f", "#7a1fa2"];

export function formatDuration(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.round((seconds % 3600) / 60);
  return `${h}h ${String(m).padStart(2, "0")}m`;
}

export function formatTime(ts) {
  return new Date(ts * 1000).toLocaleString([], {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** Position along a route after `seconds` of driving, or null outside the trip. */
export function positionAt(geometry, seconds) {
  if (seconds < 0 || seconds > geometry[geometry.length - 1][3]) return null;
  let lo = 0;
  let hi = geometry.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (geometry[mid][3] <= seconds) lo = mid;
    else hi = mid;
  }
  const [lat1, lon1, , s1] = geometry[lo];
  const [lat2, lon2, , s2] = geometry[hi];
  const t = s2 > s1 ? (seconds - s1) / (s2 - s1) : 0;
  return [lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t];
}
