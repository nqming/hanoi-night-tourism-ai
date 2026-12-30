/* Colours are design tokens: change them in styles.css */
const CAT_META = {
  heritage_night: { label: "Di sản đêm", color: "var(--cat-heritage)" },
  night_food: { label: "Ăn uống", color: "var(--cat-food)" },
  walking_market: { label: "Phố đi bộ, chợ", color: "var(--cat-market)" },
  nightlife_cafe: { label: "Cafe, bar, nhạc sống", color: "var(--cat-cafe)" },
  culture_art: { label: "Văn hóa, nghệ thuật", color: "var(--cat-culture)" },
  scenic_view: { label: "Ngắm cảnh", color: "var(--cat-scenic)" },
  daytime_heritage: { label: "Di tích ban ngày", color: "var(--cat-daytime)" },
};

/* One colour per leg; the seventh and eighth stop, only added by hand, start over */
const legColor = (idx) => `var(--leg-${(idx % 6) + 1})`;

const DEFAULT_START_LABEL = "Hồ Hoàn Kiếm, Hà Nội"; // as in index.html

const darkTheme = window.matchMedia("(prefers-color-scheme: dark)");

const PRESETS = {
  heritage_food: {
    query: "khám phá tour đêm di tích lịch sử, thưởng thức ẩm thực phố cổ và dạo phố đi bộ Hà Nội",
    start: "17.5",
    end: "23.5",
    budget: 550000,
    stops: 4,
    transport: "motorbike",
    weather: "auto",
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
    weather: "auto",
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
    weather: "auto",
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
    weather: "auto",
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
  darkTiles: false,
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
  plannedInputs: "", // form behind the itinerary on screen, see plannerInputs()
  planPayload: null, // request behind it, without the stops the visitor chose
  planIsCustom: false, // the visitor changed its stops
  planStartLabel: "",
  planRecs: [],
  undoPlans: [], // itineraries before each change of the stops
  reports: [], // visitors' reports in the admin's list
};

const numberLocale = (lang) => (lang === "en" ? "en-GB" : "vi-VN");

function fmtVnd(amount, lang = uiLang) {
  if (!amount) return t("Miễn phí", {}, lang);
  const number = Number(amount).toLocaleString(numberLocale(lang));
  return lang === "en" ? `${number} VND` : `${number}đ`;
}

/* 0.43 -> "0,43" in Vietnamese, "0.43" in English */
function fmtNum(n) {
  return Number(n).toLocaleString(numberLocale(uiLang), { maximumFractionDigits: 2 });
}

function fmtHour(h) {
  const total = Math.round(h * 60); // round first so 23.999 becomes 00:00, not 23:60
  const hh = Math.floor(total / 60) % 24;
  return `${String(hh).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}${total >= 24 * 60 ? " (+1)" : ""}`;
}

/* "~" marks values that OpenStreetMap does not provide and that were estimated */
function fmtCost(p, lang = uiLang) {
  return `${p.source === "osm" && p.avg_cost_vnd ? "~" : ""}${fmtVnd(p.avg_cost_vnd, lang)}`;
}

function fmtOpen(p, lang = uiLang) {
  if (p.close_hour - p.open_hour >= 24) return t("Mở cả ngày đêm", {}, lang);
  const clock = (h) => shortTime(fmtHour(h));
  return `${p.source === "osm" && !p.osm_opening_hours ? "~" : ""}${clock(p.open_hour)}–${clock(p.close_hour)}`;
}

function categoryOf(p) {
  const meta = CAT_META[p.category] || { label: p.category, color: "var(--muted)" };
  return { ...meta, label: t(meta.label) };
}

const placeName = (p, lang = uiLang) => (lang === "en" && p.name_en) || p.name;
const placeText = (p) => (uiLang === "en" && p.description_en) || p.description_vi;
const hoursNote = (p) => (uiLang === "en" ? p.hours_note_en : p.hours_note_vi) || "";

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
  if (!modal.open) modal.showModal();
  modal.querySelector("input:not([type=hidden])")?.focus();
}

function closeModal(modal) {
  if (modal.open) modal.close();
}

/* What to show in place of content that is missing or failed to load */
function messageHtml({ icon, title, text = "", action = "" }) {
  return `
    <div class="empty">
      <i class="fa-solid ${icon}" aria-hidden="true"></i>
      <strong>${escapeHtml(title)}</strong>
      ${text ? `<p>${escapeHtml(text)}</p>` : ""}
      ${action}
    </div>`;
}

function retryButton(what) {
  return `<button type="button" data-retry="${what}" class="btn btn-secondary">${t("Thử lại")}</button>`;
}

function skeletonHtml(count, height) {
  return `<div class="grid gap-4" aria-hidden="true">${`<div class="skeleton" style="height:${height}px"></div>`.repeat(count)}</div>`;
}

/* A busy button keeps its size and place, only its icon and text change */
function setButton(btn, icon, text, busy = false) {
  btn.disabled = busy;
  btn.innerHTML = `<i class="fa-solid ${icon}" aria-hidden="true"></i><span>${text}</span>`;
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
  if (typeof detail === "string") throw new Error(t(detail));
  if (Array.isArray(detail)) {
    throw new Error(
      detail.map((d) => `${(d.loc || []).filter((x) => x !== "body").join(".")}: ${d.msg}`).join("; ")
    );
  }
  throw new Error(t("Máy chủ gặp sự cố (HTTP {status}), vui lòng thử lại.", { status: resp.status }));
}

async function postJson(url, body) {
  return readJson(await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }));
}

function describeError(err) {
  return err instanceof TypeError ? t("Không kết nối được tới máy chủ.") : err.message;
}

function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

let cancelAdminKey = null;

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
  cancelAdminKey?.();
  input.value = "";
  showError(errorText);
  openModal("modal-admin-key");
  return new Promise((resolve) => {
    const finish = (key) => {
      form.removeEventListener("submit", onSubmit);
      modal.removeEventListener("close", onClosed);
      cancelAdminKey = null;
      closeModal(modal);
      resolve(key);
    };
    const onClosed = () => { if (!modal.open) finish(null); }; // a late event of the previous question
    cancelAdminKey = () => finish(null);
    const onSubmit = (e) => {
      e.preventDefault();
      const key = input.value.trim();
      // fetch() throws on non-ASCII header values
      if (!/^[\x21-\x7e]+$/.test(key)) showError(t("Khóa chỉ gồm ký tự không dấu và không có khoảng trắng."));
      else finish(key);
    };
    form.addEventListener("submit", onSubmit);
    modal.addEventListener("close", onClosed);
  });
}

/* Resolves to whether the deletion was confirmed. A "close" event arrives a moment after the dialog
   closes; when it is open again by then, the event belongs to the previous question and is ignored. */
let answerConfirm = null;

function settleConfirm(confirmed) {
  const answer = answerConfirm;
  answerConfirm = null;
  closeModal(document.getElementById("modal-confirm"));
  answer?.(confirmed);
}

function confirmDeletion(name) {
  settleConfirm(false);
  document.getElementById("confirm-title").textContent = t("Xóa “{name}”?", { name });
  document.getElementById("modal-confirm").showModal();
  return new Promise((resolve) => { answerConfirm = resolve; });
}

/* Write requests need the server's ADMIN_API_KEY; it is kept for this browser tab only. */
async function adminFetch(url, options = {}) {
  let key = sessionStorage.getItem("adminKey") || (await askAdminKey());
  while (key) {
    const resp = await fetch(url, { ...options, headers: { ...options.headers, "X-Admin-Key": key } });
    if (resp.status !== 401) {
      if (![429, 503].includes(resp.status)) sessionStorage.setItem("adminKey", key);
      return resp;
    }
    sessionStorage.removeItem("adminKey");
    key = await askAdminKey(t("Khóa không đúng, hãy nhập lại."));
  }
  return null;
}

function simpleMarkdown(text) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/`(.+?)`/g, '<code>$1</code>')
    .replace(/\n/g, "<br/>");
}

/* ================= START LOCATION: GPS + ADDRESS SEARCH + MAP PICKER ================= */
const START_STATUS_ICONS = { busy: "fa-spinner fa-spin", ok: "fa-circle-check text-ok", warn: "fa-circle-exclamation text-warn" };

function setStartStatus(kind, text) {
  document.getElementById("start-location-status").innerHTML =
    text && `<i class="fa-solid ${START_STATUS_ICONS[kind]} mr-1.5" aria-hidden="true"></i>${escapeHtml(text)}`;
}

function setPickingStart(on) {
  state.pickingMapStart = on;
  document.getElementById("hanoi-map").classList.toggle("picking-location", on);
  document.getElementById("btn-pick-map-start").setAttribute("aria-pressed", String(on));
}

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
    return t("Gần {place}", { place: `${placeName(bestPoi)} (${t(bestPoi.ward)})` });
  }
  return t("Vị trí ({lat}, {lon})", { lat: lat.toFixed(4), lon: lon.toFixed(4) });
}

/* Returns whether the typed address was found (and made the start point) */
async function searchStartAddress({ optimize = true } = {}) {
  const query = document.getElementById("start-address-input").value.trim();
  if (!query) return false;

  setStartStatus("busy", t("Đang tìm địa chỉ..."));

  // 1. Known places first, by name only: a street name belongs to the address search below
  // (very short text like "a" would match almost any name)
  const plain = (text) => String(text || "").normalize("NFC").toLowerCase();
  const fold = (text) => plain(text).normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d");
  const nameHas = (normalize) => (p) => [p.name, p.name_en].some((name) => normalize(name).includes(normalize(query)));
  const typedWithoutAccents = fold(query) === plain(query);
  const matchedPoi =
    query.length >= 3 && (state.pois.find(nameHas(plain)) || (typedWithoutAccents && state.pois.find(nameHas(fold))));

  if (matchedPoi) {
    updateStartCoordinates(matchedPoi.lat, matchedPoi.lon, `${placeName(matchedPoi)} (${t(matchedPoi.ward)})`, optimize);
    state.map.setView([matchedPoi.lat, matchedPoi.lon], 15);
    setStartStatus("ok", t("Đi từ: {place}", { place: placeName(matchedPoi) }));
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
          setStartStatus("ok", t("Đi từ: {place}", { place: label }));
          return true;
        }
      }
    }
  } catch (_e) {
    // ignore network failure
  }

  setStartStatus("warn", t("Không tìm thấy địa chỉ này ở Hà Nội. Hãy thử tên đường, hoặc chọn trên bản đồ."));
  return false;
}

