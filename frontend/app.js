/* Hanoi Night-Tourism AI - Frontend Interactive Controller (v2.0) */

const CAT_META = {
  heritage_night: { label: "Di sản đêm", color: "#fbbf24", icon: "fa-landmark" },
  night_food: { label: "Ăn uống", color: "#fb7185", icon: "fa-utensils" },
  walking_market: { label: "Phố đi bộ, chợ", color: "#34d399", icon: "fa-store" },
  nightlife_cafe: { label: "Cafe, bar, nhạc sống", color: "#a78bfa", icon: "fa-martini-glass-citrus" },
  culture_art: { label: "Văn hóa, nghệ thuật", color: "#22d3ee", icon: "fa-masks-theater" },
  scenic_view: { label: "Ngắm cảnh", color: "#38bdf8", icon: "fa-binoculars" },
  daytime_heritage: { label: "Di tích ban ngày", color: "#94a3b8", icon: "fa-building-columns" },
};

/* One colour per leg of the route */
const LEG_PALETTE = ["#f59e0b", "#06b6d4", "#ec4899", "#10b981", "#a855f7", "#f97316", "#eab308", "#3b82f6"].map((hex) => ({ hex }));

const PRESETS = {
  heritage_food: {
    query: "khám phá tour đêm di tích lịch sử, thưởng thức ẩm thực phố cổ và dạo phố đi bộ Hà Nội",
    start: "17.5",
    end: "23.5",
    budget: 550000,
    stops: 4,
    transport: "motorbike",
    weather: "clear",
    companion: "friends",
    district: "all",
    cats: [],
    nightOnly: false,
  },
  sleepless: {
    query: "khám phá Hà Nội không ngủ sau 21h ăn đêm Tống Duy Tân bia Tạ Hiện phở gánh và chợ hoa Quảng Bá",
    start: "21",
    end: "26",
    budget: 450000,
    stops: 4,
    transport: "motorbike",
    weather: "clear",
    companion: "friends",
    district: "all",
    cats: [],
    nightOnly: true,
  },
  romantic: {
    query: "hẹn hò lãng mạn ngắm cảnh Hồ Tây rooftop bar nghe nhạc jazz Nhà hát Lớn và cocktail yên tĩnh",
    start: "17.5",
    end: "23.5",
    budget: 900000,
    stops: 4,
    transport: "car",
    weather: "cool",
    companion: "couple",
    district: "all",
    cats: [],
    nightOnly: true,
  },
  rainy: {
    query: "trời mưa buổi tối đi chơi trong nhà ấm cúng xem múa rối nước ăn chả cá và uống cà phê trứng nhạc acoustic",
    start: "18.5",
    end: "22.5",
    budget: 500000,
    stops: 3,
    transport: "car",
    weather: "rainy",
    companion: "couple",
    district: "Hoàn Kiếm",
    cats: [],
    nightOnly: true,
  },
  budget: {
    query: "sau 0h đêm đi ăn đêm cháo sườn bánh mì dân tổ phở gánh xôi đêm giá rẻ bình dân",
    start: "24",
    end: "27.5",
    budget: 150000,
    stops: 3,
    transport: "motorbike",
    weather: "clear",
    companion: "friends",
    district: "Hoàn Kiếm",
    cats: [],
    nightOnly: true,
  },
};

const state = {
  pois: [],
  lastOptimize: null,
  showBaselineRoute: false,
  darkTiles: true,
  laneLines: [], // legs on the map, see placeLaneLines()
  lastTransport: "motorbike", // of the itinerary on screen
  startLabel: "", // address text that the current start coordinates belong to
  pickingMapStart: false,
  map: null,
  startMarker: null,
  tileLayer: null,
  poiLayer: null,
  routeLayer: null,
  baselineLayer: null,
  charts: {},
  analyticsLoaded: false,
  optimizeRunId: 0,
  poiRequestId: 0,
  renderRunId: 0,
  isRecording: false,
  poiMarkers: {}, // poi id -> map marker
  shownPois: [], // result of the last search in the places tab
  shownPoiCount: 0,
  chatHistory: [], // sent with every question so that "còn chỗ nào rẻ hơn?" is understood
  chatRunId: 0,
  plannedPayload: "", // inputs behind the itinerary on screen
};

function fmtVnd(amount) {
  if (!amount) return "Miễn phí";
  return `${Number(amount).toLocaleString("vi-VN")}đ`;
}

function fmtHour(h) {
  const total = Math.round(h * 60); // round first so 23.999 becomes 00:00, not 23:60
  const hh = Math.floor(total / 60) % 24;
  return `${String(hh).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}${total >= 24 * 60 ? " (+1)" : ""}`;
}

/* "~" marks values that OpenStreetMap does not provide and that were estimated */
function fmtCost(p) {
  return `${p.source === "osm" && p.avg_cost_vnd ? "~" : ""}${fmtVnd(p.avg_cost_vnd)}`;
}

function fmtOpen(p) {
  if (p.close_hour - p.open_hour >= 24) return "Mở cả ngày đêm";
  const clock = (h) => fmtHour(h).replace(" (+1)", "");
  return `${p.source === "osm" && !p.osm_opening_hours ? "~" : ""}${clock(p.open_hour)}–${clock(p.close_hour)}`;
}

function categoryOf(p) {
  return CAT_META[p.category] || { label: p.category, color: "#94a3b8" };
}

/* "00:30 (+1)" -> "00:30": on an evening plan the next day is obvious */
function shortTime(text) {
  return text.replace(" (+1)", "");
}

const TRAVEL_MODES = { walk: "walking", motorbike: "two-wheeler", car: "driving" };

/* Google Maps directions through [lat, lon] points; without an origin it starts where the user is */
function directionsUrl(points, mode = "motorbike", origin = null) {
  const text = ([lat, lon]) => `${lat},${lon}`;
  const params = new URLSearchParams({ api: "1", destination: text(points[points.length - 1]), travelmode: TRAVEL_MODES[mode] });
  if (origin) params.set("origin", text(origin));
  if (points.length > 1) params.set("waypoints", points.slice(0, -1).map(text).join("|"));
  return `https://www.google.com/maps/dir/?${params}`;
}

let toastTimer;
function showToast(message, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), isError ? 7000 : 3500);
}

function openModal(id) {
  const modal = document.getElementById(id);
  modal.classList.remove("hidden");
  modal.querySelector("input:not([type=hidden])")?.focus();
}

function closeModal(modal) {
  if (modal.classList.contains("hidden")) return;
  modal.classList.add("hidden");
  modal.dispatchEvent(new Event("modal-closed"));
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/* Parsed JSON of a successful response, or an Error with a readable message */
async function readJson(resp) {
  const body = await resp.json().catch(() => null);
  if (resp.ok && body !== null) return body;
  const detail = body && body.detail;
  if (typeof detail === "string") throw new Error(detail);
  if (Array.isArray(detail)) {
    throw new Error(
      detail.map((d) => `${(d.loc || []).filter((x) => x !== "body").join(".")}: ${d.msg}`).join("; ")
    );
  }
  throw new Error(`Máy chủ gặp sự cố (HTTP ${resp.status}), vui lòng thử lại.`);
}

function describeError(err) {
  return err instanceof TypeError ? "Không kết nối được tới máy chủ." : err.message;
}

function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/* Ask for the admin key in a dialog; null when cancelled */
function askAdminKey(errorText = "") {
  const modal = document.getElementById("modal-admin-key");
  const form = document.getElementById("form-admin-key");
  const input = document.getElementById("admin-key-input");
  const error = document.getElementById("admin-key-error");
  const showError = (text) => {
    error.textContent = text;
    error.classList.toggle("hidden", !text);
  };
  input.value = "";
  showError(errorText);
  openModal("modal-admin-key");
  return new Promise((resolve) => {
    const finish = (key) => {
      form.removeEventListener("submit", onSubmit);
      modal.removeEventListener("modal-closed", onClosed);
      closeModal(modal);
      resolve(key);
    };
    const onClosed = () => finish(null);
    const onSubmit = (e) => {
      e.preventDefault();
      const key = input.value.trim();
      // fetch() throws on non-ASCII header values
      if (!/^[\x21-\x7e]+$/.test(key)) showError("Khóa chỉ gồm ký tự không dấu và không có khoảng trắng.");
      else finish(key);
    };
    form.addEventListener("submit", onSubmit);
    modal.addEventListener("modal-closed", onClosed);
  });
}

/* Write requests need the server's ADMIN_API_KEY; it is kept for this browser tab only. */
async function adminFetch(url, options = {}) {
  let key = sessionStorage.getItem("adminKey") || (await askAdminKey());
  while (key) {
    const resp = await fetch(url, { ...options, headers: { ...options.headers, "X-Admin-Key": key } });
    if (resp.status !== 401) {
      if (resp.status !== 503) sessionStorage.setItem("adminKey", key);
      return resp;
    }
    sessionStorage.removeItem("adminKey");
    key = await askAdminKey("Khóa không đúng, hãy nhập lại.");
  }
  return null;
}

function simpleMarkdown(text) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, '<strong class="text-amber-300">$1</strong>')
    .replace(/\*(.+?)\*/g, '<em class="text-slate-300">$1</em>')
    .replace(/`(.+?)`/g, '<code class="px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300 text-[11px]">$1</code>')
    .replace(/\n/g, "<br/>");
}

/* ================= START LOCATION: GPS + ADDRESS SEARCH + MAP PICKER ================= */
function updateStartCoordinates(lat, lon, labelText, triggerOptimize = false) {
  const clampedLat = Math.max(20.90, Math.min(21.15, Number(lat)));
  const clampedLon = Math.max(105.70, Math.min(105.98, Number(lon)));

  document.getElementById("input-start-lat").value = clampedLat.toFixed(5);
  document.getElementById("input-start-lon").value = clampedLon.toFixed(5);

  if (labelText) {
    document.getElementById("start-address-input").value = labelText;
    state.startLabel = labelText;
  }

  if (state.startMarker) {
    state.startMarker.setLatLng([clampedLat, clampedLon]);
  }
  if (triggerOptimize) {
    runOptimization();
  }
}

