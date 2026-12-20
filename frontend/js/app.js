/* =====================================================================
   Islamabad Mobility Atlas - front-end logic
   Parts: 1 config, 2 helpers, 3 landing page, 4 view transition,
          5 map setup, 6 data layers, 7 search, 8 routes, 9 nearby tool,
          10 insights, 11 UI wiring
   ===================================================================== */
(function () {
  "use strict";

  /* ---------------------------------------------------------------
     1. Configuration
     --------------------------------------------------------------- */
  const CAT = {
    metro_station:   { label: "Metrobus station", color: "#ff5a6e", radius: 7.5 },
    bus_stop:        { label: "Bus stop",         color: "#3ddc97", radius: 4.8 },
    bus_terminal:    { label: "Bus terminal",     color: "#fbbf24", radius: 7.5 },
    railway_station: { label: "Railway station",  color: "#a78bfa", radius: 7 },
  };
  const CAT_ORDER = ["bus_stop", "railway_station", "bus_terminal", "metro_station"]; // draw order, last on top

  const ROUTE_COLORS = { RED: "#ef4444", ORANGE: "#fb923c", GREEN: "#22c55e", BLUE: "#3b82f6" };
  const FEEDER_PALETTE = ["#38bdf8", "#c084fc", "#f472b6", "#facc15", "#2dd4bf", "#a3e635", "#fb7185", "#60a5fa"];

  const ACCESS = {
    excellent: { color: "#22c55e", label: "Up to 300 m" },
    good:      { color: "#a3e635", label: "300 to 500 m" },
    moderate:  { color: "#fbbf24", label: "500 m to 1 km" },
    poor:      { color: "#f43f5e", label: "More than 1 km" },
    none:      { color: "#64748b", label: "No data" },
  };

  const BASEMAPS = {
    dark:      { url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
                 subdomains: "abc", attr: "Tiles &copy; Esri" },
    light:     { url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
                 subdomains: "abc", attr: "Tiles &copy; Esri" },
    satellite: { url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                 subdomains: "abc", attr: "Tiles &copy; Esri" },
  };
  // Used automatically when the chosen basemap provider cannot be reached
  const FALLBACK_TILES = [
    { name: "OpenStreetMap", url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", subdomains: "abc",
      attr: "&copy; OpenStreetMap contributors" },
    { name: "Esri Dark Gray", url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      subdomains: "abc", attr: "Tiles &copy; Esri" },
  ];

  const DEFAULT_VIEW = { center: [33.68, 73.05], zoom: 10.5 };
  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------------------------------------------------------------
     2. Helpers and shared state
     --------------------------------------------------------------- */
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const isMobile = () => window.matchMedia("(max-width: 720px)").matches;

  const state = {
    view: "landing",
    map: null,
    ready: null,            // promise that resolves when the main data is loaded
    tiles: null, tileOk: 0, tileFails: 0, fallbackIdx: -1,
    groups: {},             // category -> L.layerGroup of stop markers
    markers: {},            // stop id -> marker
    boundaryLayer: null, mask: null, bounds: null,
    routeLayer: null, routeGroups: {}, routeColors: {}, selectedRoute: null, focusLayer: null,
    clip: false,
    clipStops: false,
    gridLayer: null, sectorLayer: null,
    nearby: { active: false, layer: null, hasResult: false },
    stats: null,
  };
  const cache = new Map();

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  async function api(path, useCache) {
    if (useCache && cache.has(path)) return cache.get(path);
    const res = await fetch(path, { headers: { Accept: "application/json" } });
    if (!res.ok) throw new Error(`Request failed (${res.status}) for ${path}`);
    const data = await res.json();
    if (useCache) cache.set(path, data);
    return data;
  }

  let toastTimer;
  function toast(message, isError) {
    const el = $("#toast");
    el.textContent = message;
    el.classList.toggle("is-error", !!isError);
    el.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("is-on"), isError ? 6000 : 3500);
  }

  function routeLabel(r) { return r.type === "Metrobus" ? r.name : r.code; }
  function routeColor(code) { return state.routeColors[code] || ROUTE_COLORS[code] || "#94a3b8"; }
  function walkMinutes(m) { return Math.max(1, Math.round(m / 80)); }   // about 5 km/h
  function layerOn(name) { const el = $(`[data-layer="${name}"]`); return !el || el.checked; }

  function countUp(el, target, decimals) {
    const value = Number(target) || 0;
    if (prefersReduced) { el.textContent = value.toLocaleString(undefined, { maximumFractionDigits: decimals || 0 }); return; }
    const duration = 1800, start = performance.now();
    const ease = (t) => 1 - Math.pow(1 - t, 4);
    function frame(now) {
      const t = Math.min(1, (now - start) / duration);
      el.textContent = (value * ease(t)).toLocaleString(undefined,
        { minimumFractionDigits: 0, maximumFractionDigits: decimals || 0 });
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  /* ---------------------------------------------------------------
     3. Landing page
     --------------------------------------------------------------- */
  function initLanding() {
    const landing = $("#landing");
    const nav = $("#nav");
    const heroBg = $("#hero-bg");

    // Smooth in-page anchors (the landing page scrolls inside its own container)
    $$("[data-scroll]").forEach((a) =>
      a.addEventListener("click", (ev) => {
        ev.preventDefault();
        const target = $(a.getAttribute("href"));
        if (target) target.scrollIntoView({ behavior: prefersReduced ? "auto" : "smooth", block: "start" });
      }));

    // Gentle parallax on the hero image and a solid nav after scrolling
    let ticking = false;
    landing.addEventListener("scroll", () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(() => {
        const y = landing.scrollTop;
        if (!prefersReduced && y < window.innerHeight * 1.2) heroBg.style.transform = `translate3d(0, ${y * 0.28}px, 0)`;
        nav.classList.toggle("is-solid", y > 40);
        ticking = false;
      });
    }, { passive: true });

    // Reveal sections as they scroll into view
    const targets = $$(".section-head, .feature, .data-grid, .cta-center");
    targets.forEach((el, i) => { el.classList.add("reveal"); el.style.setProperty("--rd", `${(i % 3) * 0.1}s`); });
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); } });
      }, { root: landing, threshold: 0.12 });
      targets.forEach((el) => io.observe(el));
    } else {
      targets.forEach((el) => el.classList.add("is-in"));
    }

    $$(".js-enter").forEach((b) => b.addEventListener("click", goToApp));
    loadLandingStats();
  }

  // The hero numbers come straight from the database through /api/stats
  async function loadLandingStats() {
    try {
      const s = await api("/api/stats", true);
      state.stats = s;
      const values = { stops: s.stops_total, metro: s.stops_by_category.metro_station, routes: s.routes, area: s.area_km2 };
      // Start the count-up once the hero text has appeared
      setTimeout(() => $$("[data-count]").forEach((el) => countUp(el, values[el.dataset.count], 0)), 700);
    } catch (err) {
      $$("[data-count]").forEach((el) => (el.textContent = "-"));
    }
  }

  /* ---------------------------------------------------------------
     4. Landing <-> map transition
     --------------------------------------------------------------- */
  function goToApp() {
    if (location.hash !== "#map") location.hash = "map"; else enterApp();
  }

  function route() {
    if (location.hash === "#map") enterApp(); else leaveApp();
  }

  function enterApp(instant) {
    if (state.view === "app") return;
    if (typeof L === "undefined") { toast("The map library could not be loaded. Check your internet connection.", true); return; }
    state.view = "app";
    document.body.classList.remove("is-landing");
    document.body.classList.add("is-app");

    const landing = $("#landing");
    initMap();
    state.map.invalidateSize(false);
    const started = performance.now();
    state.ready = state.ready || loadAll();

    if (instant || prefersReduced) {
      landing.classList.add("is-gone");
      document.body.classList.add("panel-in");
      state.ready.then(() => fitToBoundary(false));
      return;
    }

    // Cinematic entrance: the landing page lifts like a curtain while the camera flies in
    landing.classList.remove("is-gone");
    state.map.setView(DEFAULT_VIEW.center, 9.25, { animate: false });
    requestAnimationFrame(() => landing.classList.add("is-leaving"));
    state.ready.then(() => {
      const wait = Math.max(0, 500 - (performance.now() - started));
      setTimeout(() => fitToBoundary(true), wait);
    });
    setTimeout(() => document.body.classList.add("panel-in"), 950);

    landing.addEventListener("transitionend", function done(e) {
      if (e.target !== landing || e.propertyName !== "transform") return;
      landing.removeEventListener("transitionend", done);
      if (state.view === "app") { landing.classList.add("is-gone"); landing.classList.remove("is-leaving"); }
    });
  }

  function leaveApp() {
    if (state.view === "landing") return;
    state.view = "landing";
    document.body.classList.remove("is-app", "panel-in");
    document.body.classList.add("is-landing");
    setPick(false);

    const landing = $("#landing");
    landing.classList.remove("is-gone");
    landing.classList.add("is-leaving");     // start from the lifted position
    void landing.offsetHeight;               // force a reflow so the transition runs
    landing.classList.remove("is-leaving");  // slide back down
  }

  /* ---------------------------------------------------------------
     5. Map setup
     --------------------------------------------------------------- */
  function mapPadding() {
    if (isMobile()) return { paddingTopLeft: [20, 20], paddingBottomRight: [20, Math.round(window.innerHeight * 0.55)] };
    const panelWidth = ($("#panel") || {}).offsetWidth || 392;
    return { paddingTopLeft: [panelWidth + 50, 40], paddingBottomRight: [40, 40] };
  }

  function initMap() {
    if (state.map) return;
    const map = L.map("map", {
      zoomControl: false, zoomSnap: 0.25, zoomDelta: 0.5, wheelPxPerZoomLevel: 110,
      minZoom: 8, maxZoom: 19,
    }).setView(DEFAULT_VIEW.center, DEFAULT_VIEW.zoom);
    state.map = map;

    L.control.zoom({ position: "bottomright" }).addTo(map);
    L.control.scale({ position: "bottomleft", imperial: false }).addTo(map);

    // Separate panes keep a fixed stacking order: mask < grid < sectors < routes < stops < focus
    [["maskPane", 250], ["gridPane", 300], ["sectorPane", 320], ["routesPane", 420], ["stopsPane", 450], ["focusPane", 470]]
      .forEach(([name, z]) => { map.createPane(name).style.zIndex = z; });

    state.nearby.layer = L.layerGroup().addTo(map);
    state.focusLayer = L.layerGroup().addTo(map);

    setBasemap("dark");
    map.on("click", (e) => { if (state.nearby.active) runNearby(e.latlng); });
  }

  function makeTiles(def) {
    const layer = L.tileLayer(def.url, { attribution: def.attr, subdomains: def.subdomains || "abc", maxZoom: 19 });
    layer.on("tileload", () => { state.tileOk++; });
    layer.on("tileerror", () => {
      state.tileFails++;
      if (state.tileOk === 0 && state.tileFails === 6) switchToFallback();
    });
    return layer;
  }

  function setBasemap(key) {
    const def = BASEMAPS[key];
    if (!def || !state.map) return;
    if (state.tiles) state.map.removeLayer(state.tiles);
    state.tileOk = 0; state.tileFails = 0; state.fallbackIdx = -1;
    state.tiles = makeTiles(def).addTo(state.map);
    state.tiles.bringToBack();
  }

  // If the basemap server is blocked on this network, try another provider
  function switchToFallback() {
    state.fallbackIdx++;
    const def = FALLBACK_TILES[state.fallbackIdx];
    if (!def) { toast("Map tiles could not be loaded. Check your internet connection.", true); return; }
    toast(`Basemap provider unreachable. Switching to ${def.name}.`);
    state.map.removeLayer(state.tiles);
    state.tileOk = 0; state.tileFails = 0;
    state.tiles = makeTiles(def).addTo(state.map);
    state.tiles.bringToBack();
  }

  function fitToBoundary(animate) {
    if (!state.bounds || !state.map) return;
    const pad = mapPadding();
    if (animate && !prefersReduced) {
      state.map.flyToBounds(state.bounds, Object.assign({ duration: 2.6, easeLinearity: 0.22, maxZoom: 12.5 }, pad));
    } else {
      state.map.fitBounds(state.bounds, Object.assign({ animate: false, maxZoom: 12.5 }, pad));
    }
  }

  /* ---------------------------------------------------------------
     6. Data layers
     --------------------------------------------------------------- */
  async function loadAll() {
    try {
      await Promise.all([loadBoundary(), loadStops(), loadRoutes()]);
      loadInsights();
    } catch (err) {
      console.error(err);
      toast("Could not load map data. Make sure the Flask server is running.", true);
      state.ready = null;
    }
  }

  // Dark mask outside the boundary: a world-sized polygon with the boundary rings cut out as holes
  function buildMask(fc) {
    const world = [[-85, -180], [-85, 180], [85, 180], [85, -180]];
    const holes = [];
    fc.features.forEach((f) => {
      const polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
      polys.forEach((poly) => holes.push(poly[0].map(([lon, lat]) => [lat, lon])));
    });
    return L.polygon([world].concat(holes), {
      pane: "maskPane", stroke: false, fillColor: "#02060a", fillOpacity: 0.55, interactive: false,
    });
  }

  async function loadBoundary() {
    const fc = await api("/api/boundary", true);
    state.boundaryLayer = L.geoJSON(fc, {
      pane: "maskPane", interactive: false,
      style: { color: "#3ddc97", weight: 1.6, fill: false, dashArray: "7 7", opacity: 0.9 },
    });
    state.mask = buildMask(fc);
    state.bounds = state.boundaryLayer.getBounds();
    if (layerOn("boundary")) { state.mask.addTo(state.map); state.boundaryLayer.addTo(state.map); }
  }

  async function loadStops() {
    const fc = await api("/api/stops" + (state.clipStops ? "?clip=1" : ""), true);
    const counts = {};
    CAT_ORDER.forEach((c) => (state.groups[c] = L.layerGroup()));
    const ordered = fc.features.slice().sort((a, b) =>
      CAT_ORDER.indexOf(a.properties.category) - CAT_ORDER.indexOf(b.properties.category));

    ordered.forEach((f) => {
      const p = f.properties;
      const def = CAT[p.category];
      if (!def) return;
      const [lon, lat] = f.geometry.coordinates;
      const marker = L.circleMarker([lat, lon], {
        pane: "stopsPane", radius: def.radius, fillColor: def.color, fillOpacity: 0.95, color: "#06100c", weight: 1.6,
      });
      marker.stopId = p.id;
      marker.bindTooltip(esc(p.name), { direction: "top", offset: [0, -6], className: "dark-tip" });
      marker.bindPopup('<div class="pop-loading">Loading stop details...</div>', {
        maxWidth: 300, autoPanPaddingTopLeft: [isMobile() ? 20 : 440, 30], autoPanPaddingBottomRight: [30, 30],
      });
      marker.on("popupopen", onStopPopup);
      marker.on("mouseover", () => marker.setRadius(def.radius + 2.5));
      marker.on("mouseout", () => marker.setRadius(def.radius));
      state.groups[p.category].addLayer(marker);
      state.markers[p.id] = marker;
      counts[p.category] = (counts[p.category] || 0) + 1;
    });

    CAT_ORDER.forEach((c) => { if (layerOn(c)) state.groups[c].addTo(state.map); });
    $$("[data-count-cat]").forEach((el) => (el.textContent = counts[el.dataset.countCat] || 0));
  }

  async function onStopPopup(e) {
    const marker = e.target, popup = e.popup;
    try {
      const f = await api(`/api/stops/${marker.stopId}`, true);
      popup.setContent(stopPopupHtml(f.properties, f.geometry.coordinates));
      const btn = popup.getElement() && popup.getElement().querySelector('[data-act="nearby"]');
      if (btn) btn.addEventListener("click", () => {
        marker.closePopup();
        switchTab("nearby");
        runNearby(marker.getLatLng());
      });
    } catch (err) {
      popup.setContent('<div class="pop-loading">Could not load details for this stop.</div>');
    }
  }

  function stopPopupHtml(p, coords) {
    const [lon, lat] = coords || [];
    const def = CAT[p.category] || { label: p.category, color: "#94a3b8" };
    const chips = (p.routes || []).map((r) =>
      `<span class="rchip" style="--c:${routeColor(r.code)}">${esc(routeLabel(r))}</span>`).join("");
    return `
      <h3 class="pop-title">${esc(p.name)}</h3>
      <span class="chip" style="--c:${def.color}"><i></i>${esc(def.label)}</span>
      <div class="pop-rows">
        <div><span>Latitude</span><b>${lat != null ? Number(lat).toFixed(6) : "-"}</b></div>
        <div><span>Longitude</span><b>${lon != null ? Number(lon).toFixed(6) : "-"}</b></div>
        <div><span>Platforms mapped</span><b>${esc(p.platform_count)}</b></div>
        <div><span>Sector</span><b>${p.sector ? esc(p.sector) : "Not in mapped sectors"}</b></div>
        <div><span>Source</span><b>${esc(p.source || "Manual collection")}</b></div>
      </div>
      ${chips ? `<div class="pop-routes">${chips}</div>` : '<div class="pop-rows"><div><span>Routes within 50 m</span><b>None linked</b></div></div>'}
      <button class="pop-btn" type="button" data-act="nearby">Find stops near here</button>`;
  }

  function focusStop(id) {
    const marker = state.markers[id];
    if (!marker) return;
    const cat = Object.keys(state.groups).find((c) => state.groups[c].hasLayer(marker));
    if (!cat) {   // its layer is switched off: turn it back on
      const input = $(`[data-layer="${Object.keys(state.groups).find((c) => state.groups[c].getLayers().includes(marker))}"]`);
      if (input) { input.checked = true; input.dispatchEvent(new Event("change")); }
    }
    const target = marker.getLatLng();
    state.map.flyTo(target, Math.max(state.map.getZoom(), 16), { duration: prefersReduced ? 0 : 1.2 });
    setTimeout(() => marker.openPopup(), prefersReduced ? 50 : 1300);
  }

  async function ensureGrid() {
    if (state.gridLayer) return;
    const fc = await api("/api/accessibility", true);
    state.gridLayer = L.geoJSON(fc, {
      pane: "gridPane",
      style: (f) => ({
        fillColor: (ACCESS[f.properties.class] || ACCESS.none).color, fillOpacity: 0.34,
        color: "#ffffff", weight: 0.4, opacity: 0.12,
      }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        const near = p.nearest_stop_m == null ? "n/a" : `${p.nearest_stop_m} m`;
        const metro = p.nearest_metro_m == null ? "n/a" : `${p.nearest_metro_m} m`;
        layer.bindTooltip(`Nearest stop: ${near}<br>Nearest Metrobus station: ${metro}<br>Stops within 500 m: ${p.stops_500m}`,
          { sticky: true, className: "dark-tip" });
        layer.on("mouseover", () => layer.setStyle({ fillOpacity: 0.6, opacity: 0.5 }));
        layer.on("mouseout", () => state.gridLayer.resetStyle(layer));
      },
    });
  }

  async function ensureSectors() {
    if (state.sectorLayer) return;
    const fc = await api("/api/sectors", true);
    state.sectorLayer = L.geoJSON(fc, {
      pane: "sectorPane",
      style: { color: "#7dd3fc", weight: 1.3, dashArray: "5 4", fillColor: "#7dd3fc", fillOpacity: 0.07 },
      onEachFeature: (f, layer) => {
        const p = f.properties;
        layer.bindTooltip(`<b>Sector ${esc(p.name)}</b><br>${p.stops_count} stops mapped<br>${p.area_km2} km²`,
          { sticky: true, className: "dark-tip" });
        layer.on("mouseover", () => layer.setStyle({ fillOpacity: 0.22 }));
        layer.on("mouseout", () => state.sectorLayer.resetStyle(layer));
      },
    });
  }

  async function toggleLayer(name, on) {
    const map = state.map;
    if (!map) return;
    try {
      if (CAT[name]) {
        const group = state.groups[name];
        if (!group) return;
        if (on) { group.addTo(map); CAT_ORDER.forEach((c) => map.hasLayer(state.groups[c]) && state.groups[c].eachLayer((l) => l.bringToFront())); }
        else map.removeLayer(group);
      } else if (name === "routes") {
        if (state.routeLayer) { on ? state.routeLayer.addTo(map) : map.removeLayer(state.routeLayer); }
      } else if (name === "grid") {
        if (on) await ensureGrid();
        if (state.gridLayer) { on ? state.gridLayer.addTo(map) : map.removeLayer(state.gridLayer); }
        $("#legend").hidden = !on;
      } else if (name === "sectors") {
        if (on) await ensureSectors();
        if (state.sectorLayer) { on ? state.sectorLayer.addTo(map) : map.removeLayer(state.sectorLayer); }
      } else if (name === "boundary") {
        if (state.boundaryLayer) {
          if (on) { state.mask.addTo(map); state.boundaryLayer.addTo(map); }
          else { map.removeLayer(state.mask); map.removeLayer(state.boundaryLayer); }
        }
      }
    } catch (err) {
      console.error(err);
      toast("Could not load that layer from the server.", true);
    }
  }

  /* ---------------------------------------------------------------
     7. Search
     --------------------------------------------------------------- */
  function initSearch() {
    const input = $("#search-input"), list = $("#search-results");
    let timer, items = [], active = -1;

    function close() { list.hidden = true; active = -1; }
    function render() {
      list.innerHTML = items.length
        ? items.map((s, i) => `<li role="option" data-i="${i}"><span class="dot" style="--c:${(CAT[s.category] || {}).color}"></span>${esc(s.name)}<small>${esc((CAT[s.category] || {}).label || "")}</small></li>`).join("")
        : '<li class="empty">No stop found</li>';
      list.hidden = false;
    }
    function choose(i) {
      const s = items[i];
      if (!s) return;
      input.value = s.name;
      close();
      focusStop(s.id);
    }

    input.addEventListener("input", () => {
      clearTimeout(timer);
      const q = input.value.trim();
      if (q.length < 2) { close(); return; }
      timer = setTimeout(async () => {
        try { items = await api(`/api/search?q=${encodeURIComponent(q)}${state.clipStops ? "&clip=1" : ""}`); render(); }
        catch (err) { toast("Search is unavailable right now.", true); }
      }, 200);
    });
    input.addEventListener("keydown", (e) => {
      const rows = $$("li[data-i]", list);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (!rows.length) return;
        active = (active + (e.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length;
        rows.forEach((r, i) => r.classList.toggle("is-active", i === active));
      } else if (e.key === "Enter") { choose(active >= 0 ? active : 0); }
      else if (e.key === "Escape") { close(); }
    });
    list.addEventListener("click", (e) => { const li = e.target.closest("li[data-i]"); if (li) choose(Number(li.dataset.i)); });
    document.addEventListener("click", (e) => { if (!e.target.closest(".search")) close(); });
  }

  /* ---------------------------------------------------------------
     8. Routes
     --------------------------------------------------------------- */
  async function loadRoutes() {
    const fc = await api("/api/routes" + (state.clip ? "?clip=1" : ""), true);

    // Group the two directions of a route under one code
    state.routeGroups = {};
    let feederIndex = 0;
    fc.features.forEach((f) => {
      const p = f.properties;
      if (!state.routeGroups[p.code]) {
        state.routeGroups[p.code] = { code: p.code, name: p.name, type: p.type, from: p.from, to: p.to, ids: [], features: 0 };
        if (!ROUTE_COLORS[p.code]) state.routeColors[p.code] = state.routeColors[p.code] || FEEDER_PALETTE[feederIndex++ % FEEDER_PALETTE.length];
      }
      state.routeGroups[p.code].ids.push(p.id);
      state.routeGroups[p.code].features++;
    });

    if (state.routeLayer) state.map.removeLayer(state.routeLayer);
    state.routeLayer = L.geoJSON(fc, {
      pane: "routesPane",
      style: (f) => ({ color: routeColor(f.properties.code), weight: 4, opacity: 0.92, lineCap: "round", lineJoin: "round" }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        layer.bindTooltip(`${esc(routeLabel(p))}<br><small>${esc(p.from || "")} to ${esc(p.to || "")}</small>`, { sticky: true, className: "dark-tip" });
        layer.on("click", (e) => { L.DomEvent.stopPropagation(e); if (!state.nearby.active) selectRoute(p.code); });
        layer.on("mouseover", () => { if (!state.selectedRoute) layer.setStyle({ weight: 6 }); });
        layer.on("mouseout", () => { if (!state.selectedRoute) layer.setStyle({ weight: 4 }); });
      },
    });
    if (layerOn("routes")) state.routeLayer.addTo(state.map);
    renderRouteList();
    if (state.selectedRoute && state.routeGroups[state.selectedRoute]) selectRoute(state.selectedRoute, true);
    else state.selectedRoute = null;
  }

  function renderRouteList() {
    const groups = Object.values(state.routeGroups).sort((a, b) =>
      (a.type === b.type ? a.code.localeCompare(b.code) : a.type === "Metrobus" ? -1 : 1));
    $("#route-list").innerHTML = groups.map((g, i) => `
      <li data-code="${esc(g.code)}" style="--rc:${routeColor(g.code)};--i:${i}" tabindex="0">
        <span class="rbar"></span>
        <div class="rinfo"><strong>${esc(routeLabel(g))}</strong>
          <span>${esc(g.from || "?")} to ${esc(g.to || "?")}${g.features > 1 ? " · both directions" : ""}</span></div>
        <span class="tag">${esc(g.type)}</span>
      </li>`).join("");
  }

  function routeBounds(code) {
    let bounds = null;
    state.routeLayer.eachLayer((l) => {
      if (l.feature.properties.code !== code) return;
      bounds = bounds ? bounds.extend(l.getBounds()) : L.latLngBounds(l.getBounds().getSouthWest(), l.getBounds().getNorthEast());
    });
    return bounds;
  }

  // Draw the line from start to end using an SVG stroke animation
  function animateDraw(layer) {
    const el = layer.getElement && layer.getElement();
    if (!el || prefersReduced || !el.getTotalLength) return;
    const length = el.getTotalLength();
    if (!length) return;
    el.style.transition = "none";
    el.style.strokeDasharray = `${length}`;
    el.style.strokeDashoffset = `${length}`;
    void el.getBoundingClientRect();
    el.style.transition = "stroke-dashoffset 1.5s cubic-bezier(0.45, 0.05, 0.2, 1)";
    el.style.strokeDashoffset = "0";
    setTimeout(() => { el.style.transition = ""; el.style.strokeDasharray = ""; el.style.strokeDashoffset = ""; }, 1650);
  }

  async function selectRoute(code, keepView) {
    const group = state.routeGroups[code];
    if (!group || !state.routeLayer) return;
    state.selectedRoute = code;
    $$("#route-list li").forEach((li) => li.classList.toggle("is-selected", li.dataset.code === code));
    switchTab("routes");

    const selected = [];
    state.routeLayer.eachLayer((l) => {
      const isSel = l.feature.properties.code === code;
      l.setStyle({ opacity: isSel ? 1 : 0.16, weight: isSel ? 6 : 3 });
      if (isSel) { l.bringToFront(); selected.push(l); }
    });

    const bounds = routeBounds(code);
    if (bounds && !keepView) {
      state.map.flyToBounds(bounds, Object.assign({ duration: prefersReduced ? 0 : 1.3, maxZoom: 14 }, mapPadding()));
      state.map.once("moveend", () => selected.forEach(animateDraw));
    }

    // Stops served by this route (a PostGIS 50 m spatial join)
    const detail = $("#route-detail");
    detail.hidden = false;
    detail.innerHTML = '<p class="hint">Loading stops...</p>';
    try {
      const lists = await Promise.all(group.ids.map((id) => api(`/api/routes/${id}/stops`, true)));
      const seen = new Map();
      lists.forEach((fc) => fc.features.forEach((f) => seen.set(f.properties.id, f)));
      const stops = Array.from(seen.values()).sort((a, b) => a.properties.name.localeCompare(b.properties.name));
      if (state.selectedRoute !== code) return;

      state.focusLayer.clearLayers();
      stops.forEach((f) => {
        const [lon, lat] = f.geometry.coordinates;
        L.circleMarker([lat, lon], { pane: "focusPane", radius: 8, fillColor: routeColor(code), fillOpacity: 1, color: "#fff", weight: 2.5, interactive: false })
          .addTo(state.focusLayer);
      });

      detail.innerHTML = `
        <div class="row-end"><h4>${esc(routeLabel(group))}</h4><button class="btn btn-ghost btn-small" id="btn-clear-route" type="button">Clear</button></div>
        <p class="sub">${esc(group.type)} · ${esc(group.from || "?")} to ${esc(group.to || "?")}<br>${stops.length} mapped stops lie within 50 m of the line</p>
        <ul class="stop-list scroll">${stops.map((f, i) => `
          <li data-stop="${f.properties.id}" style="--i:${Math.min(i, 12)}">
            <span class="dot" style="--c:${(CAT[f.properties.category] || {}).color}"></span>
            <span class="nm"><b>${esc(f.properties.name)}</b><small>${esc((CAT[f.properties.category] || {}).label || "")}</small></span>
          </li>`).join("")}</ul>`;
    } catch (err) {
      detail.innerHTML = '<p class="hint">Could not load the stops for this route.</p>';
    }
  }

  function clearRoute() {
    state.selectedRoute = null;
    $$("#route-list li").forEach((li) => li.classList.remove("is-selected"));
    if (state.routeLayer) state.routeLayer.eachLayer((l) => l.setStyle({ opacity: 0.92, weight: 4 }));
    state.focusLayer.clearLayers();
    $("#route-detail").hidden = true;
  }

  /* ---------------------------------------------------------------
     9. Nearby tool (PostGIS: nearest stops, or stops within a radius)
     --------------------------------------------------------------- */
  function setPick(on) {
    state.nearby.active = on;
    const btn = $("#btn-pick");
    btn.classList.toggle("is-on", on);
    btn.textContent = on ? "Now click a point on the map" : (state.nearby.hasResult ? "Pick another point" : "Click a point on the map");
    const mapEl = $("#map");
    if (mapEl) mapEl.classList.toggle("crosshair", on);
  }

  function clearNearby() {
    if (state.nearby.layer) state.nearby.layer.clearLayers();
    state.nearby.hasResult = false;
    $("#nearby-results").innerHTML = "";
    const s = $("#nearby-summary"); s.hidden = true; s.innerHTML = "";
  }

  async function runNearby(latlng) {
    const mode = $('input[name="nearby-mode"]:checked').value;
    const radius = Number($("#radius").value);
    const layer = state.nearby.layer;
    clearNearby();
    switchTab("nearby");

    L.marker(latlng, { interactive: false, icon: L.divIcon({ className: "pulse-wrap", html: '<span class="pulse"></span>', iconSize: [18, 18], iconAnchor: [9, 9] }) })
      .addTo(layer);

    const query = `lat=${latlng.lat.toFixed(6)}&lon=${latlng.lng.toFixed(6)}${state.clipStops ? "&clip=1" : ""}`;
    try {
      const fc = mode === "nearest"
        ? await api(`/api/nearest?${query}&limit=5`)
        : await api(`/api/within?${query}&radius=${radius}`);
      const stops = fc.features;

      if (mode === "within") {
        const circle = L.circle(latlng, { radius, color: "#3ddc97", weight: 1.5, dashArray: "6 6", fillColor: "#3ddc97", fillOpacity: 0.08, interactive: false }).addTo(layer);
        state.map.flyToBounds(circle.getBounds(), Object.assign({ duration: prefersReduced ? 0 : 1, maxZoom: 17 }, mapPadding()));
      } else if (stops.length) {
        const pts = [latlng].concat(stops.map((f) => L.latLng(f.geometry.coordinates[1], f.geometry.coordinates[0])));
        pts.slice(1).forEach((p) => L.polyline([latlng, p], { color: "#ffffff", weight: 1.4, opacity: 0.6, dashArray: "4 6", interactive: false }).addTo(layer));
        state.map.flyToBounds(L.latLngBounds(pts), Object.assign({ duration: prefersReduced ? 0 : 1, maxZoom: 16 }, mapPadding()));
      }

      const summary = $("#nearby-summary");
      if (!stops.length) {
        summary.innerHTML = `No mapped stop lies within ${radius} m of this point. Try a larger radius or the "Nearest 5" option.`;
      } else if (mode === "nearest") {
        const first = stops[0].properties;
        summary.innerHTML = `Nearest stop: <b>${esc(first.name)}</b>, ${first.distance_m} m away (about ${walkMinutes(first.distance_m)} min on foot).`;
      } else {
        summary.innerHTML = `<b>${stops.length}</b> stop${stops.length === 1 ? "" : "s"} within <b>${radius} m</b> of this point.`;
      }
      summary.hidden = false;
      state.nearby.hasResult = true;
      setPick(false);   // one click per query; press the button again to pick another point

      $("#nearby-results").innerHTML = stops.map((f, i) => {
        const p = f.properties, def = CAT[p.category] || {};
        return `<li data-stop="${p.id}" style="--i:${i}">
          <span class="dot" style="--c:${def.color}"></span>
          <span class="nm"><b>${esc(p.name)}</b><small>${esc(def.label || "")}</small></span>
          <span class="dist">${p.distance_m} m<small>${walkMinutes(p.distance_m)} min walk</small></span></li>`;
      }).join("");
    } catch (err) {
      console.error(err);
      toast("The spatial query failed. Is the server running?", true);
    }
  }

  /* ---------------------------------------------------------------
     10. Insights
     --------------------------------------------------------------- */
  async function loadInsights() {
    try {
      const s = state.stats || (await api("/api/stats", true));
      state.stats = s;
      const cards = [
        { v: s.stops_total, k: "Stops and stations" },
        { v: s.stops_by_category.metro_station, k: "Metrobus stations" },
        { v: s.routes, k: "Routes traced" },
        { v: Math.round(s.area_km2).toLocaleString(), u: "km²", k: "Study area" },
      ];
      $("#insight-cards").innerHTML = cards.map((c, i) =>
        `<div class="card" style="--i:${i}"><div class="v">${c.v}${c.u ? `<small>${c.u}</small>` : ""}</div><div class="k">${c.k}</div></div>`).join("");

      const total = s.stops_total || 1;
      $("#category-bars").innerHTML = Object.keys(CAT).map((c) => barRow(CAT[c].label, s.stops_by_category[c] || 0, `${s.stops_by_category[c] || 0}`,
        ((s.stops_by_category[c] || 0) / total) * 100, CAT[c].color)).join("");

      const farPct = s.grid_cells ? (s.underserved_cells / s.grid_cells) * 100 : 0;
      $("#access-bars").innerHTML =
        barRow("Area within 500 m of a stop", 0, `${s.coverage_500m_pct}%`, s.coverage_500m_pct, "#3ddc97") +
        barRow("Area farther than 1 km from any stop", 0, `${farPct.toFixed(1)}%`, farPct, "#f43f5e");
    } catch (err) {
      $("#insight-cards").innerHTML = '<p class="hint">Statistics are unavailable right now.</p>';
    }
  }

  function barRow(label, _value, text, pct, color) {
    return `<div class="bar-row"><div class="bar-top"><span>${esc(label)}</span><b>${esc(text)}</b></div>
      <div class="track"><div class="fill" data-w="${Math.max(2, Math.min(100, pct)).toFixed(1)}" style="--bc:${color}"></div></div></div>`;
  }

  function animateBars() {
    requestAnimationFrame(() => requestAnimationFrame(() => {
      $$("#tab-insights .fill").forEach((el) => { el.style.width = el.dataset.w + "%"; });
    }));
  }

  /* ---------------------------------------------------------------
     11. UI wiring
     --------------------------------------------------------------- */
  function switchTab(name) {
    $$(".tab").forEach((t) => t.classList.toggle("is-active", t.dataset.tab === name));
    $$(".tab-pane").forEach((p) => p.classList.toggle("is-active", p.id === "tab-" + name));
    if (name === "insights") animateBars();
    if (name !== "nearby") setPick(false);
    const panel = $("#panel");
    if (panel.classList.contains("is-collapsed")) panel.classList.remove("is-collapsed");
  }

  function initUi() {
    $$(".tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));
    $$("[data-layer]").forEach((input) => input.addEventListener("change", () => toggleLayer(input.dataset.layer, input.checked)));
    $$('input[name="basemap"]').forEach((r) => r.addEventListener("change", () => setBasemap(r.value)));

    $("#opt-clip-stops").addEventListener("change", async (e) => {
      state.clipStops = e.target.checked;
      try {
        // remove the old stop markers, then load them again from the server
        CAT_ORDER.forEach((c) => { if (state.groups[c] && state.map.hasLayer(state.groups[c])) state.map.removeLayer(state.groups[c]); });
        state.markers = {};
        await loadStops();
        toast(state.clipStops ? "Showing only stops inside Islamabad (ST_Intersects)." : "Showing all stops, including those just outside the boundary.");
      } catch (err) { toast("Could not reload the stops.", true); }
    });

    $("#opt-clip").addEventListener("change", async (e) => {
      state.clip = e.target.checked;
      try { await loadRoutes(); toast(state.clip ? "Routes clipped to the Islamabad boundary (ST_Intersection)." : "Showing full route lengths."); }
      catch (err) { toast("Could not reload the routes.", true); }
    });

    $("#route-list").addEventListener("click", (e) => {
      const li = e.target.closest("li[data-code]");
      if (!li) return;
      if (state.selectedRoute === li.dataset.code) clearRoute(); else selectRoute(li.dataset.code);
    });
    $("#route-list").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.matches("li[data-code]")) e.target.click();
    });
    $("#route-detail").addEventListener("click", (e) => {
      if (e.target.closest("#btn-clear-route")) { clearRoute(); return; }
      const li = e.target.closest("li[data-stop]");
      if (li) focusStop(Number(li.dataset.stop));
    });
    $("#nearby-results").addEventListener("click", (e) => {
      const li = e.target.closest("li[data-stop]");
      if (li) focusStop(Number(li.dataset.stop));
    });

    $("#btn-pick").addEventListener("click", () => setPick(!state.nearby.active));
    $("#btn-clear-nearby").addEventListener("click", () => { clearNearby(); setPick(false); });
    $$('input[name="nearby-mode"]').forEach((r) => r.addEventListener("change", () => { $("#radius-row").hidden = r.value !== "within" || !r.checked; }));
    $("#radius").addEventListener("input", (e) => { $("#radius-out").textContent = `${e.target.value} m`; });

    $("#btn-back").addEventListener("click", () => {
      history.pushState(null, "", location.pathname + location.search);
      leaveApp();
    });
    $("#btn-collapse").addEventListener("click", () => $("#panel").classList.toggle("is-collapsed"));

    document.addEventListener("keydown", (e) => { if (e.key === "Escape") setPick(false); });
    initSearch();
  }

  /* ---------------------------------------------------------------
     Start
     --------------------------------------------------------------- */
  document.addEventListener("DOMContentLoaded", () => {
    initLanding();
    initUi();
    window.addEventListener("hashchange", route);
    if (location.hash === "#map") enterApp(true);
  });
})();