function requestBrowserGeolocation() {
  if (!navigator.geolocation) {
    setStartStatus("warn", t("Trình duyệt này không hỗ trợ định vị."));
    return;
  }
  setStartStatus("busy", t("Đang lấy vị trí của bạn..."));
  navigator.geolocation.getCurrentPosition(
    async ({ coords: { latitude, longitude } }) => {
      const inHanoi = latitude >= 20.90 && latitude <= 21.15 && longitude >= 105.70 && longitude <= 105.98;
      if (!inHanoi) {
        setStartStatus("warn", t("Bạn đang ở ngoài khu vực Hà Nội nên điểm xuất phát được giữ nguyên."));
        return;
      }
      const addr = await reverseGeocode(latitude, longitude);
      updateStartCoordinates(latitude, longitude, addr, true);
      state.map.setView([latitude, longitude], 14);
      setStartStatus("ok", t("Đi từ: {place}", { place: addr }));
    },
    (err) => {
      const reason = err.code === err.PERMISSION_DENIED ? t("Bạn chưa cho phép trang này lấy vị trí.") : t("Không lấy được vị trí.");
      setStartStatus("warn", `${reason} ${t("Hãy nhập địa chỉ hoặc chọn trên bản đồ.")}`);
    },
    { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 }
  );
}

/* ================= MAP SETUP & PARALLEL OFFSET MULTI-COLOR LEGS ================= */
function initMap() {
  state.map = L.map("hanoi-map", { zoomControl: true }).setView([21.0313, 105.849], 13);
  setMapTiles(darkTheme.matches);
  state.poiLayer = L.layerGroup().addTo(state.map);
  state.baselineLayer = L.layerGroup().addTo(state.map);
  state.routeLayer = L.layerGroup().addTo(state.map);

  new ResizeObserver(() => state.map.invalidateSize({ pan: false })).observe(document.getElementById("hanoi-map"));

  // Map click handler for picking start location
  state.map.on("zoomend", placeLaneLines);
  state.map.on("click", async (e) => {
    if (!state.pickingMapStart) return;
    setPickingStart(false);
    const { lat, lng } = e.latlng;
    const addr = await reverseGeocode(lat, lng);
    updateStartCoordinates(lat, lng, addr, true);
    setStartStatus("ok", t("Đi từ: {place}", { place: addr }));
  });
}

function setMapTiles(dark) {
  state.darkTiles = dark;
  if (state.tileLayer) {
    state.map.removeLayer(state.tileLayer);
  }
  // Both styles use OpenStreetMap tiles (no API key); the dark one is a CSS filter on the tiles
  state.tileLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: `&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, ${t("tuyến đường:")} <a href="https://project-osrm.org/">OSRM</a>, <a href="https://valhalla.github.io/valhalla/">Valhalla</a>, <a href="https://brouter.de/">BRouter</a>, <a href="https://routing.openstreetmap.de/about.html">FOSSGIS</a>`,
    maxZoom: 19,
    className: dark ? "map-tiles-dark" : "",
  }).addTo(state.map);
}

function placePopup(p) {
  const days = daysNote(p);
  return `
    <p class="place-name">${escapeHtml(placeName(p))}</p>
    <p class="hint">${escapeHtml(categoryOf(p).label)}, ${escapeHtml(t(p.ward))}</p>
    <p class="num"><b>${fmtOpen(p)}</b>${days ? ` (${days})` : ""}, ${fmtCost(p)}</p>
    <p>${escapeHtml(placeText(p))}</p>
    <div class="actions">
      <a href="${directionsUrl([[p.lat, p.lon]])}" target="_blank" rel="noopener" class="link">${t("Chỉ đường")}</a>
      <button type="button" data-add-stop="${escapeHtml(p.id)}" class="link">${t("Thêm vào lịch trình")}</button>
      <button type="button" data-report-poi="${escapeHtml(p.id)}" class="link">${t("Báo sai")}</button>
    </div>`;
}

function renderAllPoisOnMap() {
  if (!state.poiLayer) return;
  state.poiLayer.clearLayers();
  state.poiMarkers = {};
  state.pois.forEach((p) => {
    state.poiMarkers[p.id] = L.circleMarker([p.lat, p.lon], {
      radius: p.suggest === false ? 3.5 : p.source.startsWith("curated") ? 6 : 4.5,
      fillColor: categoryOf(p).color,
      color: "#fff",
      weight: 1.2,
      fillOpacity: 0.9,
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
    state.map.closePopup(); // one that is already open would not be moved into view again
    state.map.setView(marker.getLatLng(), 16, { animate: false });
    marker.openPopup();
  }, 200); // the map has no size while its tab is hidden
}

const EARTH_M_PER_DEG = 111320;

/* Metres between two [lat, lon] points (flat approximation, fine within a city) */
function metresBetween([lat1, lon1], [lat2, lon2]) {
  const kx = EARTH_M_PER_DEG * Math.cos((lat1 * Math.PI) / 180);
  return Math.hypot((lat2 - lat1) * EARTH_M_PER_DEG, (lon2 - lon1) * kx);
}

/* Free public routers, run by volunteers: they block visitors who ask too much, so ask as little as
   possible. OSRM and Valhalla belong to the same operator (FOSSGIS) and tend to fail together;
   BRouter does not. `mode`: walk, motorbike or car. */
async function osrmPath(from, to, mode, signal) {
  const service = mode === "walk"
    ? "https://routing.openstreetmap.de/routed-foot/route/v1/foot"
    : "https://router.project-osrm.org/route/v1/driving";
  const resp = await fetch(`${service}/${from[1]},${from[0]};${to[1]},${to[0]}?overview=full&geometries=geojson`, { signal });
  return (await readJson(resp)).routes[0].geometry.coordinates.map(([lon, lat]) => [lat, lon]);
}

async function valhallaPath(from, to, mode, signal) {
  const query = {
    locations: [from, to].map(([lat, lon]) => ({ lat, lon })),
    costing: { walk: "pedestrian", motorbike: "motor_scooter", car: "auto" }[mode],
  };
  const resp = await fetch(`https://valhalla1.openstreetmap.de/route?json=${encodeURIComponent(JSON.stringify(query))}`, { signal });
  return decodePolyline((await readJson(resp)).trip.legs[0].shape);
}

async function brouterPath(from, to, mode, signal) {
  const profile = { walk: "hiking-mountain", motorbike: "moped", car: "car-fast" }[mode];
  const points = [from, to].map(([lat, lon]) => `${lon},${lat}`).join("%7C");
  const resp = await fetch(`https://brouter.de/brouter?lonlats=${points}&profile=${profile}&alternativeidx=0&format=geojson`, { signal });
  return (await readJson(resp)).features[0].geometry.coordinates.map(([lon, lat]) => [lat, lon]);
}

/* Encoded polyline with 6 decimals -> [[lat, lon], ...] */
function decodePolyline(text) {
  const values = [];
  let value = 0;
  let shift = 0;
  for (const char of text) {
    const bits = char.charCodeAt(0) - 63;
    value |= (bits & 31) << shift;
    shift += 5;
    if (bits >= 32) continue;
    values.push(value & 1 ? ~(value >> 1) : value >> 1);
    value = shift = 0;
  }
  const points = [];
  let lat = 0;
  let lon = 0;
  for (let i = 0; i < values.length; i += 2) {
    lat += values[i];
    lon += values[i + 1];
    points.push([lat / 1e6, lon / 1e6]);
  }
  return points;
}

const ROUTERS = [osrmPath, brouterPath, valhallaPath].map((ask) => ({ ask, restUntil: 0 }));
const NEXT_ROUTER_MS = 1500; // no answer yet: ask the next router too, the first answer wins
const ROUTER_TIMEOUT_MS = 6000;
const ROUTER_REST_MS = 10 * 60000; // a router that did not answer is left alone for a while

/* Street geometry between two points, or null when no router answers. Each router is asked once at most. */
async function requestStreetPath(from, to, mode) {
  const attempts = [];
  const firstAnswer = () => Promise.any(attempts.map((a) => a.answer)).catch(() => null); // null: all failed so far
  let path = null;
  for (const router of ROUTERS) {
    if (router.restUntil > Date.now()) continue;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), ROUTER_TIMEOUT_MS);
    const attempt = { router, controller, settled: false };
    attempt.answer = router
      .ask(from, to, mode, controller.signal)
      .then((points) => {
        if (points.length < 2) throw new Error("No route");
        return points;
      })
      .finally(() => {
        attempt.settled = true;
        clearTimeout(timer);
      });
    attempt.answer.catch((err) => {
      if (err.name === "AbortError" || err instanceof TypeError) router.restUntil = Date.now() + ROUTER_REST_MS; // not reached
    });
    attempts.push(attempt);
    path = await Promise.race([firstAnswer(), new Promise((resolve) => setTimeout(resolve, NEXT_ROUTER_MS))]);
    if (path) break;
  }
  path = path || (await firstAnswer());
  attempts.filter((a) => !a.settled).forEach((a) => a.controller.abort()); // slower than another one: rests as well
  return path;
}

/* Two requests at a time, whatever the number of legs */
let streetSlots = 2;
const streetQueue = [];
async function withStreetSlot(task) {
  if (streetSlots > 0) streetSlots -= 1;
  else await new Promise((resolve) => streetQueue.push(resolve));
  try {
    return await task();
  } finally {
    if (streetQueue.length) streetQueue.shift()();
    else streetSlots += 1;
  }
}