async function reverseGeocode(lat, lon) {
  try {
    const resp = await fetch(
      `https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lon}&zoom=18&addressdetails=1`,
      { headers: { "Accept-Language": "vi" }, signal: AbortSignal.timeout(3500) }
    );
    if (resp.ok) {
      const data = await resp.json();
      if (data && data.display_name) {
        const shortName = data.display_name.split(",").slice(0, 3).join(",").trim();
        return shortName;
      }
    }
  } catch (_e) {
    // Fallback to nearest local POI name
  }
  if (state.pois.length > 0) {
    let bestPoi = state.pois[0];
    let bestD = 999;
    state.pois.forEach((p) => {
      const d = Math.hypot(p.lat - lat, p.lon - lon);
      if (d < bestD) {
        bestD = d;
        bestPoi = p;
      }
    });
    return `Gần ${bestPoi.name} (${bestPoi.ward})`;
  }
  return `Vị trí (${lat.toFixed(4)}, ${lon.toFixed(4)})`;
}

/* Returns whether the typed address was found (and made the start point) */
async function searchStartAddress({ optimize = true } = {}) {
  const query = document.getElementById("start-address-input").value.trim();
  const statusEl = document.getElementById("start-location-status");
  if (!query) return false;

  statusEl.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1 text-cyan-400"></i>Đang tìm địa chỉ...';

  // 1. Known places first, by name only: a street name belongs to the address search below
  // (very short text like "a" would match almost any name)
  const plain = (text) => String(text || "").normalize("NFC").toLowerCase();
  const fold = (text) => plain(text).normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d");
  const nameHas = (normalize) => (p) => [p.name, p.name_en].some((name) => normalize(name).includes(normalize(query)));
  const typedWithoutAccents = fold(query) === plain(query);
  const matchedPoi =
    query.length >= 3 && (state.pois.find(nameHas(plain)) || (typedWithoutAccents && state.pois.find(nameHas(fold))));

  if (matchedPoi) {
    updateStartCoordinates(matchedPoi.lat, matchedPoi.lon, `${matchedPoi.name} (${matchedPoi.ward})`, optimize);
    state.map.setView([matchedPoi.lat, matchedPoi.lon], 15);
    statusEl.innerHTML = `<span class="text-emerald-400">✓ Đi từ: <b>${escapeHtml(matchedPoi.name)}</b></span>`;
    return true;
  }

  // 2. Query OpenStreetMap Nominatim Geocoder within Hanoi
  try {
    const qHanoi = query.toLowerCase().includes("hà nội") || query.toLowerCase().includes("hanoi")
      ? query
      : `${query}, Hà Nội, Việt Nam`;
    const url = `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(qHanoi)}&limit=1`;
    const resp = await fetch(url, { headers: { "Accept-Language": "vi" }, signal: AbortSignal.timeout(4500) });
    if (resp.ok) {
      const results = await resp.json();
      if (results && results.length > 0) {
        const hit = results[0];
        const lat = Number(hit.lat);
        const lon = Number(hit.lon);
        if (lat >= 20.90 && lat <= 21.15 && lon >= 105.70 && lon <= 105.98) {
          const label = hit.display_name.split(",").slice(0, 3).join(",").trim();
          updateStartCoordinates(lat, lon, label, optimize);
          state.map.setView([lat, lon], 15);
          statusEl.innerHTML = `<span class="text-emerald-400">✓ Đi từ: <b>${escapeHtml(label)}</b></span>`;
          return true;
        }
      }
    }
  } catch (_e) {
    // ignore network failure
  }

  statusEl.innerHTML = `<span class="text-amber-300">Không tìm thấy địa chỉ này ở Hà Nội. Hãy thử tên đường, hoặc chọn trên bản đồ.</span>`;
  return false;
}

function requestBrowserGeolocation() {
  const statusEl = document.getElementById("start-location-status");
  if (!navigator.geolocation) {
    statusEl.innerHTML = '<span class="text-rose-300">Trình duyệt này không hỗ trợ định vị.</span>';
    return;
  }
  statusEl.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1 text-cyan-400"></i>Đang lấy vị trí của bạn...';
  navigator.geolocation.getCurrentPosition(
    async ({ coords: { latitude, longitude } }) => {
      const inHanoi = latitude >= 20.90 && latitude <= 21.15 && longitude >= 105.70 && longitude <= 105.98;
      if (!inHanoi) {
        statusEl.innerHTML = '<span class="text-amber-300">Bạn đang ở ngoài khu vực Hà Nội nên điểm xuất phát được giữ nguyên.</span>';
        return;
      }
      const addr = await reverseGeocode(latitude, longitude);
      updateStartCoordinates(latitude, longitude, addr, true);
      state.map.setView([latitude, longitude], 14);
      statusEl.innerHTML = `<span class="text-emerald-400">✓ Đi từ: <b>${escapeHtml(addr)}</b></span>`;
    },
    (err) => {
      const reason = err.code === err.PERMISSION_DENIED ? "Bạn chưa cho phép trang này lấy vị trí." : "Không lấy được vị trí.";
      statusEl.innerHTML = `<span class="text-amber-300">${reason} Hãy nhập địa chỉ hoặc chọn trên bản đồ.</span>`;
    },
    { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 }
  );
}

/* ================= MAP SETUP & PARALLEL OFFSET MULTI-COLOR LEGS ================= */
function initMap() {
  state.map = L.map("hanoi-map", { zoomControl: true }).setView([21.0313, 105.849], 13);
  setMapTiles(true);
  state.poiLayer = L.layerGroup().addTo(state.map);
  state.baselineLayer = L.layerGroup().addTo(state.map);
  state.routeLayer = L.layerGroup().addTo(state.map);

  // Map click handler for picking start location
  state.map.on("zoomend", placeLaneLines);
  state.map.on("click", async (e) => {
    if (!state.pickingMapStart) return;
    state.pickingMapStart = false;
    document.getElementById("hanoi-map").classList.remove("picking-location");
    const { lat, lng } = e.latlng;
    const addr = await reverseGeocode(lat, lng);
    updateStartCoordinates(lat, lng, addr, true);
    document.getElementById("start-location-status").innerHTML =
      `<span class="text-emerald-400">✓ Đi từ: <b>${escapeHtml(addr)}</b></span>`;
  });
}

function setMapTiles(dark) {
  state.darkTiles = dark;
  if (state.tileLayer) {
    state.map.removeLayer(state.tileLayer);
  }
  // Both styles use OpenStreetMap tiles (no API key); the dark one is a CSS filter on the tiles
  state.tileLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, tuyến đường: <a href="https://project-osrm.org/">OSRM</a>, <a href="https://routing.openstreetmap.de/about.html">FOSSGIS</a>',
    maxZoom: 19,
    className: dark ? "map-tiles-dark" : "",
  }).addTo(state.map);
}

function placePopup(p) {
  const meta = categoryOf(p);
  return `
    <div style="min-width:215px">
      <div style="font-weight:700;color:#fbbf24;font-size:14px;margin-bottom:3px">${escapeHtml(p.name)}</div>
      <div style="font-size:12px;color:#94a3b8;margin-bottom:4px">${escapeHtml(meta.label)} • ${escapeHtml(p.ward)}</div>
      <div style="font-size:12.5px;margin-bottom:4px">${fmtOpen(p)} &nbsp;•&nbsp; ${fmtCost(p)}</div>
      <div style="font-size:12.5px;color:#cbd5e1;line-height:1.45">${escapeHtml(p.description_vi)}</div>
      <a href="${directionsUrl([[p.lat, p.lon]])}" target="_blank" rel="noopener" style="display:inline-block;margin-top:6px;color:#22d3ee;font-size:12.5px">Chỉ đường</a>
    </div>`;
}

function renderAllPoisOnMap() {
  if (!state.poiLayer) return;
  state.poiLayer.clearLayers();
  state.poiMarkers = {};
  state.pois.forEach((p) => {
    state.poiMarkers[p.id] = L.circleMarker([p.lat, p.lon], {
      radius: p.suggest === false ? 2.8 : p.source.startsWith("curated") ? 5.2 : 3.8,
      fillColor: categoryOf(p).color,
      color: "#0f172a",
      weight: 1,
      opacity: 0.9,
      fillOpacity: 0.78,
    })
      .bindPopup(placePopup(p))
      .addTo(state.poiLayer);
  });
}

function showOnMap(poiId) {
  const marker = state.poiMarkers[poiId];
  if (!marker) return;
  switchTab("planner");
  document.getElementById("hanoi-map").scrollIntoView({ behavior: "smooth", block: "center" });
  setTimeout(() => {
    state.map.invalidateSize();
    state.map.setView(marker.getLatLng(), 16);
    marker.openPopup();
  }, 200); // the map has no size while its tab is hidden
}

const EARTH_M_PER_DEG = 111320;

/* Metres between two [lat, lon] points (flat approximation, fine within a city) */
function metresBetween([lat1, lon1], [lat2, lon2]) {
  const kx = EARTH_M_PER_DEG * Math.cos((lat1 * Math.PI) / 180);
  return Math.hypot((lat2 - lat1) * EARTH_M_PER_DEG, (lon2 - lon1) * kx);
}

/* Street geometry from a public OSRM server, or null when it does not answer in time */
async function fetchStreetPath(from, to, onFoot) {
  const service = onFoot
    ? "https://routing.openstreetmap.de/routed-foot/route/v1/foot"
    : "https://router.project-osrm.org/route/v1/driving";
  try {
    const resp = await fetch(
      `${service}/${from[1]},${from[0]};${to[1]},${to[0]}?overview=full&geometries=geojson`,
      { signal: AbortSignal.timeout(3500) }
    );
    if (!resp.ok) return null;
    const coords = (await resp.json()).routes?.[0]?.geometry.coordinates;
    return coords?.length > 1 ? coords.map(([lon, lat]) => [lat, lon]) : null;
  } catch {
    return null;
  }
}

