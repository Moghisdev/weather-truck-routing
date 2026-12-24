import { useEffect, useRef } from "react";
import L from "leaflet";
import { COLORS, LEVELS, formatTime, positionAt } from "./risk.js";

const MILE_M = 1609.34;

/** Split a route's geometry into runs that share the risk level of the checkpoint covering them. */
function coloredRuns(route) {
  const runs = [];
  let k = 0;
  let current = null;
  for (const [lat, lon, mile] of route.geometry) {
    while (k < route.checkpoints.length - 1 && mile > route.checkpoints[k].to_mile) k++;
    const level = route.checkpoints[k].level;
    if (!current || current.level !== level) {
      if (current) current.points.push([lat, lon]);
      current = { level, points: [] };
      runs.push(current);
    }
    current.points.push([lat, lon]);
  }
  return runs;
}

function popup(route, c) {
  const causes = c.causes.length ? ` (${c.causes.join(", ")})` : "";
  return `<b>Route ${route.name} · mile ${c.mile}</b><br>
    ETA ${formatTime(c.eta)}<br>
    Wind ${Math.round(c.wind_mph)} mph (gusts ${Math.round(c.gust_mph)})<br>
    Rain ${c.rain_in.toFixed(2)} in/hr · Snow ${c.snow_in.toFixed(2)} in/hr<br>
    <b style="color:${COLORS[c.level]}">${LEVELS[c.level]}${causes}</b>`;
}

export default function TripMap({ plan, selected, onSelect, hour, heatVisible, focus }) {
  const el = useRef(null);
  const map = useRef(null);
  const layers = useRef({});

  // Create the map once.
  useEffect(() => {
    const m = L.map(el.current, { preferCanvas: true, zoomControl: true }).setView([39.5, -98.35], 4);
    // Esri's keyless light-gray basemap; its labels sit in their own pane above the heatmap.
    const esri = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas";
    L.tileLayer(`${esri}/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`, {
      attribution: "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
      maxZoom: 16,
    }).addTo(m);
    m.createPane("heat").style.zIndex = 350;
    const labels = m.createPane("labels");
    labels.style.zIndex = 380;
    labels.style.pointerEvents = "none";
    L.tileLayer(`${esri}/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}`, {
      pane: "labels",
      maxZoom: 16,
    }).addTo(m);
    layers.current.renderer = L.canvas({ padding: 0.5 });
    layers.current.heatRenderer = L.canvas({ pane: "heat", padding: 0.5 });
    map.current = m;
    return () => m.remove();
  }, []);

  // Heatmap circles are built once per plan; the slider only restyles them.
  useEffect(() => {
    const m = map.current;
    layers.current.heat?.remove();
    layers.current.heatCircles = [];
    if (!plan?.heatmap) return;
    const { points, spacing_mi } = plan.heatmap;
    const group = L.layerGroup();
    layers.current.heatCircles = points.map(([lat, lon]) =>
      L.circle([lat, lon], {
        radius: spacing_mi * MILE_M * 0.62,
        renderer: layers.current.heatRenderer,
        stroke: false,
        fillOpacity: 0.32,
        interactive: false,
      }).addTo(group)
    );
    layers.current.heat = group;
  }, [plan]);

  useEffect(() => {
    const { heat, heatCircles } = layers.current;
    if (!heat || !plan?.heatmap) return;
    heatCircles.forEach((circle, i) => {
      circle.setStyle({ fillColor: COLORS[plan.heatmap.levels[i][hour]] });
    });
    if (heatVisible) heat.addTo(map.current);
    else heat.remove();
  }, [plan, hour, heatVisible]);

  // Routes and checkpoints, redrawn when the plan or selection changes.
  useEffect(() => {
    const m = map.current;
    layers.current.routes?.remove();
    if (!plan) return;
    const group = L.featureGroup();
    const order = plan.routes.map((_, i) => i).filter((i) => i !== selected).concat(selected);
    for (const i of order) {
      const route = plan.routes[i];
      const active = i === selected;
      const select = () => onSelect(i);
      // Casing line underneath makes the active route and its colours stand out.
      L.polyline(route.geometry.map((g) => [g[0], g[1]]), {
        renderer: layers.current.renderer,
        color: active ? "#1b2433" : "#7d8694",
        weight: active ? 9 : 6,
        opacity: active ? 0.9 : 0.45,
      })
        .on("click", select)
        .bindTooltip(`Route ${route.name}`, { sticky: true })
        .addTo(group);
      for (const run of coloredRuns(route)) {
        L.polyline(run.points, {
          renderer: layers.current.renderer,
          color: COLORS[run.level],
          weight: active ? 5 : 3,
          opacity: active ? 1 : 0.6,
          dashArray: active ? null : "6 6",
        })
          .on("click", select)
          .addTo(group);
      }
      if (active) {
        for (const c of route.checkpoints) {
          L.circleMarker([c.lat, c.lon], {
            renderer: layers.current.renderer,
            radius: 5,
            color: "#1b2433",
            weight: 1.5,
            fillColor: COLORS[c.level],
            fillOpacity: 1,
          })
            .bindPopup(popup(route, c))
            .addTo(group);
        }
      }
    }
    const first = plan.routes[0].checkpoints[0];
    const last = plan.routes[0].checkpoints.at(-1);
    for (const [c, label, fill] of [[first, "Origin", "#ffffff"], [last, "Destination", "#1b2433"]]) {
      L.circleMarker([c.lat, c.lon], { renderer: layers.current.renderer, radius: 9, color: "#1b2433", weight: 3, fillColor: fill, fillOpacity: 1 })
        .bindTooltip(label, { permanent: true, direction: "top", offset: [0, -8] })
        .addTo(group);
    }
    group.addTo(m);
    layers.current.routes = group;
  }, [plan, selected, onSelect]);

  // Fit to the trip when a new plan arrives.
  useEffect(() => {
    if (plan && layers.current.routes) map.current.fitBounds(layers.current.routes.getBounds(), { padding: [30, 30] });
  }, [plan]);

  // Truck position for the slider hour.
  useEffect(() => {
    layers.current.truck?.remove();
    if (!plan?.heatmap) return;
    const route = plan.routes[selected];
    const pos = positionAt(route.geometry, plan.heatmap.hours[hour] - route.checkpoints[0].eta);
    if (!pos) return;
    layers.current.truck = L.marker(pos, {
      icon: L.divIcon({ className: "truck-icon", html: "▲", iconSize: [20, 20] }),
      interactive: false,
      zIndexOffset: 1000,
    }).addTo(map.current);
  }, [plan, selected, hour]);

  useEffect(() => {
    if (focus) map.current.setView([focus.lat, focus.lon], 10);
  }, [focus]);

  return <div ref={el} className="map" />;
}