/* Routes already loaded, also from earlier visits: drawing them again asks nobody */
const STREET_CACHE_KEY = "streetPaths";
const STREET_CACHE_SIZE = 80;
const streetPaths = new Map();
try {
  JSON.parse(localStorage.getItem(STREET_CACHE_KEY) || "[]").forEach(([key, path]) => streetPaths.set(key, Promise.resolve(path)));
} catch {
  // Storage is blocked or damaged: start without it
}

async function saveStreetPaths() {
  const loaded = await Promise.all([...streetPaths].slice(-STREET_CACHE_SIZE).map(async ([key, path]) => [key, await path]));
  try {
    localStorage.setItem(STREET_CACHE_KEY, JSON.stringify(loaded.filter(([, path]) => path)));
  } catch {
    // Storage is blocked or full: the routes stay available until the page closes
  }
}

function fetchStreetPath(from, to, mode) {
  const key = [mode, ...from, ...to].join();
  if (!streetPaths.has(key)) {
    streetPaths.set(key, withStreetSlot(() => requestStreetPath(from, to, mode)).then((path) => {
      if (!path) {
        streetPaths.delete(key);
        return null;
      }
      return path.map((point) => point.map((v) => Math.round(v * 1e5) / 1e5)); // about 1 m
    }));
  }
  return streetPaths.get(key);
}

const WALK_LEG_M = 300; // nobody takes a motorbike or car for less
const WALK_GAP_M = 25; // a street ending further away than this needs a walking path to the place

/**
 * One leg as `ride` (solid line) plus `walks` (dotted lines). Routers only return points on the
 * street network, and the one for cars knows no pedestrian streets such as Tống Duy Tân: it stops
 * at the nearest road for cars. The rest of the way is therefore added on foot, up to the place.
 * Without a route both are empty: a straight line is not a way to walk, so it must not look like one.
 */
async function fetchLeg(from, to, transportMode) {
  const onFoot = transportMode === "walk" || metresBetween(from, to) < WALK_LEG_M;
  const ride = await fetchStreetPath(from, to, onFoot ? "walk" : transportMode);
  if (!ride) return { ride: null, walks: [] };

  const walk = async (a, b) => {
    const gap = metresBetween(a, b);
    if (gap < 3) return null;
    const path = !onFoot && gap > WALK_GAP_M ? await fetchStreetPath(a, b, "walk") : null;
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

const routesMissingHtml = () => `
  <div class="note note-warn w-full">
    <span>${t("Chưa tải được đường đi của mọi chặng. Đường gạch xám mảnh chỉ nối hai điểm, không phải đường để đi.")}</span>
    <button type="button" data-retry="routes" class="btn btn-secondary btn-small">${t("Thử lại")}</button>
  </div>`;

/* A leg whose streets could not be loaded: thin, so that it does not look like a way to go */
function drawMissingLeg(from, to, layer) {
  return L.polyline([from, to], { color: "var(--cat-daytime)", weight: 2, dashArray: "2, 9" }).addTo(layer);
}

/* The route it is compared with: grey dashes along the streets, a dot with a name at each stop.
   Resolves to whether every leg was found. */
async function drawBaseline(start, stops, mode, runId) {
  const points = [[start.lat, start.lon], ...stops.map((s) => [s.poi.lat, s.poi.lon])];
  stops.forEach((s, idx) => {
    L.circleMarker(points[idx + 1], { radius: 8, color: "#fff", weight: 2, fillColor: "var(--cat-daytime)", fillOpacity: 1 })
      .bindTooltip(escapeHtml(t("Tuyến chưa tối ưu, điểm {n}: {name}", { n: idx + 1, name: placeName(s.poi) })))
      .addTo(state.baselineLayer);
  });
  const legs = await Promise.all(stops.map((_s, idx) => fetchLeg(points[idx], points[idx + 1], mode)));
  if (runId !== state.renderRunId) return true; // the map shows another route by now
  legs.forEach((leg, idx) => {
    const lines = leg.ride
      ? [leg.ride, ...leg.walks].map((path) => L.polyline(path, { color: "var(--cat-daytime)", weight: 4, dashArray: "7, 8" }).addTo(state.baselineLayer))
      : [drawMissingLeg(points[idx], points[idx + 1], state.baselineLayer)];
    lines.forEach((line) => line.bringToBack()); // the itinerary stays on top where they share a street
  });
  return legs.every((leg) => leg.ride);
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
      html: `<div class="route-marker" title="${t("Kéo thả để đổi điểm xuất phát")}">S</div>`,
      iconSize: [34, 34],
      iconAnchor: [17, 17],
    }),
  })
    .bindPopup(`<b>${t("Điểm xuất phát")}</b><br/>${t("Kéo điểm S để đổi chỗ xuất phát")}`)
    .addTo(state.routeLayer);

  state.startMarker.on("dragend", async (ev) => {
    const pos = ev.target.getLatLng();
    const addr = await reverseGeocode(pos.lat, pos.lng);
    updateStartCoordinates(pos.lat, pos.lng, addr, true);
    setStartStatus("ok", t("Đi từ: {place}", { place: addr }));
  });

  const showBaseline = state.showBaselineRoute && baseStops.length > 0;
  const baselineDrawn = showBaseline ? drawBaseline(start, baseStops, transportMode, runId) : Promise.resolve(true);

  const legendEl = document.getElementById("leg-color-legend");
  if (optStops.length === 0) {
    legendEl.innerHTML = "";
    return;
  }

  const waypoints = [
    { lat: start.lat, lon: start.lon, label: t("Xuất phát (S)") },
    ...optStops.map((s) => ({
      lat: s.poi.lat,
      lon: s.poi.lon,
      label: `#${s.order} ${placeName(s.poi)}`,
      stop: s,
    })),
  ];

  legendEl.innerHTML = `<span class="hint">${t("Đang vẽ đường đi...")}</span>`;

  // Numbered markers have the colour of the leg that leads to them; they do not wait for the streets
  optStops.forEach((s, idx) => {
    const p = s.poi;
    L.marker([p.lat, p.lon], {
      icon: L.divIcon({
        className: "",
        html: `<div class="route-marker" style="--leg:${legColor(idx)}">${s.order}</div>`,
        iconSize: [32, 32],
        iconAnchor: [16, 16],
      }),
    })
      .bindPopup(`<p class="num"><b>${t("Điểm {n}", { n: s.order })}: ${shortTime(s.start_time)} – ${shortTime(s.departure_time)}</b></p>${placePopup(p)}`)
      .addTo(state.routeLayer);
  });

  const allBoundsCoords = [...waypoints, ...(showBaseline ? baseStops.map((s) => s.poi) : [])].map((w) => [w.lat, w.lon]);
  state.map.fitBounds(L.latLngBounds(allBoundsCoords).pad(0.1));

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
    const stop = optStops[idx];
    const legName = `${idx === 0 ? "S" : idx} → ${stop.order}`;
    const legInfo = `${fmtNum(stop.distance_from_prev_km)} km, ${t("{n} phút", { n: Math.round(stop.travel_from_prev_min) })}`;

    // Every line has a white casing underneath so that neighbouring colours stand out
    const draw = (coords, style = {}) =>
      [
        { color: "#fff", weight: 8, opacity: 0.95 },
        { color: legColor(idx), weight: 5, opacity: 1 },
      ].map((base) => L.polyline(coords, { lineCap: "round", lineJoin: "round", ...base, ...style }).addTo(state.routeLayer));

    leg.walks.forEach((path) => draw(path, { dashArray: "1, 9" }));
    const rideLines = lanes[idx] ? draw(laneLatLngs(lanes[idx])) : null;
    if (rideLines) state.laneLines.push({ leg: lanes[idx], lines: rideLines });
    const legLine = rideLines
      ? rideLines[1]
      : drawMissingLeg([waypoints[idx].lat, waypoints[idx].lon], [waypoints[idx + 1].lat, waypoints[idx + 1].lon], state.routeLayer);

    legLine.bindTooltip(`<b>${t("Chặng {leg}", { leg: legName })}</b>: ${legInfo}`, { sticky: true });
    legendItemsHtml.push(`<span><i style="--leg:${legColor(idx)}"></i><b>${legName}</b> ${legInfo}</span>`);
  });

  const walksApart = legs.some((leg) => leg.ride && leg.walks.some((path) => metresBetween(path[0], path[path.length - 1]) > WALK_GAP_M));
  if (walksApart) legendItemsHtml.push(`<span class="hint">${t("Nét chấm: đoạn đi bộ")}</span>`);
  if (showBaseline) {
    legendItemsHtml.push(`<span><i class="dashed"></i><b>${t("Tuyến chưa tối ưu")}</b> ${fmtNum(result.baseline.summary.total_distance_km)} km</span>`);
  }
  const allFound = legs.every((leg) => leg.ride);
  if (!allFound) legendItemsHtml.push(routesMissingHtml());
  legendEl.innerHTML = legendItemsHtml.join("");
  const baselineFound = await baselineDrawn;
  saveStreetPaths();
  if (!baselineFound && allFound && runId === state.renderRunId) legendEl.insertAdjacentHTML("beforeend", routesMissingHtml());
}