const WALK_LEG_M = 300; // nobody takes a motorbike or car for less
const WALK_GAP_M = 25; // a street ending further away than this needs a walking path to the place

/**
 * One leg as `ride` (solid line) plus `walks` (dotted lines). Routers only return points on the
 * street network, and the one for cars knows no pedestrian streets such as Tống Duy Tân: it stops
 * at the nearest road for cars. The rest of the way is therefore added on foot, up to the place.
 */
async function fetchLeg(from, to, transportMode) {
  const onFoot = transportMode === "walk" || metresBetween(from, to) < WALK_LEG_M;
  const ride = (await fetchStreetPath(from, to, onFoot)) || (onFoot && (await fetchStreetPath(from, to, false)));
  if (!ride) return { ride: null, walks: [[from, to]] };

  const walk = async (a, b) => {
    const gap = metresBetween(a, b);
    if (gap < 3) return null;
    const path = !onFoot && gap > WALK_GAP_M ? await fetchStreetPath(a, b, true) : null;
    return path ? [a, ...path, b] : [a, b];
  };
  const walks = await Promise.all([walk(from, ride[0]), walk(ride[ride.length - 1], to)]);
  return { ride, walks: walks.filter(Boolean) };
}

const LANE_STEP_M = 25; // legs are compared in pieces of this length
const LANE_NEAR_M = 14; // closer than this and parallel: the same street
const LANE_PX = 6; // distance on screen between legs that share a street

/**
 * Split each ride into short pieces and give the pieces that share a street with an earlier leg
 * a lane of their own, so the colours lie side by side. A leg keeps one lane for its whole length.
 */
function assignLanes(rides) {
  const placed = []; // pieces of the legs handled so far
  return rides.map((ride) => {
    if (!ride) return null;
    const points = [ride[0]];
    for (let i = 1; i < ride.length; i++) {
      const steps = Math.max(1, Math.ceil(metresBetween(ride[i - 1], ride[i]) / LANE_STEP_M));
      for (let k = 1; k <= steps; k++) {
        points.push([0, 1].map((axis) => ride[i - 1][axis] + ((ride[i][axis] - ride[i - 1][axis]) * k) / steps));
      }
    }
    const kx = Math.cos((points[0][0] * Math.PI) / 180);
    const pieces = points.slice(1).map((end, i) => {
      const dy = end[0] - points[i][0];
      const dx = (end[1] - points[i][1]) * kx;
      const len = Math.hypot(dx, dy) || 1e-12;
      return { mid: [(end[0] + points[i][0]) / 2, (end[1] + points[i][1]) / 2], dir: [dx / len, dy / len] };
    });
    // Compare positions across the street; along it, pieces may be up to one step apart
    const sharesStreet = (piece, other) => {
      if (Math.abs(piece.dir[0] * other.dir[0] + piece.dir[1] * other.dir[1]) < 0.9) return false;
      const dy = (piece.mid[0] - other.mid[0]) * EARTH_M_PER_DEG;
      const dx = (piece.mid[1] - other.mid[1]) * EARTH_M_PER_DEG * kx;
      const along = Math.abs(dx * other.dir[0] + dy * other.dir[1]);
      const across = Math.abs(dx * other.dir[1] - dy * other.dir[0]);
      return along <= LANE_STEP_M && across <= LANE_NEAR_M;
    };
    let lane = 0;
    const shared = pieces.map((piece) => {
      const others = placed.filter((other) => sharesStreet(piece, other));
      others.forEach((other) => { lane = Math.max(lane, other.lane + 1); });
      return others.length > 0;
    });
    pieces.forEach((piece, i) => placed.push({ ...piece, lane: shared[i] ? lane : 0 }));
    return { points, shared, lane };
  });
}

/* Move the shared parts of a leg to the right of its direction of travel, in screen pixels */
function laneLatLngs({ points, shared, lane }) {
  if (!lane) return points;
  const px = points.map((point) => state.map.latLngToLayerPoint(point));
  return px.map((pt, i) => {
    if (!(shared[i - 1] || shared[i])) return points[i];
    const before = px[Math.max(0, i - 1)];
    const after = px[Math.min(px.length - 1, i + 1)];
    const len = Math.hypot(after.x - before.x, after.y - before.y);
    if (!len) return points[i];
    const shift = (lane * LANE_PX) / len;
    return state.map.layerPointToLatLng([pt.x - (after.y - before.y) * shift, pt.y + (after.x - before.x) * shift]);
  });
}

/* Offsets are in pixels, so the lines are placed again after every zoom */
function placeLaneLines() {
  state.laneLines.forEach(({ leg, lines }) => {
    const latLngs = laneLatLngs(leg);
    lines.forEach((line) => line.setLatLngs(latLngs));
  });
}

async function renderRoutesOnMap(result, transportMode = state.lastTransport) {
  const runId = ++state.renderRunId;
  state.routeLayer.clearLayers();
  state.baselineLayer.clearLayers();
  state.laneLines = [];
  state.lastTransport = transportMode;

  const start = result.start_point;
  const optStops = result.optimized.stops || [];
  const baseStops = result.baseline.stops || [];

  // Draggable Start Marker 'S'
  state.startMarker = L.marker([start.lat, start.lon], {
    draggable: true,
    icon: L.divIcon({
      className: "",
      html: '<div class="start-marker-icon" title="Kéo thả để đổi điểm xuất phát">S</div>',
      iconSize: [34, 34],
      iconAnchor: [17, 17],
    }),
  })
    .bindPopup("<b>Điểm xuất phát</b><br/><span style='font-size:12px;color:#94a3b8'>Kéo điểm S để đổi chỗ xuất phát</span>")
    .addTo(state.routeLayer);

  state.startMarker.on("dragend", async (ev) => {
    const pos = ev.target.getLatLng();
    const addr = await reverseGeocode(pos.lat, pos.lng);
    updateStartCoordinates(pos.lat, pos.lng, addr, true);
    document.getElementById("start-location-status").innerHTML =
      `<span class="text-emerald-400">✓ Đi từ: <b>${escapeHtml(addr)}</b></span>`;
  });

  if (state.showBaselineRoute && baseStops.length > 0) {
    const bCoords = [[start.lat, start.lon], ...baseStops.map((s) => [s.poi.lat, s.poi.lon])];
    L.polyline(bCoords, {
      color: "#64748b",
      weight: 3,
      dashArray: "7, 7",
      opacity: 0.75,
    }).addTo(state.baselineLayer);
  }

  const legendEl = document.getElementById("leg-color-legend");
  if (optStops.length === 0) {
    legendEl.innerHTML = "";
    return;
  }

  const waypoints = [
    { lat: start.lat, lon: start.lon, label: "Xuất phát (S)" },
    ...optStops.map((s) => ({
      lat: s.poi.lat,
      lon: s.poi.lon,
      label: `#${s.order} ${s.poi.name}`,
      stop: s,
    })),
  ];

  const legs = await Promise.all(
    optStops.map((_s, idx) =>
      fetchLeg(
        [waypoints[idx].lat, waypoints[idx].lon],
        [waypoints[idx + 1].lat, waypoints[idx + 1].lon],
        transportMode
      )
    )
  );

  // A newer route started drawing while the streets were loading: drop this one instead of overlapping it
  if (runId !== state.renderRunId) return;

  const lanes = assignLanes(legs.map((leg) => leg.ride));
  const legendItemsHtml = [];

  legs.forEach((leg, idx) => {
    const palette = LEG_PALETTE[idx % LEG_PALETTE.length];
    const stop = optStops[idx];
    const fromTag = idx === 0 ? "S" : `#${idx}`;
    const toTag = `#${stop.order}`;

    // Every line has a dark casing underneath so that neighbouring colours stand out
    const draw = (coords, style = {}) =>
      [
        { color: "#020617", weight: 7.5, opacity: 0.85 },
        { color: palette.hex, weight: 4.8, opacity: 0.98 },
      ].map((base) => L.polyline(coords, { lineCap: "round", lineJoin: "round", ...base, ...style }).addTo(state.routeLayer));

    const walkLines = leg.walks.map((path) => draw(path, { dashArray: "1, 9" }));
    const rideLines = lanes[idx] ? draw(laneLatLngs(lanes[idx])) : null;
    if (rideLines) state.laneLines.push({ leg: lanes[idx], lines: rideLines });
    const legLine = (rideLines || walkLines[0])[1];

    legLine.bindTooltip(
      `<b>Chặng ${idx + 1} (${fromTag} → ${toTag})</b>: ${stop.distance_from_prev_km} km • ${Math.round(stop.travel_from_prev_min)} phút`,
      { sticky: true }
    );

    legendItemsHtml.push(`
      <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900/90 border border-slate-700/80">
        <span class="w-3.5 h-1.5 rounded-full" style="background:${palette.hex}"></span>
        <b style="color:${palette.hex}">${fromTag} → ${toTag}</b>
        <span class="text-slate-400">${stop.distance_from_prev_km} km • ${Math.round(stop.travel_from_prev_min)} phút</span>
      </span>
    `);
  });

  const walksApart = legs.some((leg) => leg.ride && leg.walks.some((path) => metresBetween(path[0], path[path.length - 1]) > WALK_GAP_M));
  if (walksApart) legendItemsHtml.push('<span class="text-slate-400 self-center">Nét chấm: đoạn đi bộ</span>');
  legendEl.innerHTML = legendItemsHtml.join("");

  // Draw numbered markers colored by their incoming leg color
  optStops.forEach((s, idx) => {
    const p = s.poi;
    const palette = LEG_PALETTE[idx % LEG_PALETTE.length];
    L.marker([p.lat, p.lon], {
      icon: L.divIcon({
        className: "",
        html: `<div class="route-marker-icon" style="background:${palette.hex}">${s.order}</div>`,
        iconSize: [32, 32],
        iconAnchor: [16, 16],
      }),
    })
      .bindPopup(`<div style="font-size:12.5px;color:#22d3ee">Điểm ${s.order}: ${shortTime(s.start_time)} – ${shortTime(s.departure_time)}</div>${placePopup(p)}`)
      .addTo(state.routeLayer);
  });

  const allBoundsCoords = waypoints.map((w) => [w.lat, w.lon]);
  state.map.fitBounds(L.latLngBounds(allBoundsCoords).pad(0.24));
}

