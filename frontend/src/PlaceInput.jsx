import { useEffect, useRef, useState } from "react";
import { geocode } from "./api.js";

/** Text box with debounced place suggestions. `value` is {label, lat, lon} or null. */
export default function PlaceInput({ label, value, onChange }) {
  const [text, setText] = useState(value?.label ?? "");
  const [options, setOptions] = useState([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const skipNext = useRef(false);

  useEffect(() => {
    if (skipNext.current || text.trim().length < 3) {
      skipNext.current = false;
      setOptions([]);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      geocode(text, controller.signal)
        .then((results) => {
          setOptions(results);
          setError(results.length ? "" : "No matching place.");
        })
        .catch((e) => e.name !== "AbortError" && setError(e.message));
    }, 300);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [text]);

  function choose(place) {
    skipNext.current = true;
    setText(place.label);
    setOptions([]);
    setOpen(false);
    setError("");
    onChange(place);
  }

  return (
    <label className="field place">
      <span>{label}</span>
      <input
        value={text}
        placeholder="City, address or place"
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          onChange(null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && options.length) {
            e.preventDefault();
            choose(options[0]);
          }
        }}
      />
      {open && options.length > 0 && (
        <ul className="suggestions">
          {options.map((o) => (
            <li key={`${o.lat},${o.lon}`} onMouseDown={() => choose(o)}>
              {o.label}
            </li>
          ))}
        </ul>
      )}
      {error && text.length >= 3 && !value && <small className="hint">{error}</small>}
    </label>
  );
}