/* ================= OPTIMIZATION & RECOMMENDATIONS ================= */
function collectPlannerPayload() {
  const lat = Number(document.getElementById("input-start-lat").value) || 21.0313;
  const lon = Number(document.getElementById("input-start-lon").value) || 105.8520;
  const selectedCats = [...document.querySelectorAll('#category-chips [aria-pressed="true"]')].map(
    (btn) => btn.dataset.cat
  );
  return {
    query_text: sourceText(document.getElementById("input-query").value.trim()) || "du lịch đêm Hà Nội",
    date: chosenDate(),
    start_hour: Number(document.getElementById("input-start").value),
    end_hour: Number(document.getElementById("input-end").value),
    budget_vnd: Number(document.getElementById("input-budget").value),
    max_stops: Number(document.getElementById("input-stops").value),
    transport_mode: document.getElementById("input-transport").value,
    weather: chosenWeather(),
    companion: document.getElementById("input-companion").value,
    preferred_district: document.getElementById("input-district").value,
    preferred_categories: selectedCats, // empty: the server goes by what the visitor wrote
    start_lat: lat,
    start_lon: lon,
    only_night_economy: document.getElementById("input-night-only").checked,
  };
}

/* The form as text, to tell whether it changed. The forecast is left out: it changes by itself. */
function plannerInputs() {
  return JSON.stringify({ ...collectPlannerPayload(), weather: document.getElementById("input-weather").value });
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
  document.getElementById("stops-label").textContent = t("{n} điểm", { n: value("input-stops") });
  document.getElementById("date-label").textContent = capitalize(fmtDate(chosenDate()));
  renderWeatherNote();
  document.getElementById("more-summary").textContent =
    [label("input-transport"), label("input-companion").toLowerCase(), label("input-district")].join(", ");
  const stale = Boolean(state.plannedInputs) && state.plannedInputs !== plannerInputs();
  document.getElementById("stale-notice").classList.toggle("hidden", !stale);
}

/* Plan from the form, or with the inputs of `base` when only the stops change.
   stopIds: the stops the visitor chose. fresh: `base` starts a new itinerary (a link, a saved one).
   Resolves to whether the itinerary is on screen. */
async function runOptimization({ scroll = false, base = null, stopIds = null, keepOrder = false, fresh = !base } = {}) {
  const btn = document.getElementById("btn-optimize");
  document.getElementById("input-date").value = chosenDate();
  refreshPlannerUi();
  const { stop_ids: _ids, keep_order: _order, ...payload } = base || collectPlannerPayload();
  const inputs = fresh || !state.plannedInputs ? plannerInputs() : state.plannedInputs;
  const startLabel = fresh || !state.planStartLabel ? state.startLabel : state.planStartLabel;
  if (!base && location.hash) history.replaceState(null, "", location.pathname + location.search); // no longer the shared plan
  const runId = ++state.optimizeRunId;
  const results = document.getElementById("itinerary-results");
  setButton(btn, "fa-spinner fa-spin", t("Đang lập lịch trình..."), true);
  results.setAttribute("aria-busy", "true");
  if (state.lastOptimize) document.getElementById("timeline-container").classList.add("is-loading");
  else {
    document.getElementById("timeline-container").innerHTML = skeletonHtml(3, 130);
    document.getElementById("top-recs-mini").innerHTML = skeletonHtml(4, 44);
  }

  try {
    const [plan, recs] = await Promise.all([
      postJson("/api/optimize-itinerary", stopIds ? { ...payload, stop_ids: stopIds, keep_order: keepOrder } : payload),
      postJson("/api/recommend", { ...payload, top_k: 12, enforce_open_window: true }),
    ]);
    if (runId !== state.optimizeRunId) return false; // superseded by a newer request

    if (fresh) state.undoPlans = [];
    else if (state.lastOptimize) state.undoPlans.push(planOnScreen());
    showPlan({ plan, payload, custom: Boolean(stopIds), inputs, startLabel, recs: recs.recommendations || [] });
    if (plan.missing_ids?.length) showToast(t("{n} điểm dừng không còn trong dữ liệu nên đã bỏ qua.", { n: plan.missing_ids.length }), true);
    if (scroll) results.scrollIntoView({ behavior: "smooth", block: "start" });
    return true;
  } catch (err) {
    console.error(err);
    if (runId !== state.optimizeRunId) return false;
    showToast(t("Chưa lập được lịch trình: {error}", { error: describeError(err) }), true);
    if (!state.lastOptimize) {
      document.getElementById("top-recs-mini").innerHTML = "";
      document.getElementById("timeline-container").innerHTML = messageHtml({
        icon: "fa-plug-circle-xmark",
        title: t("Chưa lập được lịch trình"),
        text: describeError(err),
        action: retryButton("plan"),
      });
    }
    return false;
  } finally {
    if (runId === state.optimizeRunId) {
      setButton(btn, "fa-route", t("Lập lịch trình"));
      results.removeAttribute("aria-busy");
      document.getElementById("timeline-container").classList.remove("is-loading");
    }
  }
}

const planOnScreen = () => ({
  plan: state.lastOptimize,
  payload: state.planPayload,
  custom: state.planIsCustom,
  inputs: state.plannedInputs,
  startLabel: state.planStartLabel,
  recs: state.planRecs,
});

function showPlan({ plan, payload, custom, inputs, startLabel, recs }) {
  Object.assign(state, {
    lastOptimize: plan,
    planPayload: payload,
    planIsCustom: custom,
    plannedInputs: inputs,
    planStartLabel: startLabel,
    planRecs: recs,
  });
  renderTimeline(plan, payload);
  renderComparison(plan);
  const planned = new Set(plan.optimized.stops.map((s) => s.poi.id));
  renderMiniRecs(recs.filter((r) => !planned.has(r.poi.id)).slice(0, 5));
  document.getElementById("btn-undo-plan").classList.toggle("hidden", !state.undoPlans.length);
  refreshPlannerUi();
  renderRoutesOnMap(plan, payload.transport_mode); // street geometry loads in the background
}

function undoPlan() {
  const previous = state.undoPlans.pop();
  if (!previous) return;
  state.optimizeRunId += 1; // a change still being worked out is dropped too
  setButton(document.getElementById("btn-optimize"), "fa-route", t("Lập lịch trình"));
  document.getElementById("itinerary-results").removeAttribute("aria-busy");
  document.getElementById("timeline-container").classList.remove("is-loading");
  showPlan(previous);
}

function itineraryText(data) {
  const s = data.optimized.summary;
  const lines = data.optimized.stops.map(
    (stop) => `${shortTime(stop.start_time)} – ${shortTime(stop.departure_time)}: ${placeName(stop.poi)}, ${stop.poi.address} (${fmtCost(stop.poi)})`
  );
  const title = t("Lịch trình tối Hà Nội, {day}, {start} – {end}, tổng {cost}", {
    day: fmtDate(state.planPayload.date),
    start: shortTime(s.start_time),
    end: shortTime(s.end_time),
    cost: fmtVnd(s.total_cost_vnd),
  });
  return [title, ...lines].join("\n");
}

async function copyItinerary() {
  if (!state.lastOptimize) return;
  try {
    await navigator.clipboard.writeText(itineraryText(state.lastOptimize));
    showToast(t("Đã sao chép lịch trình."));
  } catch {
    showToast(t("Trình duyệt không cho phép sao chép."), true);
  }
}

function renderTimeline(data, payload) {
  const stops = data.optimized.stops || [];
  const s = data.optimized.summary;
  document.getElementById("itinerary-span-badge").textContent = stops.length
    ? t("{day}, {start} – {end}, {n} điểm, {cost} mỗi người", {
        day: capitalize(fmtDate(payload.date)),
        start: shortTime(s.start_time),
        end: shortTime(s.end_time),
        n: s.stop_count,
        cost: fmtVnd(s.total_cost_vnd),
      })
    : t("Chưa có điểm nào");

  document.getElementById("itinerary-actions").classList.toggle("hidden", !stops.length);
  document.getElementById("btn-add-stop").classList.toggle("hidden", !stops.length || stops.length >= MAX_STOPS);

  const container = document.getElementById("timeline-container");
  if (!stops.length) {
    container.innerHTML = planNotesHtml(data, payload) + messageHtml({
      icon: "fa-moon",
      title: t("Không có nơi nào vừa mở cửa trong khung giờ này vừa hợp ngân sách"),
      text: t("Hãy thử kéo dài thời gian, tăng ngân sách hoặc bỏ chọn khu vực."),
    });
    return;
  }

  const start = [data.start_point.lat, data.start_point.lon];
  const points = stops.map((stop) => [stop.poi.lat, stop.poi.lon]);
  document.getElementById("link-full-route").href = directionsUrl(points, payload.transport_mode, start);

  const items = stops.map((stop, idx) => {
    const p = stop.poi;
    const id = escapeHtml(p.id);
    const from = idx === 0 ? start : points[idx - 1];
    const next = idx < stops.length - 1 ? `;--next:${legColor(idx + 1)}` : "";
    const reasons = (stop.reasons || []).map((r, i) => (i ? t(r).charAt(0).toLowerCase() + t(r).slice(1) : t(r))).join(", ");
    const travel = t("{km} km, khoảng {n} phút từ {place}", {
      km: fmtNum(stop.distance_from_prev_km),
      n: Math.round(stop.travel_from_prev_min),
      place: idx === 0 ? t("điểm xuất phát") : t("điểm {n}", { n: idx }),
    });
    const waits = stop.wait_min >= 1 && !stop.issues?.includes("long_wait");
    const hours = [t("Mở cửa: {hours}", { hours: fmtOpen(p) }), daysNote(p)].filter(Boolean).join(", ");
    return `
      <li class="stop" style="--leg:${legColor(idx)}${next}">
        <span class="stop-no num"><span class="sr-only">${t("Điểm")} </span>${stop.order}</span>
        <p class="stop-travel">
          ${travel}${waits ? `, <b class="text-warn">${t("chờ mở cửa {n} phút", { n: Math.round(stop.wait_min) })}</b>` : ""}
        </p>
        <p class="stop-time">${shortTime(stop.start_time)} – ${shortTime(stop.departure_time)}</p>
        <h3>${escapeHtml(placeName(p))}</h3>
        <p class="hint">${escapeHtml(categoryOf(p).label)}, ${escapeHtml(p.address)}</p>
        ${stopIssuesHtml(stop)}
        <p class="stop-text">${escapeHtml(placeText(p))}</p>
        <p class="facts num"><b>${fmtCost(p)}</b><span>${t("Hợp {n}%", { n: Math.round(stop.match_percent) })}</span></p>
        <p class="hint num">${escapeHtml(hours)}.${hoursNote(p) ? ` ${escapeHtml(hoursNote(p))}` : ""}</p>
        ${reasons ? `<p class="hint">${escapeHtml(reasons)}.</p>` : ""}
        <div class="actions">
          <a href="${directionsUrl([points[idx]], payload.transport_mode, from)}" target="_blank" rel="noopener" class="link"><i class="fa-solid fa-diamond-turn-right" aria-hidden="true"></i>${t("Chỉ đường")}</a>
          <button type="button" data-show-poi="${id}" class="link"><i class="fa-solid fa-location-dot" aria-hidden="true"></i>${t("Xem trên bản đồ")}</button>
          <button type="button" data-swap-stop="${id}" class="link"><i class="fa-solid fa-arrows-rotate" aria-hidden="true"></i>${t("Đổi nơi khác")}</button>
          ${stops.length > 1 ? `<button type="button" data-remove-stop="${id}" class="link"><i class="fa-solid fa-xmark" aria-hidden="true"></i>${t("Bỏ")}</button>` : ""}
          <button type="button" data-report-poi="${id}" class="link"><i class="fa-regular fa-flag" aria-hidden="true"></i>${t("Báo sai")}</button>
        </div>
      </li>`;
  });
  container.innerHTML = `${planNotesHtml(data, payload)}<ol class="stops">${items.join("")}</ol>`;
}