/* ================= OPTIMIZATION & RECOMMENDATIONS ================= */
function collectPlannerPayload() {
  const lat = Number(document.getElementById("input-start-lat").value) || 21.0313;
  const lon = Number(document.getElementById("input-start-lon").value) || 105.8520;
  const selectedCats = [...document.querySelectorAll("#category-chips .chip-btn.selected")].map(
    (btn) => btn.dataset.cat
  );
  return {
    query_text: document.getElementById("input-query").value.trim() || "du lịch đêm Hà Nội",
    start_hour: Number(document.getElementById("input-start").value),
    end_hour: Number(document.getElementById("input-end").value),
    budget_vnd: Number(document.getElementById("input-budget").value),
    max_stops: Number(document.getElementById("input-stops").value),
    transport_mode: document.getElementById("input-transport").value,
    weather: document.getElementById("input-weather").value,
    companion: document.getElementById("input-companion").value,
    preferred_district: document.getElementById("input-district").value,
    preferred_categories: selectedCats, // empty: the server goes by what the visitor wrote
    start_lat: lat,
    start_lon: lon,
    only_night_economy: document.getElementById("input-night-only").checked,
  };
}

/* End times before the start make no sense: disable them and move the choice if needed */
function syncEndOptions() {
  const start = Number(document.getElementById("input-start").value);
  const end = document.getElementById("input-end");
  const options = [...end.options];
  options.forEach((o) => { o.disabled = Number(o.value) < start + 1; });
  if (end.selectedOptions[0].disabled) {
    end.value = (options.find((o) => Number(o.value) >= start + 3) || options[options.length - 1]).value;
  }
}

/* Keep labels in step with the inputs and tell when the itinerary on screen is out of date */
function refreshPlannerUi() {
  syncEndOptions();
  const value = (id) => document.getElementById(id).value;
  const label = (id) => document.getElementById(id).selectedOptions[0].textContent;
  document.getElementById("budget-label").textContent = fmtVnd(value("input-budget"));
  document.getElementById("stops-label").textContent = `${value("input-stops")} điểm`;
  document.getElementById("more-summary").textContent =
    `(${label("input-transport").toLowerCase()}, ${label("input-companion").toLowerCase()}, ${label("input-district")})`;
  const stale = Boolean(state.plannedPayload) && state.plannedPayload !== JSON.stringify(collectPlannerPayload());
  const notice = document.getElementById("stale-notice");
  notice.classList.toggle("hidden", !stale);
  notice.classList.toggle("flex", stale);
}

async function runOptimization({ scroll = false } = {}) {
  const btn = document.getElementById("btn-optimize");
  syncEndOptions();
  const payload = collectPlannerPayload();
  const runId = ++state.optimizeRunId;
  btn.disabled = true;
  btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i><span>Đang lập lịch trình...</span>';

  try {
    const post = (url, body) =>
      fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(readJson);
    const [plan, recs] = await Promise.all([
      post("/api/optimize-itinerary", payload),
      post("/api/recommend", { ...payload, top_k: 12, enforce_open_window: true }),
    ]);
    if (runId !== state.optimizeRunId) return; // superseded by a newer request

    state.lastOptimize = plan;
    state.plannedPayload = JSON.stringify(payload);
    renderTimeline(plan, payload);
    renderComparison(plan);
    const planned = new Set(plan.optimized.stops.map((s) => s.poi.id));
    renderMiniRecs((recs.recommendations || []).filter((r) => !planned.has(r.poi.id)).slice(0, 5));
    refreshPlannerUi();
    renderRoutesOnMap(plan, payload.transport_mode); // street geometry loads in the background
    if (scroll) document.getElementById("itinerary-results").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    console.error(err);
    if (runId !== state.optimizeRunId) return;
    showToast(`Chưa lập được lịch trình: ${describeError(err)}`, true);
    if (!state.lastOptimize) {
      document.getElementById("timeline-container").innerHTML =
        '<p class="text-sm text-rose-300">Chưa lập được lịch trình. Hãy bấm “Lập lịch trình” để thử lại.</p>';
    }
  } finally {
    if (runId === state.optimizeRunId) {
      btn.disabled = false;
      btn.innerHTML = '<i class="fa-solid fa-route"></i><span>Lập lịch trình</span>';
    }
  }
}

function itineraryText(data) {
  const s = data.optimized.summary;
  const lines = data.optimized.stops.map(
    (stop) => `${shortTime(stop.start_time)} – ${shortTime(stop.departure_time)}: ${stop.poi.name}, ${stop.poi.address} (${fmtCost(stop.poi)})`
  );
  return [`Lịch trình tối Hà Nội, ${shortTime(s.start_time)} – ${shortTime(s.end_time)}, tổng ${fmtVnd(s.total_cost_vnd)}`, ...lines].join("\n");
}

async function copyItinerary() {
  if (!state.lastOptimize) return;
  try {
    await navigator.clipboard.writeText(itineraryText(state.lastOptimize));
    showToast("Đã sao chép lịch trình.");
  } catch {
    showToast("Trình duyệt không cho phép sao chép.", true);
  }
}

function renderTimeline(data, payload) {
  const stops = data.optimized.stops || [];
  const s = data.optimized.summary;
  document.getElementById("itinerary-span-badge").textContent = stops.length
    ? `${shortTime(s.start_time)} → ${shortTime(s.end_time)} • ${s.stop_count} điểm • ${fmtVnd(s.total_cost_vnd)}`
    : "Chưa có điểm nào";

  const actions = document.getElementById("itinerary-actions");
  actions.classList.toggle("hidden", !stops.length);
  actions.classList.toggle("flex", stops.length > 0);

  const container = document.getElementById("timeline-container");
  if (!stops.length) {
    container.innerHTML = `<div class="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 text-sm text-amber-200">
      Không có nơi nào vừa mở cửa trong khung giờ này vừa hợp ngân sách. Hãy thử kéo dài thời gian, tăng ngân sách hoặc bỏ chọn khu vực.
    </div>`;
    return;
  }

  const start = [data.start_point.lat, data.start_point.lon];
  const points = stops.map((stop) => [stop.poi.lat, stop.poi.lon]);
  document.getElementById("link-full-route").href = directionsUrl(points, payload.transport_mode, start);

  const districtNote = data.district_relaxed
    ? `<div class="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-sm text-amber-200">
        ${escapeHtml(payload.preferred_district)} không có nơi nào hợp khung giờ và ngân sách, nên lịch trình lấy cả các khu khác.
      </div>`
    : "";

  container.innerHTML = districtNote + stops
    .map((stop, idx) => {
      const p = stop.poi;
      const color = LEG_PALETTE[idx % LEG_PALETTE.length].hex;
      const from = idx === 0 ? start : points[idx - 1];
      const reasons = (stop.reasons || [])
        .map((r) => `<span class="text-[11px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">${escapeHtml(r)}</span>`)
        .join("");
      return `
        <div class="timeline-item">
          <div class="absolute left-0 top-1 w-8 h-8 rounded-full flex items-center justify-center font-extrabold text-xs text-slate-950 shadow-md" style="background:${color}">${stop.order}</div>
          <div class="glass-sub rounded-xl p-3.5" style="border-left: 3px solid ${color}">
            <div class="text-xs text-slate-400 mb-1">
              <i class="fa-solid fa-route mr-1"></i>${stop.distance_from_prev_km} km, khoảng ${Math.round(stop.travel_from_prev_min)} phút từ ${idx === 0 ? "điểm xuất phát" : `điểm ${idx}`}
              ${stop.wait_min >= 1 ? `<span class="text-amber-300"> • chờ mở cửa ${Math.round(stop.wait_min)} phút</span>` : ""}
            </div>
            <div class="text-sm text-cyan-300 font-bold">${shortTime(stop.start_time)} – ${shortTime(stop.departure_time)}</div>
            <h3 class="text-base font-bold text-white leading-snug">${escapeHtml(p.name)}</h3>
            <p class="text-xs text-slate-400 mb-1.5">${escapeHtml(categoryOf(p).label)} • ${escapeHtml(p.address)}</p>
            <p class="text-sm text-slate-300 leading-relaxed mb-2">${escapeHtml(p.description_vi)}</p>
            <div class="flex flex-wrap gap-1.5 mb-2.5">${reasons}</div>
            <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
              <span class="text-emerald-300 font-semibold">${fmtCost(p)}</span>
              <span class="text-slate-300">Hợp ${Math.round(stop.match_percent)}%</span>
              <a href="${directionsUrl([points[idx]], payload.transport_mode, from)}" target="_blank" rel="noopener" class="text-cyan-300 hover:underline"><i class="fa-solid fa-diamond-turn-right mr-1"></i>Chỉ đường</a>
              <button type="button" data-show-poi="${escapeHtml(p.id)}" class="text-cyan-300 hover:underline">Xem trên bản đồ</button>
            </div>
          </div>
        </div>`;
    })
    .join("");
}

