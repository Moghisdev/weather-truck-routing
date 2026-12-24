import { COLORS, LEVELS, formatTime } from "./risk.js";

export default function CheckpointTable({ route, onFocus }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Mile</th>
            <th>ETA</th>
            <th>Wind</th>
            <th>Rain</th>
            <th>Snow</th>
            <th>Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((c) => (
            <tr key={c.mile} onClick={() => onFocus(c)}>
              <td>{c.mile}</td>
              <td>{formatTime(c.eta)}</td>
              <td>{Math.round(c.wind_mph)}</td>
              <td>{c.rain_in.toFixed(2)}</td>
              <td>{c.snow_in.toFixed(2)}</td>
              <td>
                <span className="dot" style={{ background: COLORS[c.level] }} />
                {LEVELS[c.level]}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <small className="hint">Wind mph · rain and snow in/hr at the truck's ETA. Click a row to zoom.</small>
    </div>
  );
}