function renderComparison(data) {
  const c = data.comparison;
  const opt = data.optimized.summary;
  const base = data.baseline.summary;
  const hasPlan = opt.stop_count > 0;

  document.getElementById("comparison-summary").textContent = !hasPlan
    ? t("Chưa có lịch trình để so sánh.")
    : [
        c.distance_saved_km >= 0
          ? t("Đi ít hơn {km} km ({pct}%)", { km: fmtNum(c.distance_saved_km), pct: fmtNum(c.distance_saved_pct) })
          : t("Đi xa hơn {km} km", { km: fmtNum(-c.distance_saved_km) }),
        t(c.ai_match_gain_pct >= 0 ? "hợp sở thích hơn {n} điểm phần trăm." : "hợp sở thích kém {n} điểm phần trăm.", { n: fmtNum(Math.abs(c.ai_match_gain_pct)) }),
      ].join(", ");

  // better: +1 when more is better, -1 when less is better, 0 when neither
  const rows = [
    [t("Tổng quãng đường"), base.total_distance_km, opt.total_distance_km, " km", -1],
    [t("Thời gian di chuyển"), base.total_travel_min, opt.total_travel_min, ` ${t("phút")}`, -1],
    [t("Hợp sở thích"), base.avg_ai_match_pct, opt.avg_ai_match_pct, "%", 1],
    [t("Mức hoạt động buổi tối"), base.night_coverage_pct, opt.night_coverage_pct, "%", 1],
    [t("Đa dạng loại hình"), base.category_diversity, opt.category_diversity, ` ${t("nhóm")}`, 1],
    [t("Chi phí mỗi người"), base.total_cost_vnd, opt.total_cost_vnd, uiLang === "en" ? " VND" : "đ", 0],
  ];
  document.getElementById("comparison-table-body").innerHTML = rows
    .map(([name, before, after, unit, better]) => {
      const diff = Math.round((after - before) * 100) / 100;
      const good = better !== 0 && diff * better > 0;
      return `
        <tr>
          <td>${name}</td>
          <td class="right">${fmtNum(before)}${unit}</td>
          <td class="right font-bold">${fmtNum(after)}${unit}</td>
          <td class="right ${good ? "text-ok font-semibold" : "text-muted"}">${diff > 0 ? "+" : diff < 0 ? "−" : ""}${fmtNum(Math.abs(diff))}${unit}</td>
        </tr>`;
    })
    .join("");
}

function renderMiniRecs(recs) {
  document.getElementById("top-recs-mini").innerHTML = recs.length
    ? recs
        .map(({ poi: p, match_percent }) => `
          <li class="pick-row"><button type="button" data-show-poi="${escapeHtml(p.id)}" class="pick" title="${t("Xem trên bản đồ")}">
            <span>
              <b class="block">${escapeHtml(placeName(p))}</b>
              <span class="hint num">${escapeHtml(t(p.ward))}, ${fmtOpen(p)}, ${fmtCost(p)}</span>
            </span>
            <span class="small num whitespace-nowrap font-semibold">${t("Hợp {n}%", { n: Math.round(match_percent) })}</span>
          </button>
          <button type="button" data-add-stop="${escapeHtml(p.id)}" class="btn btn-quiet btn-icon" aria-label="${escapeHtml(t("Thêm “{name}” vào lịch trình", { name: placeName(p) }))}" title="${t("Thêm vào lịch trình")}"><i class="fa-solid fa-plus" aria-hidden="true"></i></button></li>`)
        .join("")
    : `<li>${messageHtml({ icon: "fa-compass", title: t("Không còn nơi nào khác hợp với lựa chọn này") })}</li>`;
}

/* ================= POI EXPLORER & ADMIN CRUD ================= */
async function loadPois() {
  const q = document.getElementById("poi-search").value.trim();
  const cat = document.querySelector('input[name="poi-cat"]:checked').value;
  const dist = document.getElementById("poi-filter-dist").value;
  const night = document.getElementById("poi-filter-night").checked;

  const params = new URLSearchParams({ limit: "5000" });
  if (q) params.set("q", q);
  if (cat !== "all") params.set("category", cat);
  if (dist !== "all") params.set("district", dist);
  if (night) params.set("night_only", "true");

  document.getElementById("btn-clear-filters").classList.toggle("hidden", params.size === 1); // only "limit"

  const table = document.getElementById("poi-table");
  table.classList.add("is-loading");
  const requestId = ++state.poiRequestId;
  let data;
  try {
    data = await readJson(await fetch(`/api/pois?${params.toString()}`));
  } catch (err) {
    if (requestId === state.poiRequestId) {
      renderPoiRows([], 0);
      document.getElementById("poi-count-label").textContent = "";
      document.getElementById("poi-message").innerHTML = messageHtml({
        icon: "fa-plug-circle-xmark",
        title: t("Không tải được danh sách"),
        text: describeError(err),
        action: retryButton("pois"),
      });
    }
    return;
  }
  if (requestId !== state.poiRequestId) return; // a newer search is on its way

  renderPoiRows(data.items, data.total);
}

/* Every place, for the map, the start address search and place names */
async function loadAllPois() {
  try {
    state.pois = (await readJson(await fetch("/api/pois?limit=5000"))).items;
    renderWardOptions();
    renderAllPoisOnMap();
  } catch (err) {
    showToast(t("Không tải được địa điểm lên bản đồ: {error}", { error: describeError(err) }), true);
  }
}

/* The wards that have places, in every area selector */
function renderWardOptions() {
  const wards = [...new Set(state.pois.map((p) => p.ward).filter(Boolean))].sort((a, b) => a.localeCompare(b, "vi"));
  document.querySelectorAll("optgroup[data-wards]").forEach((group) => {
    const select = group.closest("select");
    const chosen = select.value;
    group.innerHTML = wards.map((w) => `<option value="${escapeHtml(w)}">${escapeHtml(t(w))}</option>`).join("");
    select.value = chosen;
    if (select.selectedIndex < 0) select.value = "all";
  });
}

const POIS_PER_PAGE = 24;

function renderPoiRows(items, total) {
  state.shownPois = items;
  state.shownPoiCount = 0;
  const table = document.getElementById("poi-table");
  table.classList.remove("is-loading");
  table.classList.toggle("hidden", !items.length);
  document.getElementById("poi-count-label").textContent = t("{n} địa điểm", { n: total });
  document.getElementById("poi-grid").innerHTML = "";
  document.getElementById("poi-message").innerHTML = items.length
    ? ""
    : messageHtml({
        icon: "fa-magnifying-glass",
        title: t("Không tìm thấy địa điểm phù hợp"),
        text: t("Hãy thử từ khóa ngắn hơn hoặc bỏ bớt bộ lọc."),
        action: `<button type="button" data-clear-filters class="btn btn-secondary">${t("Xóa bộ lọc")}</button>`,
      });
  showMorePois();
}

function showMorePois() {
  const next = state.shownPois.slice(state.shownPoiCount, state.shownPoiCount + POIS_PER_PAGE);
  state.shownPoiCount += next.length;
  const left = state.shownPois.length - state.shownPoiCount;
  document.getElementById("poi-grid").insertAdjacentHTML("beforeend", next.map(poiRow).join(""));
  const more = document.getElementById("btn-more-pois");
  more.classList.toggle("hidden", left <= 0);
  more.textContent = t("Xem thêm {n} địa điểm", { n: Math.min(left, POIS_PER_PAGE) });
}

function clearPoiFilters() {
  document.getElementById("poi-filters").reset();
  loadPois();
}