function renderComparison(data) {
  const c = data.comparison;
  const opt = data.optimized.summary;
  const base = data.baseline.summary;

  const distSign = c.distance_saved_km >= 0 ? "-" : "+";
  const timeSign = c.travel_time_saved_min >= 0 ? "-" : "+";

  document.getElementById("comparison-cards").innerHTML = `
    <div class="glass-sub rounded-xl p-3">
      <div class="text-[11px] text-slate-400">Quãng đường</div>
      <div class="text-lg font-extrabold ${c.distance_saved_km >= 0 ? "text-emerald-400" : "text-amber-300"}">
        ${distSign}${Math.abs(c.distance_saved_km)} km
      </div>
      <div class="text-[11px] text-slate-400">${c.distance_saved_pct >= 0 ? `Tiết kiệm ${c.distance_saved_pct}%` : "Đi xa hơn để hợp sở thích hơn"}</div>
    </div>
    <div class="glass-sub rounded-xl p-3">
      <div class="text-[11px] text-slate-400">Hợp sở thích hơn</div>
      <div class="text-lg font-extrabold text-amber-400">
        ${c.ai_match_gain_pct >= 0 ? "+" : ""}${c.ai_match_gain_pct}%
      </div>
      <div class="text-[11px] text-slate-400">Điểm do mô hình chấm</div>
    </div>
    <div class="glass-sub rounded-xl p-3">
      <div class="text-[11px] text-slate-400">Điểm hoạt động tối</div>
      <div class="text-lg font-extrabold text-cyan-400">${opt.night_coverage_pct}%</div>
      <div class="text-[11px] text-slate-400">${opt.night_economy_stops}/${opt.stop_count} điểm dừng</div>
    </div>
    <div class="glass-sub rounded-xl p-3">
      <div class="text-[11px] text-slate-400">Thời gian di chuyển</div>
      <div class="text-lg font-extrabold text-violet-300">${timeSign}${Math.abs(c.travel_time_saved_min)} phút</div>
      <div class="text-[11px] text-slate-400">Cả tuyến ${Math.round(opt.total_travel_min)} phút</div>
    </div>
  `;

  document.getElementById("comparison-table-body").innerHTML = `
    <tr>
      <td class="py-2 pr-2">Tổng quãng đường</td>
      <td class="py-2 px-2 text-right">${base.total_distance_km} km</td>
      <td class="py-2 pl-2 text-right font-bold text-emerald-400">${opt.total_distance_km} km</td>
    </tr>
    <tr>
      <td class="py-2 pr-2">Thời gian di chuyển</td>
      <td class="py-2 px-2 text-right">${base.total_travel_min} phút</td>
      <td class="py-2 pl-2 text-right font-bold text-emerald-400">${opt.total_travel_min} phút</td>
    </tr>
    <tr>
      <td class="py-2 pr-2">Hợp sở thích</td>
      <td class="py-2 px-2 text-right">${base.avg_ai_match_pct}%</td>
      <td class="py-2 pl-2 text-right font-bold text-amber-300">${opt.avg_ai_match_pct}%</td>
    </tr>
    <tr>
      <td class="py-2 pr-2">Đa dạng loại hình</td>
      <td class="py-2 px-2 text-right">${base.category_diversity} nhóm</td>
      <td class="py-2 pl-2 text-right font-bold text-cyan-300">${opt.category_diversity} nhóm</td>
    </tr>
    <tr>
      <td class="py-2 pr-2">Chi phí / Ngân sách</td>
      <td class="py-2 px-2 text-right">${fmtVnd(base.total_cost_vnd)}</td>
      <td class="py-2 pl-2 text-right font-bold text-white">${fmtVnd(opt.total_cost_vnd)} (${opt.budget_utilization_pct}%)</td>
    </tr>
  `;
}

function renderMiniRecs(recs) {
  document.getElementById("top-recs-mini").innerHTML = recs.length
    ? recs
        .map(({ poi: p, match_percent }) => `
          <button type="button" data-show-poi="${escapeHtml(p.id)}" class="w-full text-left glass-sub rounded-xl px-3 py-2 flex items-center justify-between gap-2 hover:border-amber-400/50 transition">
            <span class="min-w-0">
              <span class="block text-sm font-semibold text-white truncate">${escapeHtml(p.name)}</span>
              <span class="block text-xs text-slate-400">${escapeHtml(p.ward)} • ${fmtOpen(p)} • ${fmtCost(p)}</span>
            </span>
            <span class="shrink-0 text-xs font-bold text-amber-300">Hợp ${Math.round(match_percent)}%</span>
          </button>`)
        .join("")
    : '<p class="text-sm text-slate-400">Không còn nơi nào khác hợp với lựa chọn này.</p>';
}

/* ================= POI EXPLORER & ADMIN CRUD ================= */
async function loadPois() {
  const q = document.getElementById("poi-search").value.trim();
  const cat = document.getElementById("poi-filter-cat").value;
  const dist = document.getElementById("poi-filter-dist").value;
  const night = document.getElementById("poi-filter-night").checked;

  const params = new URLSearchParams({ limit: "500" });
  if (q) params.set("q", q);
  if (cat !== "all") params.set("category", cat);
  if (dist !== "all") params.set("district", dist);
  if (night) params.set("night_only", "true");

  const requestId = ++state.poiRequestId;
  let data;
  try {
    data = await readJson(await fetch(`/api/pois?${params.toString()}`));
  } catch (err) {
    if (requestId === state.poiRequestId) {
      document.getElementById("poi-count-label").textContent = `Không tải được danh sách: ${describeError(err)}`;
    }
    return;
  }
  if (requestId !== state.poiRequestId) return; // a newer search is on its way

  renderPoiCards(data.items, data.total);
}

/* Every place, for the map, the start address search and place names */
async function loadAllPois() {
  try {
    state.pois = (await readJson(await fetch("/api/pois?limit=500"))).items;
    renderWardOptions();
    renderAllPoisOnMap();
  } catch (err) {
    showToast(`Không tải được địa điểm lên bản đồ: ${describeError(err)}`, true);
  }
}

/* The wards that have places, in every area selector */
function renderWardOptions() {
  const wards = [...new Set(state.pois.map((p) => p.ward).filter(Boolean))].sort((a, b) => a.localeCompare(b, "vi"));
  document.querySelectorAll("optgroup[data-wards]").forEach((group) => {
    const select = group.closest("select");
    const chosen = select.value;
    group.innerHTML = wards.map((w) => `<option value="${escapeHtml(w)}">${escapeHtml(w)}</option>`).join("");
    select.value = chosen;
    if (select.selectedIndex < 0) select.value = "all";
  });
}

const POIS_PER_PAGE = 24;

function renderPoiCards(items, total) {
  state.shownPois = items;
  state.shownPoiCount = 0;
  document.getElementById("poi-count-label").textContent = `Tìm thấy ${total} địa điểm`;
  document.getElementById("poi-grid").innerHTML = items.length
    ? ""
    : '<p class="text-sm text-slate-400">Không tìm thấy địa điểm phù hợp. Hãy thử từ khóa ngắn hơn hoặc bỏ bớt bộ lọc.</p>';
  showMorePois();
}

function showMorePois() {
  const next = state.shownPois.slice(state.shownPoiCount, state.shownPoiCount + POIS_PER_PAGE);
  state.shownPoiCount += next.length;
  document.getElementById("poi-grid").insertAdjacentHTML("beforeend", next.map(poiCard).join(""));
  document.getElementById("btn-more-pois").classList.toggle("hidden", state.shownPoiCount >= state.shownPois.length);
}

function poiCard(p) {
  const meta = categoryOf(p);
  return `
    <article class="glass-card rounded-2xl p-4 flex flex-col justify-between gap-2.5">
      <div>
        <div class="flex items-start justify-between gap-2 mb-1">
          <span class="text-[11px] font-semibold px-2 py-0.5 rounded-full" style="background:${meta.color}22;color:${meta.color};border:1px solid ${meta.color}55">${escapeHtml(meta.label)}</span>
          ${p.rating ? `<span class="text-xs text-amber-300 font-semibold"><i class="fa-solid fa-star mr-0.5"></i>${p.rating}</span>` : ""}
        </div>
        <h3 class="text-base font-bold text-white leading-snug mt-1">${escapeHtml(p.name)}</h3>
        <p class="text-xs text-slate-400 mb-2">${escapeHtml(p.address)}</p>
        <p class="text-sm text-slate-300 line-clamp-3 leading-relaxed">${escapeHtml(p.description_vi)}</p>
      </div>
      <div class="pt-2 border-t border-slate-800 text-sm space-y-1.5">
        <div class="flex flex-wrap justify-between gap-2">
          <span class="text-slate-200"><i class="fa-regular fa-clock mr-1 text-slate-400"></i>${fmtOpen(p)}</span>
          <span class="text-emerald-300 font-semibold">${fmtCost(p)}</span>
        </div>
        <div class="flex flex-wrap gap-x-4">
          <button type="button" data-show-poi="${escapeHtml(p.id)}" class="text-cyan-300 hover:underline">Xem trên bản đồ</button>
          <a href="${directionsUrl([[p.lat, p.lon]])}" target="_blank" rel="noopener" class="text-cyan-300 hover:underline">Chỉ đường</a>
          ${p.source === "admin_created" ? `<button type="button" data-delete-poi="${escapeHtml(p.id)}" class="text-rose-400 hover:underline ml-auto">Xóa</button>` : ""}
        </div>
      </div>
    </article>`;
}

async function deletePoi(poiId) {
  const name = state.pois.find((p) => p.id === poiId)?.name || "địa điểm này";
  if (!confirm(`Xóa “${name}”? Không thể hoàn tác.`)) return;
  try {
    const resp = await adminFetch(`/api/pois/${encodeURIComponent(poiId)}`, { method: "DELETE" });
    if (!resp) return;
    await readJson(resp);
  } catch (err) {
    showToast(`Chưa xóa được: ${describeError(err)}`, true);
    return;
  }
  showToast(`Đã xóa “${name}”.`);
  await refreshAfterPoiChange();
}

/* The map needs every place, while the list may be showing a filtered search */
async function refreshAfterPoiChange() {
  state.analyticsLoaded = false;
  await Promise.all([loadPois(), loadAllPois(), checkHealth()]);
}

