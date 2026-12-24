import { useEffect } from "react";
import { COLORS, LEVELS, formatTime } from "./risk.js";

export default function HeatmapControl({ heatmap, hour, setHour, playing, setPlaying, visible, setVisible }) {
  const last = heatmap.hours.length - 1;

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setHour((h) => (h >= last ? 0 : h + 1)), 400);
    return () => clearInterval(timer);
  }, [playing, last, setHour]);

  return (
    <div className="heatmap-control">
      <div className="heat-head">
        <label>
          <input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />
          Weather heatmap
        </label>
        <span>
          +{hour}h · {formatTime(heatmap.hours[hour])}
        </span>
      </div>
      <div className="heat-row">
        <button className="play" onClick={() => setPlaying(!playing)} aria-label={playing ? "Pause" : "Play"}>
          {playing ? "❚❚" : "▶"}
        </button>
        <input
          type="range"
          min="0"
          max={last}
          value={hour}
          onChange={(e) => {
            setPlaying(false);
            setHour(Number(e.target.value));
          }}
        />
      </div>
      <div className="legend">
        {LEVELS.map((name, i) => (
          <span key={name}>
            <i style={{ background: COLORS[i] }} />
            {name}
          </span>
        ))}
      </div>
      <small className="hint">
        Risk for your load if driven at that hour. The ▲ marker shows where the selected route puts the
        truck then.
      </small>
    </div>
  );
}
