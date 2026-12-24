import { COLORS, LEVELS, formatDuration } from "./risk.js";

function RiskBar({ miles }) {
  const total = miles.reduce((a, b) => a + b, 0) || 1;
  return (
    <div className="risk-bar" title={miles.map((m, i) => `${LEVELS[i]}: ${m} mi`).join("\n")}>
      {miles.map((m, i) =>
        m > 0 ? <div key={i} style={{ width: `${(m / total) * 100}%`, background: COLORS[i] }} /> : null
      )}
    </div>
  );
}

export default function RouteList({ plan, selected, onSelect }) {
  return (
    <div className="routes">
      <p className="reason">
        <strong>Recommended: Route {plan.routes[plan.recommended].name}.</strong> {plan.reason}
      </p>
      {plan.warnings.map((w) => (
        <p className="warning" key={w}>
          {w}
        </p>
      ))}
      {plan.routes.map((r, i) => (
        <button
          key={r.name}
          className={`route-card ${i === selected ? "selected" : ""}`}
          onClick={() => onSelect(i)}
        >
          <div className="route-head">
            <span className="route-name">Route {r.name}</span>
            {i === plan.recommended && <span className="badge">Recommended</span>}
            <span className="level" style={{ background: COLORS[r.max_level] }}>
              worst: {LEVELS[r.max_level]}
            </span>
          </div>
          <div className="route-stats">
            <span>{r.distance_mi} mi</span>
            <span>{formatDuration(r.duration_s)}</span>
            <span>avg risk {r.average_risk.toFixed(2)}</span>
            <span>max wind {Math.round(r.max_wind_mph)} mph</span>
          </div>
          <RiskBar miles={r.miles_by_level} />
          <div className="route-miles">
            {r.miles_by_level[3] > 0 || r.miles_by_level[4] > 0 ? (
              <span>
                Severe {r.miles_by_level[3]} mi · No Travel {r.miles_by_level[4]} mi ·{" "}
              </span>
            ) : null}
            <span>High {r.miles_by_level[2]} mi · {r.checkpoints.length} checkpoints</span>
          </div>
        </button>
      ))}
    </div>
  );
}