/* ---- "Add a place" form ---- */
let addPoiMap = null;
let addPoiMarker = null;

function openAddPoiForm() {
  openModal("modal-add-poi");
  document.getElementById("add-poi-error").classList.add("hidden");
  const form = document.getElementById("form-add-poi");
  if (!addPoiMap) {
    addPoiMap = L.map("add-poi-map").setView([21.0313, 105.852], 14);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "&copy; OpenStreetMap", maxZoom: 19 }).addTo(addPoiMap);
    addPoiMap.on("click", ({ latlng }) => {
      addPoiMarker = addPoiMarker || L.circleMarker(latlng, { radius: 9, color: "#ea580c", fillOpacity: 0.7 });
      addPoiMarker.setLatLng(latlng).addTo(addPoiMap);
      form.elements.lat.value = latlng.lat.toFixed(6);
      form.elements.lon.value = latlng.lng.toFixed(6);
      document.getElementById("add-poi-position").textContent = "Đã chọn, bấm chỗ khác để đổi";
    });
  }
  setTimeout(() => addPoiMap.invalidateSize(), 50);
}

async function submitAddPoi(event) {
  event.preventDefault();
  const form = event.target;
  const fd = new FormData(form);
  const errorEl = document.getElementById("add-poi-error");
  const showError = (text) => {
    errorEl.textContent = text;
    errorEl.classList.toggle("hidden", !text);
  };
  showError("");
  if (!fd.get("lat")) {
    showError("Hãy bấm vào bản đồ để chọn vị trí.");
    return;
  }
  const toHour = (text) => {
    const [h, m] = text.split(":").map(Number);
    return h + m / 60;
  };
  const openHour = toHour(fd.get("open_time"));
  let closeHour = toHour(fd.get("close_time"));
  if (closeHour <= openHour) closeHour += 24; // closes after midnight
  if (closeHour > 30) {
    showError("Giờ đóng cửa muộn nhất là 06:00 sáng hôm sau. Hãy kiểm tra lại giờ mở và đóng.");
    return;
  }
  const payload = {
    name: fd.get("name"),
    name_en: fd.get("name_en").trim() || fd.get("name"),
    category: fd.get("category"),
    address: fd.get("address").trim(), // the server adds the ward
    lat: Number(fd.get("lat")),
    lon: Number(fd.get("lon")),
    open_hour: openHour,
    close_hour: closeHour,
    avg_cost_vnd: Number(fd.get("avg_cost_vnd")),
    duration_min: Number(fd.get("duration_min")),
    description_vi: fd.get("description_vi"),
    description_en: fd.get("description_vi"),
    is_night_economy: fd.get("is_night_economy") === "on",
    indoor: fd.get("indoor") === "on",
    tags: [fd.get("category"), categoryOf({ category: fd.get("category") }).label.toLowerCase()],
  };
  const submitBtn = form.querySelector('button[type="submit"]');
  submitBtn.disabled = true;
  try {
    const resp = await adminFetch("/api/pois", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp) return;
    await readJson(resp);
  } catch (err) {
    showError(`Chưa lưu được: ${describeError(err)}`);
    return;
  } finally {
    submitBtn.disabled = false;
  }
  closeModal(document.getElementById("modal-add-poi"));
  form.reset();
  form.elements.lat.value = form.elements.lon.value = ""; // reset() does not clear hidden inputs
  addPoiMarker?.remove();
  document.getElementById("add-poi-position").textContent = "Bấm vào bản đồ để chọn";
  showToast(`Đã thêm “${payload.name}”.`);
  await refreshAfterPoiChange();
}

/* ================= VOICE CHAT ASSISTANT (SPEECH-TO-TEXT & TEXT-TO-SPEECH) ================= */
let voiceStatusTimer;
function showVoiceStatus(message, hideAfterMs = 0) {
  const bar = document.getElementById("voice-status-bar");
  clearTimeout(voiceStatusTimer);
  document.getElementById("voice-status-text").textContent = message;
  bar.classList.remove("hidden");
  bar.classList.add("flex");
  if (hideAfterMs) voiceStatusTimer = setTimeout(hideVoiceStatus, hideAfterMs);
}

function hideVoiceStatus() {
  clearTimeout(voiceStatusTimer);
  const bar = document.getElementById("voice-status-bar");
  bar.classList.add("hidden");
  bar.classList.remove("flex");
}

/* Browsers load the voice list in the background, so it is often empty at first */
function loadVoices() {
  const synth = window.speechSynthesis;
  const voices = synth.getVoices();
  if (voices.length) return Promise.resolve(voices);
  return new Promise((resolve) => {
    const finish = () => {
      clearTimeout(timer);
      synth.removeEventListener("voiceschanged", finish);
      resolve(synth.getVoices());
    };
    const timer = setTimeout(finish, 3000);
    synth.addEventListener("voiceschanged", finish);
  });
}

/* Chrome silently stops utterances longer than about 15 seconds, so read a few sentences at a time */
function splitForSpeech(text, maxLength = 180) {
  const chunks = [];
  // Punctuation inside "19:00" or "35.000" is not a sentence end
  for (const sentence of text.split(/(?<=[.!?:;]\s)/)) {
    for (let rest = sentence; rest; ) {
      let cut = rest.length;
      if (cut > maxLength) cut = rest.lastIndexOf(" ", maxLength) + 1 || maxLength;
      const piece = rest.slice(0, cut);
      rest = rest.slice(cut);
      const last = chunks.length - 1;
      if (last >= 0 && chunks[last].length + piece.length <= maxLength) chunks[last] += piece;
      else chunks.push(piece);
    }
  }
  return chunks.map((c) => c.trim()).filter(Boolean);
}

let speechRunId = 0;
window.speakText = async function (plainText, langCode = "vi") {
  if (!("speechSynthesis" in window)) {
    showVoiceStatus("Trình duyệt không hỗ trợ đọc giọng nói.", 5000);
    return;
  }
  window.speechSynthesis.cancel();
  const runId = ++speechRunId;
  const voices = await loadVoices();
  if (runId !== speechRunId) return; // stopped, or another answer is being read
  const voice = bestVoice(voices, langCode);
  const otherVoice = bestVoice(voices, langCode === "vi" ? "en" : "vi");
  if (!voice) {
    // Another language's voice would read this text as gibberish
    showVoiceStatus(
      langCode === "vi"
        ? "Máy này chưa có giọng đọc tiếng Việt. Hãy mở trang bằng Microsoft Edge, hoặc cài giọng tiếng Việt trong Windows."
        : "No English voice is installed on this device.",
      9000
    );
    return;
  }
  const pieces = speechSegments(plainText, langCode, Boolean(otherVoice)).flatMap((segment) =>
    splitForSpeech(segment.text).map((text) => ({ text, voice: segment.lang === langCode ? voice : otherVoice }))
  );
  for (const piece of pieces) {
    const utter = new SpeechSynthesisUtterance(piece.text);
    utter.voice = piece.voice;
    utter.lang = piece.voice.lang;
    utter.rate = 0.95; // a little slower than normal: names and numbers stay clear
    utter.onerror = (event) => {
      if (["canceled", "interrupted"].includes(event.error) || runId !== speechRunId) return;
      window.stopSpeaking();
      showVoiceStatus(
        event.error === "not-allowed"
          ? "Trình duyệt chặn tự động đọc. Hãy bấm nút Nghe ở câu trả lời."
          : `Không đọc được câu trả lời (${event.error}).`,
        6000
      );
    };
    window.speechSynthesis.speak(utter);
  }
};

window.stopSpeaking = function () {
  speechRunId += 1;
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
};

function initVoiceRecognition() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const micBtn = document.getElementById("btn-voice-mic");
  const recognitionErrors = {
    "not-allowed": "Micro đang bị chặn. Hãy bấm biểu tượng ổ khóa cạnh địa chỉ trang và cho phép Micro.",
    "service-not-allowed": "Trình duyệt này không cho phép nhận diện giọng nói. Hãy dùng Chrome hoặc Edge.",
    "audio-capture": "Không tìm thấy micro. Hãy kiểm tra micro đã cắm và được chọn trong Windows.",
    "no-speech": "Không nghe thấy gì. Hãy bấm Nói rồi nói gần micro hơn.",
    network: "Không kết nối được dịch vụ nhận diện giọng nói. Hãy kiểm tra mạng hoặc dùng Chrome/Edge.",
  };

  if (!SpeechRec) {
    micBtn.addEventListener("click", () => {
      showVoiceStatus("Trình duyệt này không nhận diện được giọng nói. Hãy dùng Chrome hoặc Edge.", 8000);
    });
    return;
  }

  const rec = new SpeechRec();
  let failed = false;
  rec.continuous = false;
  rec.interimResults = true;

  rec.onstart = () => {
    state.isRecording = true;
    micBtn.classList.add("mic-recording");
    failed = false;
    showVoiceStatus("Đang nghe, bạn hãy nói câu hỏi...");
  };

  rec.onresult = (event) => {
    let transcript = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      transcript += event.results[i][0].transcript;
    }
    document.getElementById("chat-input").value = transcript;
    showVoiceStatus(`Đang nghe: "${transcript}"`);
    if (event.results[event.results.length - 1].isFinal && transcript.trim().length > 1) {
      setTimeout(() => {
        const msg = document.getElementById("chat-input").value.trim();
        if (msg) {
          document.getElementById("chat-input").value = "";
          sendChatMessage(msg, { spoken: true });
        }
      }, 250);
    }
  };

  rec.onerror = (event) => {
    if (event.error === "aborted") return;
    failed = true;
    showVoiceStatus(recognitionErrors[event.error] || `Lỗi micro: ${event.error}`, 8000);
  };

  rec.onend = () => {
    state.isRecording = false;
    micBtn.classList.remove("mic-recording");
    if (!failed) hideVoiceStatus(); // "end" also follows an error, whose message must stay readable
  };

  micBtn.addEventListener("click", () => {
    if (state.isRecording) {
      rec.stop();
    } else {
      window.stopSpeaking();
      rec.lang = document.getElementById("voice-lang-select").value || "vi-VN";
      try {
        rec.start();
      } catch {
        // Already starting (double click): the running session continues
      }
    }
  });

  document.getElementById("btn-stop-voice").addEventListener("click", () => {
    if (state.isRecording) rec.stop();
    else hideVoiceStatus();
  });
}