function poiRow(p) {
  const meta = categoryOf(p);
  const id = escapeHtml(p.id);
  const days = daysNote(p);
  const rating = p.rating ? `<span class="hint whitespace-nowrap"><i class="fa-solid fa-star" aria-hidden="true"></i> <span class="sr-only">${t("Điểm đánh giá")} </span>${fmtNum(p.rating)}</span>` : "";
  return `
    <tr>
      <td>
        <h3 class="place-name">${escapeHtml(placeName(p))} ${rating}</h3>
        <p class="hint">${escapeHtml(p.address)}</p>
        <p class="place-text">${escapeHtml(placeText(p))}</p>
      </td>
      <td class="cell-type"><span class="inline-flex items-center gap-2"><i class="dot" style="--dot:${meta.color}"></i>${escapeHtml(meta.label)}</span></td>
      <td class="num cell-hours"><span class="nowrap">${fmtOpen(p)}</span>${days ? `<span class="hint block">${capitalize(days)}</span>` : ""}</td>
      <td class="num nowrap right font-bold">${fmtCost(p)}</td>
      <td>
        <div class="actions">
          <button type="button" data-show-poi="${id}" class="link">${t("Xem trên bản đồ")}</button>
          <button type="button" data-add-stop="${id}" class="link">${t("Thêm vào lịch trình")}</button>
          <a href="${directionsUrl([[p.lat, p.lon]])}" target="_blank" rel="noopener" class="link">${t("Chỉ đường")}</a>
          <button type="button" data-report-poi="${id}" class="link">${t("Báo sai")}</button>
          ${p.source === "admin_created" ? `<button type="button" data-delete-poi="${id}" class="link link-danger">${t("Xóa")}</button>` : ""}
        </div>
      </td>
    </tr>`;
}

/* Every list of place types comes from CAT_META */
function renderCategoryControls() {
  const pressed = new Set([...document.querySelectorAll('#category-chips [aria-pressed="true"]')].map((el) => el.dataset.cat));
  const shown = document.querySelector('input[name="poi-cat"]:checked')?.value || "all";
  const entries = Object.entries(CAT_META).map(([key, meta]) => [key, `<i class="dot" style="--dot:${meta.color}"></i>${t(meta.label)}`]);
  document.getElementById("category-chips").innerHTML = entries
    .filter(([key]) => key !== "daytime_heritage") // closed in the evening
    .map(([key, label]) => `<button type="button" class="chip" data-cat="${key}" aria-pressed="${pressed.has(key)}">${label}</button>`)
    .join("");
  document.getElementById("poi-filter-cat").innerHTML = [["all", t("Mọi loại")], ...entries]
    .map(([key, label]) => `<label class="chip"><input type="radio" name="poi-cat" value="${key}" ${key === shown ? "checked" : ""} />${label}</label>`)
    .join("");
  document.getElementById("map-key-list").innerHTML = entries.map(([, label]) => `<li>${label}</li>`).join("");
}

async function deletePoi(poiId) {
  const place = state.pois.find((p) => p.id === poiId);
  const name = place ? placeName(place) : t("địa điểm này");
  if (!(await confirmDeletion(name))) return;
  try {
    const resp = await adminFetch(`/api/pois/${encodeURIComponent(poiId)}`, { method: "DELETE" });
    if (!resp) return;
    await readJson(resp);
  } catch (err) {
    showToast(t("Chưa xóa được: {error}", { error: describeError(err) }), true);
    return;
  }
  showToast(t("Đã xóa “{name}”.", { name }));
  await refreshAfterPoiChange();
  if (document.getElementById("modal-reports").open) await openReports();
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
      addPoiMarker = addPoiMarker || L.circleMarker(latlng, { radius: 9, color: "#fff", weight: 2, fillColor: "var(--leg-2)", fillOpacity: 1 });
      addPoiMarker.setLatLng(latlng).addTo(addPoiMap);
      form.elements.lat.value = latlng.lat.toFixed(6);
      form.elements.lon.value = latlng.lng.toFixed(6);
      document.getElementById("add-poi-position").textContent = t("Đã chọn, bấm chỗ khác để đổi");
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
    showError(t("Hãy bấm vào bản đồ để chọn vị trí."));
    return;
  }
  let hours;
  try {
    hours = readHours(form);
  } catch (err) {
    showError(err.message);
    return;
  }
  const payload = {
    name: fd.get("name"),
    name_en: fd.get("name_en").trim() || fd.get("name"),
    category: fd.get("category"),
    address: fd.get("address").trim(), // the server adds the ward
    lat: Number(fd.get("lat")),
    lon: Number(fd.get("lon")),
    ...hours,
    avg_cost_vnd: Number(fd.get("avg_cost_vnd")),
    duration_min: Number(fd.get("duration_min")),
    description_vi: fd.get("description_vi"),
    description_en: fd.get("description_vi"),
    is_night_economy: fd.get("is_night_economy") === "on",
    indoor: fd.get("indoor") === "on",
    tags: [fd.get("category"), CAT_META[fd.get("category")].label.toLowerCase()],
  };
  const submitBtn = form.querySelector('button[type="submit"]');
  setButton(submitBtn, "fa-spinner fa-spin", t("Đang lưu..."), true);
  try {
    const resp = await adminFetch("/api/pois", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp) return;
    await readJson(resp);
  } catch (err) {
    showError(t("Chưa lưu được: {error}", { error: describeError(err) }));
    return;
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = t("Lưu địa điểm");
  }
  closeModal(document.getElementById("modal-add-poi"));
  form.reset();
  form.elements.lat.value = form.elements.lon.value = ""; // reset() does not clear hidden inputs
  addPoiMarker?.remove();
  document.getElementById("add-poi-position").textContent = t("Bấm vào bản đồ để chọn");
  showToast(t("Đã thêm “{name}”.", { name: payload.name }));
  await refreshAfterPoiChange();
}

/* ================= VOICE CHAT ASSISTANT (SPEECH-TO-TEXT & TEXT-TO-SPEECH) ================= */
let voiceStatusTimer;
function showVoiceStatus(message, hideAfterMs = 0) {
  const bar = document.getElementById("voice-status-bar");
  clearTimeout(voiceStatusTimer);
  document.getElementById("voice-status-text").textContent = message;
  bar.classList.remove("hidden");
  if (hideAfterMs) voiceStatusTimer = setTimeout(hideVoiceStatus, hideAfterMs);
}

function hideVoiceStatus() {
  clearTimeout(voiceStatusTimer);
  document.getElementById("voice-status-bar").classList.add("hidden");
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
    showVoiceStatus(t("Trình duyệt không hỗ trợ đọc giọng nói."), 5000);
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
        ? t("Máy này chưa có giọng đọc tiếng Việt. Hãy mở trang bằng Microsoft Edge, hoặc cài giọng tiếng Việt trong Windows.")
        : t("Máy này chưa có giọng đọc tiếng Anh."),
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
          ? t("Trình duyệt chặn tự động đọc. Hãy bấm nút Nghe ở câu trả lời.")
          : t("Không đọc được câu trả lời ({error}).", { error: event.error }),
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
      showVoiceStatus(t("Trình duyệt này không nhận diện được giọng nói. Hãy dùng Chrome hoặc Edge."), 8000);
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
    showVoiceStatus(t("Đang nghe, bạn hãy nói câu hỏi..."));
  };

  rec.onresult = (event) => {
    let transcript = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      transcript += event.results[i][0].transcript;
    }
    document.getElementById("chat-input").value = transcript;
    showVoiceStatus(t("Đang nghe: “{text}”", { text: transcript }));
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
    showVoiceStatus(event.error in recognitionErrors ? t(recognitionErrors[event.error]) : t("Lỗi micro: {error}", { error: event.error }), 8000);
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
    <div class="msg-bot">
      <p>${t("Chào bạn! Bạn muốn ăn gì, uống gì hay đi đâu tối nay? Cứ kèm ngày, giờ, khu vực hoặc số tiền nếu có. Bạn có thể hỏi tiếp, ví dụ “còn chỗ nào rẻ hơn không?”.")}</p>
      <div class="flex flex-wrap gap-2 mt-3">
        ${[...new Set(CHAT_EXAMPLES.map((q) => t(q)))].map((q) => `<button type="button" data-chat-example class="chip chip-wrap">${escapeHtml(q)}</button>`).join("")}
      </div>
    </div>`;
}

/* `lang` is the language of the answer, which may differ from that of the page */
function chatPlaceCard(item, lang) {
  const p = item.poi;
  const say = (text) => t(text, {}, lang);
  const closed = p.closed_day ? say("Đóng cửa ngày bạn hỏi") : item.open_in_window === false ? say("Đóng cửa giờ bạn hỏi") : "";
  const days = daysNote(p, lang);
  return `
    <li>
      <p class="place-name">${escapeHtml(placeName(p, lang))}</p>
      <p class="hint">${escapeHtml(p.address)}</p>
      <p class="facts num mt-1"><span>${fmtOpen(p, lang)}${days ? ` (${days})` : ""}</span><b>${fmtCost(p, lang)}</b>${closed ? `<b class="text-warn">${closed}</b>` : ""}</p>
      <div class="actions">
        <button type="button" data-show-poi="${escapeHtml(p.id)}" class="link">${say("Xem trên bản đồ")}</button>
        <button type="button" data-add-stop="${escapeHtml(p.id)}" class="link">${say("Thêm vào lịch trình")}</button>
        <a href="${directionsUrl([[p.lat, p.lon]])}" target="_blank" rel="noopener" class="link">${say("Chỉ đường")}</a>
      </div>
    </li>`;
}

/* Fill the planner with what the assistant understood from the question */
function planFromChat(ctx) {
  const stops = 4;
  const limit = ctx.strict_max_cost_vnd;
  // A small amount is a price per place, a large one is for the whole evening
  const budget = limit === null ? ctx.budget_vnd : limit >= 200000 ? limit : limit * stops;
  fillPlanner({
    query: ctx.query_text.slice(0, 500),
    date: ctx.date || hanoiToday(),
    start: nearestOption("input-start", ctx.start_hour),
    end: nearestOption("input-end", ctx.end_hour),
    budget: Math.min(1500000, Math.max(50000, budget)),
    stops,
    transport: document.getElementById("input-transport").value,
    weather: ctx.weather === "rainy" ? "rainy" : "auto",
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
    <div class="msg-user">${escapeHtml(message)}</div>
    <div class="hint"><i class="fa-solid fa-spinner fa-spin mr-1.5" aria-hidden="true"></i>${t("Đang tìm...")}</div>
  `);
  const loading = box.lastElementChild;
  box.scrollTop = box.scrollHeight;

  try {
    if (message.trim().length < 2) throw new Error(t("Câu hỏi quá ngắn, hãy viết rõ hơn điều bạn muốn tìm."));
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
    const say = (text) => t(text, {}, lang);
    const places = data.retrieved_pois;
    state.chatHistory.push(
      { role: "user", content: message },
      { role: "assistant", content: data.reply, poi_ids: places.map((item) => item.poi.id) }
    );

    box.insertAdjacentHTML("beforeend", `
      <div class="msg-bot">
        <div>${simpleMarkdown(data.intro)}</div>
        ${places.length ? `<ul class="answers">${places.map((item) => chatPlaceCard(item, lang)).join("")}</ul>` : ""}
        <div class="flex flex-wrap gap-2 mt-3">
          ${places.length ? `<button type="button" data-chat-action="plan" class="btn btn-secondary btn-small"><i class="fa-solid fa-route" aria-hidden="true"></i>${say("Lập lịch trình từ câu hỏi này")}</button>` : ""}
          <button type="button" data-chat-action="speak" class="btn btn-quiet btn-small"><i class="fa-solid fa-volume-high" aria-hidden="true"></i>${say("Nghe")}</button>
          <button type="button" data-chat-action="stop" class="btn btn-quiet btn-small"><i class="fa-solid fa-stop" aria-hidden="true"></i>${say("Dừng đọc")}</button>
        </div>
      </div>
    `);
    const bubble = box.lastElementChild;
    const on = (action, handler) => bubble.querySelector(`[data-chat-action="${action}"]`)?.addEventListener("click", handler);
    on("speak", () => window.speakText(data.reply, lang));
    on("stop", window.stopSpeaking);
    on("plan", () => planFromChat(data.parsed_context));
    // Long answers: show the question and the beginning of the answer, not the end
    box.scrollTop = bubble.previousElementSibling.offsetTop - box.offsetTop - 12;

    if (spoken || document.getElementById("toggle-auto-tts").checked) window.speakText(data.reply, lang);
  } catch (err) {
    if (runId !== state.chatRunId) return;
    loading.remove();
    box.insertAdjacentHTML(
      "beforeend",
      `<div class="note note-bad" role="alert">${escapeHtml(t("Trợ lý chưa trả lời được: {error}", { error: describeError(err) }))}</div>`
    );
    box.scrollTop = box.scrollHeight;
  }
}

