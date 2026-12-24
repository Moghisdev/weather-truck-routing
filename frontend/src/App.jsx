import { useCallback, useState } from "react";
import { planTrip } from "./api.js";
import CheckpointTable from "./CheckpointTable.jsx";
import HeatmapControl from "./HeatmapControl.jsx";
import RouteList from "./RouteList.jsx";
import TripForm from "./TripForm.jsx";
import TripMap from "./TripMap.jsx";

export default function App() {
  const [plan, setPlan] = useState(null);
  const [selected, setSelected] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [hour, setHour] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [heatVisible, setHeatVisible] = useState(true);
  const [focus, setFocus] = useState(null);
  const select = useCallback((i) => setSelected(i), []);

  async function submit(body) {
    setLoading(true);
    setError("");
    setPlaying(false);
    try {
      const result = await planTrip(body);
      setPlan(result);
      setSelected(result.recommended);
      setHour(0);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app">
      <aside className="panel">
        <h1>Weather-Aware Truck Routing</h1>
        <TripForm loading={loading} onSubmit={submit} />
        {error && <p className="error">{error}</p>}
        {plan && (
          <>
            {plan.heatmap && (
              <HeatmapControl
                heatmap={plan.heatmap}
                hour={hour}
                setHour={setHour}
                playing={playing}
                setPlaying={setPlaying}
                visible={heatVisible}
                setVisible={setHeatVisible}
              />
            )}
            <RouteList plan={plan} selected={selected} onSelect={select} />
            <h2>Route {plan.routes[selected].name} checkpoints</h2>
            <CheckpointTable route={plan.routes[selected]} onFocus={setFocus} />
          </>
        )}
        {!plan && !loading && (
          <p className="hint">
            Enter a trip to compare up to three truck routes. Weather is sampled at each checkpoint for the time
            the truck is expected to reach it.
          </p>
        )}
      </aside>
      <main className="map-area">
        <TripMap
          plan={plan}
          selected={selected}
          onSelect={select}
          hour={hour}
          heatVisible={heatVisible}
          focus={focus}
        />
        {loading && <div className="loading">Fetching routes and forecasts…</div>}
      </main>
    </div>
  );
}