const CHAT_EXAMPLES = [
  "Sau 0h đi ăn gì dưới 50k?",
  "Tối nay ăn ở đâu ngon quanh Hoàn Kiếm?",
  "Trời mưa thì ngồi cà phê nghe nhạc ở đâu?",
  "Late-night street food under 50k",
];

function startChat() {
  state.chatHistory = [];
  state.chatRunId += 1; // an answer still on its way belongs to the previous conversation
  window.stopSpeaking();
  document.getElementById("chat-messages").innerHTML = `
    <div class="glass-sub rounded-2xl p-4 text-sm text-slate-200 leading-relaxed">
      <p>Chào bạn! Bạn muốn ăn gì, uống gì hay đi đâu tối nay? Cứ kèm giờ, khu vực hoặc số tiền nếu có. Bạn có thể hỏi tiếp, ví dụ “còn chỗ nào rẻ hơn không?”.</p>
      <div class="flex flex-wrap gap-2 mt-3">
        ${CHAT_EXAMPLES.map((q) => `<button type="button" data-chat-example class="preset-btn">${escapeHtml(q)}</button>`).join("")}
      </div>
    </div>`;
}

function chatPlaceCard(item, lang) {
  const p = item.poi;
  const vi = lang === "vi";
  const closed = item.open_in_window === false ? `<span class="text-amber-300">${vi ? "Đóng cửa giờ bạn hỏi" : "Closed at that time"}</span>` : "";
  return `
    <div class="rounded-xl bg-slate-900/70 border border-slate-700/80 p-3">
      <div class="font-bold text-white leading-snug">${escapeHtml(vi ? p.name : p.name_en || p.name)}</div>
      <div class="text-xs text-slate-400">${escapeHtml(p.address)}</div>
      <div class="flex flex-wrap gap-x-3 text-[13px] mt-1">
        <span class="text-slate-200">${p.close_hour - p.open_hour >= 24 && !vi ? "Open 24 hours" : fmtOpen(p)}</span>
        <span class="text-emerald-300 font-semibold">${p.avg_cost_vnd || vi ? fmtCost(p) : "Free"}</span>${closed}
      </div>
      <div class="flex flex-wrap gap-x-4 text-[13px] mt-1.5">
        <button type="button" data-show-poi="${escapeHtml(p.id)}" class="text-cyan-300 hover:underline">${vi ? "Xem trên bản đồ" : "Show on map"}</button>
        <a href="${directionsUrl([[p.lat, p.lon]])}" target="_blank" rel="noopener" class="text-cyan-300 hover:underline">${vi ? "Chỉ đường" : "Directions"}</a>
      </div>
    </div>`;
}

/* Fill the planner with what the assistant understood from the question */
function planFromChat(ctx) {
  const nearest = (id, hour) => {
    const values = [...document.getElementById(id).options].map((o) => o.value);
    return values.reduce((a, b) => (Math.abs(b - hour) < Math.abs(a - hour) ? b : a));
  };
  const stops = 4;
  const limit = ctx.strict_max_cost_vnd;
  // A small amount is a price per place, a large one is for the whole evening
  const budget = limit === null ? ctx.budget_vnd : limit >= 200000 ? limit : limit * stops;
  fillPlanner({
    query: ctx.query_text.slice(0, 500),
    start: nearest("input-start", ctx.start_hour),
    end: nearest("input-end", ctx.end_hour),
    budget: Math.min(1500000, Math.max(50000, budget)),
    stops,
    transport: document.getElementById("input-transport").value,
    weather: ctx.weather,
    companion: ctx.companion,
    district: ctx.preferred_district,
    cats: ctx.strict_categories ? ctx.preferred_categories : [],
    nightOnly: false,
  });
  switchTab("planner");
  runOptimization({ scroll: true });
}

async function sendChatMessage(message, { spoken = false } = {}) {
  const box = document.getElementById("chat-messages");
  const runId = state.chatRunId;
  // insertAdjacentHTML (unlike innerHTML +=) keeps listeners on the earlier messages
  box.insertAdjacentHTML("beforeend", `
    <div class="flex justify-end">
      <div class="rounded-2xl bg-amber-500/20 border border-amber-400/40 px-4 py-2.5 max-w-[85%] text-sm text-amber-100">${escapeHtml(message)}</div>
    </div>
    <div class="glass-sub rounded-2xl p-3 w-fit text-sm text-slate-400"><i class="fa-solid fa-spinner fa-spin mr-1.5 text-amber-400"></i>Đang tìm...</div>
  `);
  const loading = box.lastElementChild;
  box.scrollTop = box.scrollHeight;

  try {
    if (message.trim().length < 2) throw new Error("Câu hỏi quá ngắn, hãy viết rõ hơn điều bạn muốn tìm.");
    const data = await readJson(
      await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, history: state.chatHistory.slice(-12) }),
      })
    );
    if (runId !== state.chatRunId) return;
    loading.remove();

    const lang = data.language || "vi";
    const vi = lang === "vi";
    const places = data.retrieved_pois;
    state.chatHistory.push(
      { role: "user", content: message },
      { role: "assistant", content: data.reply, poi_ids: places.map((item) => item.poi.id) }
    );

    box.insertAdjacentHTML("beforeend", `
      <div class="glass-sub rounded-2xl p-4 text-sm text-slate-200 leading-relaxed">
        <div>${simpleMarkdown(data.intro)}</div>
        ${places.length ? `<div class="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-3">${places.map((item) => chatPlaceCard(item, lang)).join("")}</div>` : ""}
        <div class="flex flex-wrap gap-2 mt-3">
          ${places.length ? `<button type="button" data-chat-action="plan" class="btn-soft"><i class="fa-solid fa-route mr-1.5"></i>${vi ? "Lập lịch trình từ câu hỏi này" : "Plan an evening from this"}</button>` : ""}
          <button type="button" data-chat-action="speak" class="btn-ghost"><i class="fa-solid fa-volume-high mr-1.5"></i>${vi ? "Nghe" : "Listen"}</button>
          <button type="button" data-chat-action="stop" class="btn-ghost" title="Dừng đọc" aria-label="Dừng đọc"><i class="fa-solid fa-stop"></i></button>
        </div>
      </div>
    `);
    const bubble = box.lastElementChild;
    const on = (action, handler) => bubble.querySelector(`[data-chat-action="${action}"]`)?.addEventListener("click", handler);
    on("speak", () => window.speakText(data.reply, lang));
    on("stop", window.stopSpeaking);
    on("plan", () => planFromChat(data.parsed_context));
    // Long answers: show their beginning, not their end
    box.scrollTop = bubble.offsetTop - box.offsetTop - 60;

    if (spoken || document.getElementById("toggle-auto-tts").checked) window.speakText(data.reply, lang);
  } catch (err) {
    if (runId !== state.chatRunId) return;
    loading.remove();
    box.insertAdjacentHTML(
      "beforeend",
      `<div class="text-sm text-rose-300">Trợ lý chưa trả lời được: ${escapeHtml(describeError(err))}</div>`
    );
    box.scrollTop = box.scrollHeight;
  }
}