/* ================= ANALYTICS DASHBOARD ================= */
async function loadAnalytics() {
  if (state.analyticsLoaded) return;
  const kpis = document.getElementById("analytics-kpis");
  const charts = document.getElementById("analytics-charts");
  if (!Object.keys(state.charts).length) kpis.innerHTML = '<div class="kpi" aria-hidden="true"><div class="skeleton" style="height:92px"></div></div>'.repeat(4);
  let data;
  try {
    data = await readJson(await fetch("/api/metrics"));
  } catch (err) {
    kpis.innerHTML = messageHtml({
      icon: "fa-plug-circle-xmark",
      title: t("Không tải được số liệu"),
      text: describeError(err),
      action: retryButton("analytics"),
    });
    charts.classList.add("hidden");
    return;
  }
  charts.classList.remove("hidden");
  const ev = data.model_evaluation || {};
  const bench = ev.benchmark_comparison || {};
  const cl = bench.two_tower_contrastive_learning || {};
  const arch = ev.architecture || {};
  const independent = ev.independent_benchmark || {};
  const assistant = independent.results?.full_assistant || {};
  const keywordOnly = independent.results?.tfidf_content_baseline || {};
  const stats = data.dataset_stats || {};

  const pct = (value) => `${fmtNum(((value || 0) * 100).toFixed(1))}%`;
  const kpi = (name, value, note) => `<div class="kpi"><dt>${name}</dt><dd class="value num">${value}</dd><dd class="hint">${note}</dd></div>`;
  kpis.innerHTML = [
    kpi(t("Trợ lý gợi ý trúng ý câu hỏi"), pct(assistant.hit_at_4), t("{n} câu hỏi viết tay. Chỉ so từ khóa: {pct}", { n: independent.queries || 0, pct: pct(keywordOnly.hit_at_4) })),
    kpi(t("Gợi ý đúng giờ và đúng giá (top 5)"), pct(cl.constraint_satisfaction_at_5), t("NDCG@10: {pct} trên câu hỏi mô phỏng", { pct: pct(cl.ndcg_at_10) })),
    kpi(t("Tìm được địa điểm mới (Cold-Start Hit@10)"), pct(cl.cold_start_hit_at_10), t("Trên {n} điểm mới chưa từng huấn luyện", { n: (ev.dataset_summary?.cold_start_poi_ids || []).length })),
    kpi(t("Địa điểm trong dữ liệu"), stats.total_pois || 0, t("{n} nơi hoạt động buổi tối, mô hình {k}K tham số", { n: stats.night_economy_pois || 0, k: ((arch.trainable_parameters || 0) / 1000).toFixed(0) })),
  ].join("");

  // Canvas cannot use CSS variables, so read the tokens of the current theme
  const styles = getComputedStyle(document.documentElement);
  const token = (name) => styles.getPropertyValue(`--${name}`).trim();
  Object.values(state.charts).forEach((ch) => ch.destroy());
  state.charts = {};
  Chart.defaults.color = token("muted");
  Chart.defaults.borderColor = token("line");
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 12.5;
  Object.assign(Chart.defaults.plugins.legend.labels, { boxWidth: 12, boxHeight: 12, color: token("ink") });
  Object.assign(Chart.defaults.plugins.tooltip, { backgroundColor: token("ink"), titleColor: token("page"), bodyColor: token("page"), padding: 10 });

  const metrics = [
    ["Recall@5", "recall_at_5"],
    ["Recall@10", "recall_at_10"],
    ["MRR", "mrr"],
    ["NDCG@10", "ndcg_at_10"],
    [[t("Đúng giờ,"), t("giá@5")], "constraint_satisfaction_at_5"],
    [[t("Điểm mới"), "Hit@10"], "cold_start_hit_at_10"],
  ];
  const models = [
    [t("Nơi nổi tiếng"), bench.popularity_baseline || {}, token("chart-context")],
    [t("So từ khóa (TF-IDF)"), bench.tfidf_content_baseline || {}, token("chart-2")],
    [t("Two-Tower (dự án này)"), cl, token("chart-1")],
  ];
  state.charts.benchmark = new Chart(document.getElementById("chart-benchmark"), {
    type: "bar",
    data: {
      labels: metrics.map(([name]) => name), // an array is a label of two lines
      datasets: models.map(([label, result, color]) => ({
        label,
        data: metrics.map(([, key]) => (result[key] || 0) * 100),
        backgroundColor: color,
        borderRadius: 3,
        categoryPercentage: 0.78,
        barPercentage: 0.92,
      })),
    },
    options: {
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { tooltip: { callbacks: { label: (item) => ` ${item.dataset.label}: ${fmtNum(item.raw.toFixed(1))}%` } } },
      scales: {
        x: { grid: { display: false }, ticks: { autoSkip: false, maxRotation: window.innerWidth < 600 ? 90 : 0 } },
        y: { beginAtZero: true, max: 100, border: { display: false }, ticks: { stepSize: 25, callback: (v) => `${v}%` } },
      },
    },
  });
  document.getElementById("benchmark-table").innerHTML = `
    <thead><tr><th scope="col">${t("Thước đo")}</th>${models.map(([name]) => `<th scope="col" class="right">${name}</th>`).join("")}</tr></thead>
    <tbody>${metrics
      .map(([name, key]) => `<tr><td>${[name].flat().join(" ")}</td>${models.map(([, result], i) => `<td class="right${i === 2 ? " font-bold" : ""}">${pct(result[key])}</td>`).join("")}</tr>`)
      .join("")}</tbody>`;

  // Loss and accuracy have different scales, so each has a plot of its own
  const hist = ev.training_history || [];
  const trainingLine = (id, key, color, yScale) =>
    new Chart(document.getElementById(id), {
      type: "line",
      data: {
        labels: hist.map((h) => h.epoch),
        datasets: [{ data: hist.map((h) => h[key]), borderColor: color, backgroundColor: color, borderWidth: 2, tension: 0.3, pointRadius: 0, pointHoverRadius: 5 }],
      },
      options: {
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: { displayColors: false, callbacks: { title: (items) => t("Vòng {n}", { n: items[0].label }), label: (item) => fmtNum(item.raw) } },
        },
        scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 10 } }, y: { border: { display: false }, ticks: { maxTicksLimit: 5 }, ...yScale } },
      },
    });
  state.charts.training = trainingLine("chart-training", "train_loss", token("chart-2"), {});
  state.charts.trainingMetric = trainingLine("chart-training-ndcg", "val_ndcg_at_10", token("chart-1"), { min: 0, max: 1 });

  // Counts: one colour, sorted, with the number at the end of each bar
  const countBars = (id, entries) =>
    new Chart(document.getElementById(id), {
      type: "bar",
      data: {
        labels: entries.map(([name]) => name),
        datasets: [{ data: entries.map(([, count]) => count), backgroundColor: token("chart-1"), borderRadius: 3, maxBarThickness: 20 }],
      },
      options: {
        indexAxis: "y",
        maintainAspectRatio: false,
        layout: { padding: { right: 34 } },
        plugins: { legend: { display: false }, tooltip: { displayColors: false, callbacks: { label: (item) => t("{n} địa điểm", { n: item.raw }) } } },
        scales: { x: { display: false, beginAtZero: true }, y: { grid: { display: false }, border: { display: false }, ticks: { color: token("ink"), autoSkip: false } } },
      },
      plugins: [{
        id: "counts",
        afterDatasetsDraw(chart) {
          const { ctx, data } = chart;
          const bars = chart.getDatasetMeta(0).data;
          ctx.save();
          ctx.font = `600 13px ${Chart.defaults.font.family}`;
          ctx.fillStyle = token("ink");
          ctx.textBaseline = "middle";
          bars.forEach((bar, i) => ctx.fillText(data.datasets[0].data[i], bar.x + 6, bar.y));
          ctx.restore();
        },
      }],
    });
  const largestFirst = (counts) => Object.entries(counts || {}).sort((a, b) => b[1] - a[1]);
  state.charts.category = countBars("chart-category", largestFirst(stats.by_category).map(([key, n]) => [categoryOf({ category: key }).label, n]));
  state.charts.district = countBars("chart-district", largestFirst(stats.by_ward).slice(0, 12).map(([ward, n]) => [ward.replace(/^Phường /, ""), n]));

  state.analyticsLoaded = true;
}

