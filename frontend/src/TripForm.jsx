import { useState } from "react";
import PlaceInput from "./PlaceInput.jsx";

function localNow() {
  const d = new Date(Date.now() + 15 * 60 * 1000);
  d.setSeconds(0, 0);
  return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export default function TripForm({ loading, onSubmit }) {
  const [origin, setOrigin] = useState(null);
  const [destination, setDestination] = useState(null);
  const [departure, setDeparture] = useState(localNow);
  const [load, setLoad] = useState(42000);
  const [interval, setSampleMiles] = useState(25);

  const ready = origin && destination && departure && load !== "" && !loading;

  function submit(e) {
    e.preventDefault();
    if (!ready) return;
    onSubmit({
      origin_lat: origin.lat,
      origin_lon: origin.lon,
      dest_lat: destination.lat,
      dest_lon: destination.lon,
      departure: new Date(departure).toISOString(),
      load_lb: Number(load),
      interval,
    });
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="row">
        <label className="field">
          <span>Departure</span>
          <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} />
        </label>
        <label className="field">
          <span>Load (lb)</span>
          <input
            type="number"
            min="0"
            max="100000"
            step="500"
            value={load}
            onChange={(e) => setLoad(e.target.value)}
          />
        </label>
      </div>
      <div className="field">
        <span>Weather checkpoint every</span>
        <div className="segmented">
          {[10, 25, 50].map((mi) => (
            <button
              type="button"
              key={mi}
              className={interval === mi ? "active" : ""}
              onClick={() => setSampleMiles(mi)}
            >
              {mi} mi
            </button>
          ))}
        </div>
      </div>
      <button className="primary" disabled={!ready}>
        {loading ? "Checking routes and weather…" : "Find safest route"}
      </button>
    </form>
  );
}