/* ================= ANALYTICS DASHBOARD ================= */
async function loadAnalytics() {
  if (state.analyticsLoaded) return;
  let data;
  try {
    data = await readJson(await fetch("/api/metrics"));
  } catch (err) {
    document.getElementById("analytics-kpis").innerHTML =
      `<p class="text-sm text-rose-400">Không tải được số liệu: ${escapeHtml(describeError(err))}</p>`;
    return;
  }
  const ev = data.model_evaluation || {};
  const bench = ev.benchmark_comparison || {};
  const cl = bench.two_tower_contrastive_learning || {};
  const arch = ev.architecture || {};
  const independent = ev.independent_benchmark || {};
  const assistant = independent.results?.full_assistant || {};
  const keywordOnly = independent.results?.tfidf_content_baseline || {};
  const stats = data.dataset_stats || {};

  document.getElementById("analytics-kpis").innerHTML = `
    <div class="glass-card rounded-2xl p-4">
      <div class="text-xs text-slate-400">Trợ lý gợi ý trúng ý câu hỏi</div>
      <div class="text-2xl font-extrabold text-amber-400 mt-1">${((assistant.hit_at_4 || 0) * 100).toFixed(1)}%</div>
      <div class="text-[11px] text-emerald-400 mt-1">${independent.queries || 0} câu hỏi viết tay • chỉ so từ khóa: ${((keywordOnly.hit_at_4 || 0) * 100).toFixed(1)}%</div>
    </div>
    <div class="glass-card rounded-2xl p-4">
      <div class="text-xs text-slate-400">Gợi ý đúng giờ và đúng giá (top 5)</div>
      <div class="text-2xl font-extrabold text-emerald-400 mt-1">${((cl.constraint_satisfaction_at_5 || 0) * 100).toFixed(1)}%</div>
      <div class="text-[11px] text-slate-400 mt-1">NDCG@10: ${((cl.ndcg_at_10 || 0) * 100).toFixed(1)}% trên câu hỏi mô phỏng</div>
    </div>
    <div class="glass-card rounded-2xl p-4">
      <div class="text-xs text-slate-400">Tìm được địa điểm mới (Cold-Start Hit@10)</div>
      <div class="text-2xl font-extrabold text-cyan-400 mt-1">${((cl.cold_start_hit_at_10 || 0) * 100).toFixed(1)}%</div>
      <div class="text-[11px] text-slate-400 mt-1">Trên ${(ev.dataset_summary?.cold_start_poi_ids || []).length} điểm mới chưa từng huấn luyện</div>
    </div>
    <div class="glass-card rounded-2xl p-4">
      <div class="text-xs text-slate-400">Dữ liệu và mô hình</div>
      <div class="text-2xl font-extrabold text-violet-300 mt-1">${stats.total_pois || 0} địa điểm</div>
      <div class="text-[11px] text-slate-400 mt-1">${stats.night_economy_pois || 0} nơi hoạt động buổi tối • ${((arch.trainable_parameters || 0) / 1000).toFixed(0)}K tham số</div>
    </div>
  `;

  Object.values(state.charts).forEach((ch) => ch.destroy());
  state.charts = {};

  Chart.defaults.color = "#cbd5e1";
  Chart.defaults.borderColor = "rgba(148,163,184,0.12)";

  const pop = bench.popularity_baseline || {};
  const tfidf = bench.tfidf_content_baseline || {};
  state.charts.benchmark = new Chart(document.getElementById("chart-benchmark"), {
    type: "bar",
    data: {
      labels: ["Recall@5", "Recall@10", "MRR", "NDCG@10", "Constraint@5", "Cold-Start Hit@10"],
      datasets: [
        {
          label: "Popularity Baseline",
          data: [pop.recall_at_5, pop.recall_at_10, pop.mrr, pop.ndcg_at_10, pop.constraint_satisfaction_at_5, pop.cold_start_hit_at_10],
          backgroundColor: "rgba(148, 163, 184, 0.55)",
          borderRadius: 5,
        },
        {
          label: "TF-IDF Content-Based",
          data: [tfidf.recall_at_5, tfidf.recall_at_10, tfidf.mrr, tfidf.ndcg_at_10, tfidf.constraint_satisfaction_at_5, tfidf.cold_start_hit_at_10],
          backgroundColor: "rgba(34, 211, 238, 0.7)",
          borderRadius: 5,
        },
        {
          label: "Two-Tower Contrastive Learning (Ours)",
          data: [cl.recall_at_5, cl.recall_at_10, cl.mrr, cl.ndcg_at_10, cl.constraint_satisfaction_at_5, cl.cold_start_hit_at_10],
          backgroundColor: "rgba(245, 158, 11, 0.92)",
          borderRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y: { beginAtZero: true, max: 1.0 } },
    },
  });

  const hist = ev.training_history || [];
  state.charts.training = new Chart(document.getElementById("chart-training"), {
    type: "line",
    data: {
      labels: hist.map((h) => `Ep ${h.epoch}`),
      datasets: [
        {
          label: "InfoNCE Train Loss",
          data: hist.map((h) => h.train_loss),
          borderColor: "#fb7185",
          backgroundColor: "rgba(251,113,133,0.15)",
          yAxisID: "yLoss",
          tension: 0.3,
          pointRadius: 1.5,
        },
        {
          label: "Val NDCG@10",
          data: hist.map((h) => h.val_ndcg_at_10),
          borderColor: "#34d399",
          backgroundColor: "rgba(52,211,153,0.15)",
          yAxisID: "yMetric",
          tension: 0.3,
          pointRadius: 1.5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        yLoss: { type: "linear", position: "left", title: { display: true, text: "InfoNCE Loss" } },
        yMetric: { type: "linear", position: "right", min: 0, max: 1, grid: { drawOnChartArea: false }, title: { display: true, text: "Val NDCG@10" } },
      },
    },
  });

  const byCat = stats.by_category || {};
  const catKeys = Object.keys(byCat);
  state.charts.category = new Chart(document.getElementById("chart-category"), {
    type: "doughnut",
    data: {
      labels: catKeys.map((k) => (CAT_META[k] ? CAT_META[k].label : k)),
      datasets: [
        {
          data: catKeys.map((k) => byCat[k]),
          backgroundColor: catKeys.map((k) => (CAT_META[k] ? CAT_META[k].color : "#94a3b8")),
          borderWidth: 0,
        },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "right" } } },
  });

  const byWard = Object.fromEntries(Object.entries(stats.by_ward || {}).sort((a, b) => b[1] - a[1]).slice(0, 12));
  state.charts.district = new Chart(document.getElementById("chart-district"), {
    type: "bar",
    data: {
      labels: Object.keys(byWard).map((w) => w.replace(/^Phường /, "")),
      datasets: [
        {
          label: "Số điểm du lịch & kinh tế đêm",
          data: Object.values(byWard),
          backgroundColor: "rgba(167, 139, 250, 0.85)",
          borderRadius: 6,
        },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });

  state.analyticsLoaded = true;
}

/* ================= EVENT LISTENERS & BOOTSTRAP ================= */
function fillPlanner(p) {
  const values = {
    "input-query": p.query,
    "input-start": p.start,
    "input-end": p.end,
    "input-budget": p.budget,
    "input-stops": p.stops,
    "input-transport": p.transport,
    "input-weather": p.weather,
    "input-companion": p.companion,
    "input-district": p.district,
  };
  Object.entries(values).forEach(([id, value]) => { document.getElementById(id).value = value; });
  const area = document.getElementById("input-district");
  if (area.selectedIndex < 0) area.value = "all"; // a ward without places
  document.getElementById("input-night-only").checked = p.nightOnly;
  document.querySelectorAll("#category-chips .chip-btn").forEach((btn) => {
    btn.classList.toggle("selected", p.cats.includes(btn.dataset.cat));
  });
  refreshPlannerUi();
}

function switchTab(name) {
  document.querySelectorAll(".nav-tab").forEach((tab) => {
    const active = tab.dataset.tab === name;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${name}`));
  if (name === "planner") setTimeout(() => state.map.invalidateSize(), 150);
  if (name === "analytics") loadAnalytics();
}

async function checkHealth() {
  const pill = document.getElementById("health-pill");
  try {
    const h = await readJson(await fetch("/api/health"));
    pill.innerHTML = `<span class="w-2 h-2 rounded-full bg-emerald-400"></span><span>${h.total_pois} địa điểm</span>`;
  } catch {
    pill.innerHTML = '<span class="w-2 h-2 rounded-full bg-rose-400"></span><span>Mất kết nối</span>';
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const byId = (id) => document.getElementById(id);
  initMap();
  initVoiceRecognition();
  startChat();
  state.startLabel = byId("start-address-input").value;

  document.querySelectorAll(".nav-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      switchTab(tab.dataset.tab);
      window.scrollTo({ top: 0 });
    });
  });
  document.addEventListener("click", (e) => {
    const target = e.target.closest("[data-show-poi], [data-delete-poi], [data-close-modal], [data-chat-example]");
    if (!target) return;
    if (target.dataset.showPoi) showOnMap(target.dataset.showPoi);
    else if (target.dataset.deletePoi) deletePoi(target.dataset.deletePoi);
    else if ("closeModal" in target.dataset) closeModal(target.closest(".modal"));
    else sendChatMessage(target.textContent.trim());
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const open = [...document.querySelectorAll(".modal:not(.hidden)")].pop();
    if (open) closeModal(open);
  });

  // Start location
  byId("btn-gps-start").addEventListener("click", requestBrowserGeolocation);
  byId("btn-search-start").addEventListener("click", () => searchStartAddress());
  byId("start-address-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      searchStartAddress();
    }
  });
  byId("btn-pick-map-start").addEventListener("click", () => {
    state.pickingMapStart = true;
    byId("hanoi-map").classList.add("picking-location");
    byId("hanoi-map").scrollIntoView({ behavior: "smooth", block: "center" });
    byId("start-location-status").innerHTML = '<span class="text-amber-300">Bấm vào chỗ bạn xuất phát trên bản đồ.</span>';
  });

  // Planner
  byId("planner-form").addEventListener("input", refreshPlannerUi);
  byId("planner-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    // An address that was typed but not searched yet must not be ignored silently
    const address = byId("start-address-input");
    const typed = address.value.trim();
    if (!typed) address.value = state.startLabel;
    else if (typed !== state.startLabel && !(await searchStartAddress({ optimize: false }))) {
      showToast("Không tìm thấy điểm xuất phát, nên chưa lập lịch trình.", true);
      address.focus();
      return;
    }
    runOptimization({ scroll: true });
  });
  document.querySelectorAll("#category-chips .chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.classList.toggle("selected");
      refreshPlannerUi();
    });
  });
  document.querySelectorAll(".preset-btn[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      fillPlanner(PRESETS[btn.dataset.preset]);
      runOptimization({ scroll: true });
    });
  });
  byId("btn-refresh-plan").addEventListener("click", () => runOptimization({ scroll: true }));
  byId("btn-copy-plan").addEventListener("click", copyItinerary);
  byId("btn-toggle-map-style").addEventListener("click", () => setMapTiles(!state.darkTiles));
  byId("btn-toggle-baseline").addEventListener("click", (e) => {
    state.showBaselineRoute = !state.showBaselineRoute;
    e.currentTarget.setAttribute("aria-pressed", String(state.showBaselineRoute));
    if (state.lastOptimize) renderRoutesOnMap(state.lastOptimize);
  });

  // Places
  const debouncedLoadPois = debounce(loadPois, 250);
  ["poi-search", "poi-filter-cat", "poi-filter-dist", "poi-filter-night"].forEach((id) => {
    // "input" fires for text, selects and checkboxes alike
    byId(id).addEventListener("input", debouncedLoadPois);
  });
  byId("btn-more-pois").addEventListener("click", showMorePois);
  byId("btn-open-add-poi").addEventListener("click", openAddPoiForm);
  byId("form-add-poi").addEventListener("submit", submitAddPoi);

  // Chat
  byId("btn-new-chat").addEventListener("click", startChat);
  byId("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const msg = byId("chat-input").value.trim();
    if (!msg) return;
    byId("chat-input").value = "";
    sendChatMessage(msg);
  });

  refreshPlannerUi();
  await Promise.all([checkHealth(), loadAllPois(), loadPois(), runOptimization()]);
});