/* ================= EVENT LISTENERS & BOOTSTRAP ================= */
function fillPlanner(p) {
  const values = {
    "input-query": t(p.query),
    ...(p.date && { "input-date": p.date }),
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
  document.querySelectorAll("#category-chips .chip").forEach((btn) => {
    btn.setAttribute("aria-pressed", String(p.cats.includes(btn.dataset.cat)));
  });
  refreshPlannerUi();
}

function switchTab(name) {
  document.querySelectorAll(".nav-tab").forEach((tab) => {
    if (tab.dataset.tab === name) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  });
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${name}`));
  if (name === "planner") setTimeout(() => state.map.invalidateSize(), 150);
  if (name === "analytics") loadAnalytics();
}

async function checkHealth() {
  const pill = document.getElementById("health-pill");
  try {
    const h = await readJson(await fetch("/api/health"));
    pill.dataset.state = "ok";
    pill.textContent = t("{n} địa điểm", { n: h.total_pois });
  } catch {
    pill.dataset.state = "bad";
    pill.textContent = t("Mất kết nối");
  }
}

/* Show everything again in another language; the itinerary and the form stay as they are */
function setLanguage(lang) {
  const query = document.getElementById("input-query");
  const address = document.getElementById("start-address-input");
  const texts = [sourceText(query.value), sourceText(address.value), sourceText(state.startLabel), sourceText(state.planStartLabel)];
  uiLang = lang;
  try {
    localStorage.setItem("lang", lang);
  } catch {
    // Storage is blocked: the choice lasts until the page closes
  }
  const url = new URL(location.href);
  url.searchParams.delete("lang");
  history.replaceState(null, "", url);

  translatePage();
  [query.value, address.value, state.startLabel, state.planStartLabel] = texts.map((text) => t(text));
  document.getElementById("voice-lang-select").value = lang === "en" ? "en-US" : "vi-VN";
  setStartStatus("ok", "");
  renderLanguageButton();
  renderCategoryControls();
  renderWeekdays();
  renderWardOptions();
  renderAllPoisOnMap();
  renderSavedPlans();
  setMapTiles(state.darkTiles);
  const rows = state.shownPoiCount;
  if (rows) {
    renderPoiRows(state.shownPois, state.shownPois.length);
    while (state.shownPoiCount < rows) showMorePois();
  }
  if (!state.chatHistory.length) startChat();
  if (state.lastOptimize) showPlan(planOnScreen());
  else refreshPlannerUi();
  checkHealth();
  state.analyticsLoaded = false;
  if (!document.getElementById("tab-analytics").classList.contains("hidden")) loadAnalytics();
}

/* The button names the other language, in that language */
function renderLanguageButton() {
  const button = document.getElementById("btn-language");
  button.lang = uiLang === "en" ? "vi" : "en";
  button.querySelector("span").textContent = uiLang === "en" ? "Tiếng Việt" : "English";
}

/* A forecast that arrives after the itinerary: plan again when it says something else */
async function followForecast() {
  await loadForecast();
  renderWeatherNote();
  if (state.planPayload && !state.planIsCustom && document.getElementById("input-weather").value === "auto" &&
      state.plannedInputs === plannerInputs() && state.planPayload.weather !== chosenWeather()) await runOptimization();
}

document.addEventListener("DOMContentLoaded", async () => {
  const byId = (id) => document.getElementById(id);
  renderLanguageButton();
  if (uiLang === "en") byId("voice-lang-select").value = "en-US";
  byId("start-address-input").value = t(DEFAULT_START_LABEL);
  byId("input-query").value = t(PRESETS.heritage_food.query);
  initDate();
  renderWeekdays();
  renderCategoryControls();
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
  const retry = {
    plan: () => runOptimization(),
    pois: () => Promise.all([loadPois(), loadAllPois(), checkHealth()]),
    analytics: loadAnalytics,
    routes: () => {
      ROUTERS.forEach((router) => { router.restUntil = 0; });
      renderRoutesOnMap(state.lastOptimize);
    },
  };
  // data-show-poi="id" calls showPoi("id"), and so on
  const actions = {
    showPoi: showOnMap,
    deletePoi,
    addStop,
    swapStop: chooseStop,
    removeStop,
    reportPoi: openReport,
    editHours: openHours,
    resolveReport,
    openPlan: openSavedPlan,
    forgetPlan: (id) => storePlans(savedPlans().filter((p) => p.id !== id)),
  };
  document.addEventListener("click", (e) => {
    const target = e.target.closest("[data-close-modal], [data-chat-example], [data-clear-filters], button[data-retry], " +
      Object.keys(actions).map((key) => `[data-${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}]`).join());
    if (!target) return;
    const key = Object.keys(actions).find((name) => name in target.dataset);
    if (key) actions[key](target.dataset[key]);
    else if ("closeModal" in target.dataset) closeModal(target.closest(".modal"));
    else if ("clearFilters" in target.dataset) clearPoiFilters();
    else if (target.dataset.retry) retry[target.dataset.retry]();
    else sendChatMessage(target.textContent.trim());
  });
  // Follow the light/dark setting of the device while the page is open
  darkTheme.addEventListener("change", ({ matches }) => {
    setMapTiles(matches);
    state.analyticsLoaded = false; // chart colours are read once, when drawn
    if (!byId("tab-analytics").classList.contains("hidden")) loadAnalytics();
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
    setPickingStart(!state.pickingMapStart);
    setStartStatus("warn", state.pickingMapStart ? t("Bấm vào chỗ bạn xuất phát trên bản đồ.") : "");
    if (state.pickingMapStart) byId("hanoi-map").scrollIntoView({ behavior: "smooth", block: "center" });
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
      showToast(t("Không tìm thấy điểm xuất phát, nên chưa lập lịch trình."), true);
      address.focus();
      return;
    }
    runOptimization({ scroll: true });
  });
  byId("category-chips").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    chip.setAttribute("aria-pressed", String(chip.getAttribute("aria-pressed") !== "true"));
    refreshPlannerUi();
  });
  document.querySelectorAll(".preset-btn[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      fillPlanner(PRESETS[btn.dataset.preset]);
      runOptimization({ scroll: true });
    });
  });
  byId("btn-refresh-plan").addEventListener("click", () => runOptimization({ scroll: true }));
  byId("btn-copy-plan").addEventListener("click", copyItinerary);
  byId("btn-share-plan").addEventListener("click", openShare);
  byId("btn-share-copy").addEventListener("click", copyShareLink);
  byId("btn-share-native").addEventListener("click", () => {
    navigator.share({ title: t("Lịch trình tối ở Hà Nội"), url: byId("share-link").value }).catch(() => {}); // closed without sharing
  });
  byId("btn-save-plan").addEventListener("click", savePlan);
  byId("btn-saved-plans").addEventListener("click", () => byId("modal-saved").showModal());
  byId("btn-add-stop").addEventListener("click", () => chooseStop());
  byId("btn-undo-plan").addEventListener("click", undoPlan);
  byId("btn-language").addEventListener("click", () => setLanguage(uiLang === "en" ? "vi" : "en"));
  window.addEventListener("hashchange", openPlanFromUrl);
  byId("btn-toggle-map-style").addEventListener("click", () => setMapTiles(!state.darkTiles));
  byId("btn-toggle-baseline").addEventListener("click", (e) => {
    state.showBaselineRoute = !state.showBaselineRoute;
    e.currentTarget.setAttribute("aria-pressed", String(state.showBaselineRoute));
    if (state.lastOptimize) renderRoutesOnMap(state.lastOptimize);
  });

  // Places
  const debouncedLoadPois = debounce(loadPois, 250);
  byId("poi-filters").addEventListener("input", debouncedLoadPois); // text, select, radio and checkbox alike
  byId("poi-filters").addEventListener("submit", (e) => {
    e.preventDefault();
    loadPois();
  });
  byId("btn-more-pois").addEventListener("click", showMorePois);
  byId("btn-open-add-poi").addEventListener("click", openAddPoiForm);
  byId("form-add-poi").addEventListener("submit", submitAddPoi);
  byId("btn-open-reports").addEventListener("click", openReports);
  byId("form-report").addEventListener("submit", submitReport);
  byId("form-hours").addEventListener("submit", submitHours);
  byId("btn-confirm").addEventListener("click", () => settleConfirm(true));
  byId("modal-confirm").addEventListener("close", (e) => { if (!e.target.open) settleConfirm(false); });

  // Chat
  byId("btn-new-chat").addEventListener("click", startChat);
  byId("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const msg = byId("chat-input").value.trim();
    if (!msg) return;
    e.target.reset(); // also forgets that the field was used, so the empty field is not marked as wrong
    sendChatMessage(msg);
  });

  renderSavedPlans();
  refreshPlannerUi();
  const forecastReady = followForecast();
  // The first itinerary waits for the forecast, but not for long
  const firstPlan = Promise.race([forecastReady, new Promise((resolve) => setTimeout(resolve, 1500))])
    .then(openPlanFromUrl)
    .then((shown) => shown || state.lastOptimize || runOptimization());
  await Promise.all([checkHealth(), loadAllPois().then(renderSavedPlans), loadPois(), firstPlan]);
});
