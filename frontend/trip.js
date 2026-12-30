/* Day of the visit, weather forecast, changing the stops, sharing, saving and reporting.
   Uses the helpers and `state` of app.js. */

/* ================= DAYS & OPENING DAYS ================= */
const DAY_NAMES = ["thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"];
const DAY_SHORT = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
const DAY_CODES = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];
const HOUR_MS = 3600e3;

/* Today in Hanoi as 2026-12-31; until 6 in the morning the evening before still goes on */
function hanoiToday() {
  return new Date(Date.now() + (7 - 6) * HOUR_MS).toISOString().slice(0, 10);
}

function addDays(iso, days) {
  return new Date(Date.parse(iso) + days * 24 * HOUR_MS).toISOString().slice(0, 10);
}

const weekdayOf = (iso) => (new Date(iso).getUTCDay() + 6) % 7;

/* "thứ Tư 30/12", "Wednesday 30 Dec" */
function fmtDate(iso) {
  const date = new Date(iso);
  const name = t(DAY_NAMES[weekdayOf(iso)]);
  return uiLang === "en"
    ? `${name} ${date.getUTCDate()} ${date.toLocaleString("en-GB", { month: "short", timeZone: "UTC" })}`
    : `${name} ${date.getUTCDate()}/${date.getUTCMonth() + 1}`;
}

const capitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);

/* "nghỉ thứ Hai", "chỉ mở thứ Sáu, thứ Bảy"; "" when open daily or not known */
function closingDays(p, lang = uiLang) {
  if (!p.week || p.week.every((day) => day.length)) return "";
  const names = (open) => DAY_NAMES.filter((_name, i) => Boolean(p.week[i].length) === open).map((name) => t(name, {}, lang));
  const shut = names(false);
  return shut.length <= 3
    ? t("nghỉ {days}", { days: shut.join(", ") }, lang)
    : t("chỉ mở {days}", { days: names(true).join(", ") }, lang);
}

/* What to know about the opening days before going; "" when it is open every day */
function daysNote(p, lang = uiLang) {
  return p.week ? closingDays(p, lang) : t("chưa rõ ngày nghỉ, nên gọi trước", {}, lang);
}

function initDate() {
  const input = document.getElementById("input-date");
  input.min = hanoiToday();
  input.max = addDays(input.min, 365);
  input.value = input.min;
}

/* The chosen day; an empty, past or half-typed date counts as today */
function chosenDate() {
  const { value, min, max } = document.getElementById("input-date");
  const today = hanoiToday();
  return value && value >= today && value <= (max || value) ? value : min > today ? min : today;
}

/* ================= WEATHER FORECAST (Open-Meteo, free, no key) ================= */
const FORECAST_URL =
  "https://api.open-meteo.com/v1/forecast?latitude=21.03&longitude=105.85&timezone=Asia%2FBangkok&forecast_days=16" +
  "&hourly=temperature_2m,precipitation,precipitation_probability";
const forecast = { hours: null, loadedAt: 0, failed: false, loading: null };

/* Resolves when the forecast is there or cannot be had; asks at most once an hour */
function loadForecast() {
  if (forecast.hours && Date.now() - forecast.loadedAt < HOUR_MS) return Promise.resolve();
  forecast.loading ??= fetch(FORECAST_URL, { signal: AbortSignal.timeout(6000) })
    .then(readJson)
    .then(({ hourly }) => {
      forecast.hours = new Map(
        hourly.time.map((time, i) => [
          time.slice(0, 13),
          { temp: hourly.temperature_2m[i], rain: hourly.precipitation[i], chance: hourly.precipitation_probability[i] },
        ])
      );
      forecast.loadedAt = Date.now();
      forecast.failed = false;
    })
    .catch(() => { forecast.failed = true; })
    .finally(() => { forecast.loading = null; });
  return forecast.loading;
}

/* Forecast for the hours of the evening, or null when it does not reach that far */
function forecastFor(date, startHour, endHour) {
  if (!forecast.hours) return null;
  const hours = [];
  for (let h = Math.floor(startHour); h < endHour; h++) {
    const hour = forecast.hours.get(`${addDays(date, Math.floor(h / 24))}T${String(h % 24).padStart(2, "0")}`);
    if (hour && hour.temp !== null) hours.push(hour);
  }
  if (!hours.length) return null;
  const temps = hours.map((h) => h.temp);
  const rain = hours.reduce((sum, h) => sum + (h.rain || 0), 0);
  const chance = Math.max(...hours.map((h) => h.chance || 0));
  const average = temps.reduce((a, b) => a + b, 0) / temps.length;
  return {
    low: Math.round(Math.min(...temps)),
    high: Math.round(Math.max(...temps)),
    chance,
    weather: chance >= 70 || (chance >= 50 && rain >= 1) ? "rainy" : average < 22 ? "cool" : "clear",
  };
}

function plannedHours() {
  return ["input-start", "input-end"].map((id) => Number(document.getElementById(id).value));
}

/* What the itinerary is planned for: the visitor's own choice, or the forecast */
function chosenWeather() {
  const choice = document.getElementById("input-weather").value;
  return choice === "auto" ? forecastFor(chosenDate(), ...plannedHours())?.weather || "clear" : choice;
}

function renderWeatherNote() {
  const note = document.getElementById("weather-note");
  const date = chosenDate();
  const coming = forecastFor(date, ...plannedHours());
  const source = '<a href="https://open-meteo.com/" target="_blank" rel="noopener" class="link">Open-Meteo</a>';
  if (coming) {
    const icon = { rainy: "fa-umbrella", cool: "fa-cloud", clear: "fa-cloud-moon" }[coming.weather];
    const text = t("Dự báo lúc đó: {low}–{high}°C, khả năng mưa {chance}%.", coming);
    const effect = coming.weather === "rainy" && document.getElementById("input-weather").value === "auto" ? ` ${t("Ưu tiên nơi trong nhà.")}` : "";
    note.innerHTML = `<i class="fa-solid ${icon} mr-1.5" aria-hidden="true"></i>${text}${effect} ${t("Nguồn:")} ${source}`;
  } else if (forecast.hours) note.textContent = t("Chưa có dự báo thời tiết cho ngày này.");
  else note.textContent = forecast.failed ? t("Chưa lấy được dự báo thời tiết.") : t("Đang xem dự báo thời tiết...");
}

/* ================= CHANGE, REMOVE AND ADD STOPS ================= */
const MAX_STOPS = 8;
const plannedIds = () => (state.lastOptimize?.optimized.stops || []).map((s) => s.poi.id);

/* Plan these stops again with the inputs of the itinerary on screen */
function changeStops(stopIds, { keepOrder = false, scroll = false } = {}) {
  return runOptimization({ base: state.planPayload, stopIds, keepOrder, scroll });
}

function removeStop(poiId) {
  changeStops(plannedIds().filter((id) => id !== poiId), { keepOrder: true });
}

async function addStop(poiId) {
  const ids = plannedIds();
  const place = state.pois.find((p) => p.id === poiId);
  if (ids.includes(poiId)) return showToast(t("“{name}” đã có trong lịch trình.", { name: placeName(place) }));
  if (ids.length >= MAX_STOPS) return showToast(t("Lịch trình đã đủ {n} điểm, hãy bỏ bớt một điểm trước.", { n: MAX_STOPS }), true);
  switchTab("planner");
  if (!ids.length) state.planPayload = state.planPayload || collectPlannerPayload();
  if (await changeStops([...ids, poiId], { scroll: true })) {
    showToast(t("Đã thêm “{name}” vào lịch trình.", { name: placeName(place) }));
  }
}

/* Dialog with the places that fit: instead of stop `poiId`, or as one more stop */
let stopOptionsRunId = 0;
async function chooseStop(poiId = null) {
  const runId = ++stopOptionsRunId;
  const stop = state.lastOptimize.optimized.stops.find((s) => s.poi.id === poiId);
  document.getElementById("stop-title").textContent = stop
    ? t("Đổi điểm {n}: {name}", { n: stop.order, name: placeName(stop.poi) })
    : t("Thêm điểm dừng");
  const list = document.getElementById("stop-options");
  list.innerHTML = `<li>${skeletonHtml(5, 44)}</li>`;
  openModal("modal-stop");
  let options;
  try {
    ({ options } = await postJson("/api/stop-options", { ...state.planPayload, stop_ids: plannedIds(), replace_id: poiId }));
  } catch (err) {
    if (runId === stopOptionsRunId) list.innerHTML = `<li class="note note-bad" role="alert">${escapeHtml(describeError(err))}</li>`;
    return;
  }
  if (runId !== stopOptionsRunId) return;
  const change = (value, format) => (value > 0 ? t("thêm {v}", { v: format(value) }) : t("bớt {v}", { v: format(-value) }));
  list.innerHTML = options.length
    ? options
        .map((option, i) => {
          const p = option.poi;
          const km = Math.abs(option.extra_distance_km) >= 0.05 ? change(option.extra_distance_km, (v) => `${fmtNum(Math.round(v * 10) / 10)} km`) : "";
          return `
            <li><button type="button" class="pick" data-option="${i}">
              <span>
                <b class="block">${escapeHtml(placeName(p))}</b>
                <span class="hint num">${[t("đến lúc {time}", { time: shortTime(option.start_time) }), fmtCost(p), km].filter(Boolean).join(", ")}</span>
                <span class="hint block">${escapeHtml([categoryOf(p).label, p.ward].join(", "))}</span>
              </span>
              <span class="small num whitespace-nowrap font-semibold">${t("Hợp {n}%", { n: Math.round(option.match_percent) })}</span>
            </button></li>`;
        })
        .join("")
    : `<li>${messageHtml({
        icon: "fa-compass",
        title: t("Không còn nơi nào vừa giờ và ngân sách"),
        text: t("Hãy kéo dài thời gian, tăng ngân sách hoặc bỏ bớt một điểm."),
      })}</li>`;
  list.onclick = (e) => {
    const picked = e.target.closest("[data-option]");
    if (!picked) return;
    closeModal(document.getElementById("modal-stop"));
    changeStops(options[picked.dataset.option].stop_ids, { keepOrder: true });
  };
}

const STOP_ISSUES = {
  closed_day: () => t("Nơi này đóng cửa ngày bạn đi."),
  not_open: () => t("Nơi này không mở cửa lúc bạn đến."),
  closing: (stop) => t("Nơi này đóng cửa lúc {time}, trước khi bạn đi hết.", { time: shortTime(fmtHour(stop.poi.close_hour)) }),
  long_wait: (stop) => t("Bạn phải chờ {n} phút mới tới giờ mở cửa.", { n: Math.round(stop.wait_min) }),
  past_end: () => t("Điểm này kéo dài quá giờ bạn muốn về."),
};

function stopIssuesHtml(stop) {
  const texts = (stop.issues || []).filter((key) => key in STOP_ISSUES).map((key) => STOP_ISSUES[key](stop));
  return texts.length ? `<p class="note note-warn stop-issue"><span>${escapeHtml(texts.join(" "))}</span></p>` : "";
}

const HOLIDAYS = {
  tet: "dịp Tết",
  hung_kings: "Giỗ Tổ Hùng Vương",
  new_year: "Tết Dương lịch",
  reunification: "dịp lễ 30/4 và 1/5",
  national_day: "dịp Quốc khánh 2/9",
};

/* Notes above the stops: holiday, places closed on that day, rain, budget */
function planNotesHtml(data, payload) {
  const notes = [];
  if (data.district_relaxed) {
    notes.push(["warn", t("{area} không có nơi nào hợp khung giờ và ngân sách, nên lịch trình lấy cả các khu khác.", { area: payload.preferred_district })]);
  }
  if (data.holiday) {
    notes.push(["warn", t("Hôm đó là {holiday}: nhiều nơi nghỉ hoặc đổi giờ, bạn nên gọi trước.", { holiday: t(HOLIDAYS[data.holiday]) })]);
  }
  if (data.optimized.stops.some((s) => s.issues?.includes("over_budget"))) {
    const over = data.optimized.summary.total_cost_vnd - payload.budget_vnd;
    notes.push(["warn", t("Lịch trình vượt ngân sách {amount} mỗi người.", { amount: fmtVnd(over) })]);
  }
  if (payload.weather === "rainy" && !payload.stop_ids?.length) {
    notes.push(["info", t("Trời có thể mưa nên lịch trình ưu tiên nơi trong nhà.")]);
  }
  if (data.closed_that_day?.length) {
    const places = data.closed_that_day.map((p) => `${placeName(p)} (${closingDays(p)})`).join("; ");
    notes.push(["info", t("{day} không xếp được: {places}.", { day: capitalize(fmtDate(payload.date)), places })]);
  }
  return notes.map(([kind, text]) => `<p class="note note-${kind} mb-3"><span>${escapeHtml(text)}</span></p>`).join("");
}

/* ================= SHARE & SAVE ================= */
/* An itinerary as text for a link or for this browser's storage. A shared one leaves out what
   the visitor wrote, and the start point unless they agree: it is often their home. */
function planParams({ own = false, withStart = own } = {}) {
  const p = state.planPayload;
  const stops = state.lastOptimize.optimized.stops;
  const first = stops[0];
  const [lat, lon, hour] = withStart
    ? [p.start_lat, p.start_lon, p.start_hour]
    : [first.poi.lat, first.poi.lon, first.arrival_hour + first.wait_min / 60];
  const params = new URLSearchParams({
    stops: stops.map((s) => s.poi.id).join(","),
    d: p.date,
    from: String(Math.round(hour * 100) / 100),
    to: String(p.end_hour),
    b: String(p.budget_vnd),
    t: p.transport_mode,
    s: `${lat},${lon}`,
    label: withStart ? state.planStartLabel : first.poi.name,
  });
  if (own) {
    params.set("q", p.query_text);
    params.set("with", p.companion);
    params.set("cats", p.preferred_categories.join(","));
    params.set("area", p.preferred_district);
  }
  return params.toString();
}

const shareUrl = (withStart) => `${location.origin}${location.pathname}#${planParams({ withStart })}`;

function openShare() {
  const byId = (id) => document.getElementById(id);
  const box = byId("share-start");
  box.checked = state.planStartLabel === t(DEFAULT_START_LABEL) || state.planStartLabel === DEFAULT_START_LABEL;
  const update = () => {
    byId("share-link").value = shareUrl(box.checked);
    byId("share-start-note").textContent = box.checked
      ? t("Người nhận sẽ thấy điểm xuất phát: {place}.", { place: state.planStartLabel })
      : t("Tuyến đi sẽ bắt đầu từ điểm dừng đầu tiên.");
  };
  box.onchange = update;
  update();
  byId("btn-share-native").classList.toggle("hidden", !navigator.share);
  document.getElementById("modal-share").showModal();
}

async function copyShareLink() {
  const input = document.getElementById("share-link");
  try {
    await navigator.clipboard.writeText(input.value);
  } catch {
    input.select();
    showToast(t("Trình duyệt không cho phép sao chép. Hãy chọn đường link rồi sao chép."), true);
    return;
  }
  closeModal(document.getElementById("modal-share"));
  showToast(t("Đã sao chép link."));
}

/* Itinerary described by planParams(), or null when the text is damaged or something else */
function readPlanParams(text) {
  const params = new URLSearchParams(text);
  const stopIds = (params.get("stops") || "").split(",").filter((id) => /^[\w-]{1,80}$/.test(id)).slice(0, MAX_STOPS);
  if (!stopIds.length) return null;
  const number = (value, low, high, fallback) => {
    const n = Number(value);
    return value && Number.isFinite(n) ? Math.min(high, Math.max(low, n)) : fallback;
  };
  const oneOf = (id, value) => ([...document.getElementById(id).options].some((o) => o.value === value) ? value : undefined);
  const [lat, lon] = (params.get("s") || "").split(",");
  const day = params.get("d") || "";
  const start = number(params.get("from"), 6, 28, 17.5);
  return {
    stopIds,
    date: /^\d{4}-\d{2}-\d{2}$/.test(day) && !Number.isNaN(Date.parse(day)) ? day : hanoiToday(),
    start,
    end: number(params.get("to"), Math.max(7, start + 0.5), 30, 30),
    budget: Math.round(number(params.get("b"), 50000, 20000000, 550000)),
    transport: oneOf("input-transport", params.get("t")) || "motorbike",
    lat: number(lat, 20.9, 21.15, 21.0313),
    lon: number(lon, 105.7, 105.98, 105.852),
    label: (params.get("label") || "").slice(0, 200),
    query: (params.get("q") || "").slice(0, 500),
    companion: oneOf("input-companion", params.get("with")),
    area: oneOf("input-district", params.get("area")),
    cats: (params.get("cats") || "").split(",").filter((key) => key in CAT_META),
  };
}

function nearestOption(id, wanted) {
  const values = [...document.getElementById(id).options].map((o) => o.value);
  return values.reduce((a, b) => (Math.abs(b - wanted) < Math.abs(a - wanted) ? b : a));
}

/* Put a shared or saved itinerary on screen; the form shows the closest choices it has */
async function openPlan(plan) {
  const today = hanoiToday();
  const past = plan.date < today;
  const date = past ? today : plan.date;
  fillPlanner({
    query: plan.query || document.getElementById("input-query").value,
    date,
    start: nearestOption("input-start", plan.start),
    end: nearestOption("input-end", plan.end),
    budget: plan.budget,
    stops: Math.min(6, Math.max(2, plan.stopIds.length)),
    transport: plan.transport,
    weather: "auto",
    companion: plan.companion || "friends",
    district: plan.area || "all",
    cats: plan.cats,
    nightOnly: false,
  });
  updateStartCoordinates(plan.lat, plan.lon, plan.label || t("Vị trí ({lat}, {lon})", { lat: plan.lat, lon: plan.lon }));
  switchTab("planner");
  const base = { ...collectPlannerPayload(), date, start_hour: plan.start, end_hour: plan.end, budget_vnd: plan.budget };
  const done = await runOptimization({ base, stopIds: plan.stopIds, keepOrder: true, fresh: true });
  if (done && past) showToast(t("Lịch trình này lập cho {day}, đã qua. Mình tính lại cho hôm nay.", { day: fmtDate(plan.date) }));
  return done;
}

/* The itinerary in the address of the page, if there is one. Resolves to whether it was shown. */
async function openPlanFromUrl() {
  const plan = readPlanParams(location.hash.slice(1));
  return plan ? openPlan(plan) : false;
}

const SAVED_KEY = "savedPlans";
const MAX_SAVED = 30;

function savedPlans() {
  try {
    const plans = JSON.parse(localStorage.getItem(SAVED_KEY) || "[]");
    return Array.isArray(plans) ? plans.filter((p) => p && typeof p.params === "string") : [];
  } catch {
    return [];
  }
}

function storePlans(plans) {
  try {
    localStorage.setItem(SAVED_KEY, JSON.stringify(plans.slice(0, MAX_SAVED)));
  } catch {
    showToast(t("Trình duyệt không cho phép lưu trên máy này."), true);
    return false;
  }
  renderSavedPlans();
  return true;
}

function savePlan() {
  const params = planParams({ own: true });
  const plans = savedPlans();
  if (plans.some((p) => p.params === params)) return showToast(t("Lịch trình này đã được lưu."));
  if (plans.length >= MAX_SAVED) return showToast(t("Đã lưu đủ {n} lịch trình, hãy xóa bớt.", { n: MAX_SAVED }), true);
  const names = state.lastOptimize.optimized.stops.map((s) => s.poi.name);
  if (storePlans([{ id: String(Date.now()), names, params }, ...plans])) showToast(t("Đã lưu lịch trình."));
}

function renderSavedPlans() {
  const plans = savedPlans();
  const button = document.getElementById("btn-saved-plans");
  button.classList.toggle("hidden", !plans.length);
  button.querySelector("span").textContent = t("Đã lưu ({n})", { n: plans.length });
  document.getElementById("saved-list").innerHTML = plans.length
    ? plans
        .map((saved) => {
          const plan = readPlanParams(saved.params);
          if (!plan) return "";
          const names = plan.stopIds.map((id, i) => placeName(state.pois.find((p) => p.id === id) || { name: saved.names?.[i] || id }));
          return `
            <li class="pick-row">
              <button type="button" class="pick" data-open-plan="${escapeHtml(saved.id)}"><span>
                <b class="block num">${capitalize(fmtDate(plan.date))}, ${shortTime(fmtHour(plan.start))}</b>
                <span class="hint">${escapeHtml(names.join(", "))}</span>
              </span></button>
              <button type="button" class="btn btn-quiet btn-icon" data-forget-plan="${escapeHtml(saved.id)}" aria-label="${t("Xóa lịch trình này")}" title="${t("Xóa lịch trình này")}"><i class="fa-solid fa-trash" aria-hidden="true"></i></button>
            </li>`;
        })
        .join("")
    : `<li>${messageHtml({ icon: "fa-bookmark", title: t("Chưa có lịch trình nào được lưu") })}</li>`;
}

function openSavedPlan(id) {
  const plan = readPlanParams(savedPlans().find((p) => p.id === id)?.params || "");
  closeModal(document.getElementById("modal-saved"));
  if (plan) openPlan(plan);
}

/* ================= REPORTS OF WRONG INFORMATION ================= */
function openReport(poiId) {
  const place = [...state.pois, ...state.shownPois].find((p) => p.id === poiId);
  const form = document.getElementById("form-report");
  form.reset();
  form.dataset.poi = poiId;
  document.getElementById("report-place").textContent = place ? placeName(place) : "";
  document.getElementById("report-error").classList.add("hidden");
  document.getElementById("modal-report").showModal();
}

async function submitReport(event) {
  event.preventDefault();
  const form = event.target;
  const button = form.querySelector('[type="submit"]');
  const error = document.getElementById("report-error");
  button.disabled = true;
  try {
    await postJson("/api/reports", { poi_id: form.dataset.poi, kind: form.elements.kind.value, note: form.elements.note.value });
  } catch (err) {
    error.textContent = describeError(err);
    error.classList.remove("hidden");
    return;
  } finally {
    button.disabled = false;
  }
  closeModal(document.getElementById("modal-report"));
  showToast(t("Cảm ơn bạn, người quản trị sẽ kiểm tra."));
}

const REPORT_KINDS = {
  closed: "Nơi này đã đóng cửa hẳn",
  hours: "Sai giờ hoặc ngày mở cửa",
  location: "Sai vị trí trên bản đồ",
  other: "Điều khác",
};

async function openReports() {
  let reports;
  try {
    const resp = await adminFetch("/api/reports");
    if (!resp) return;
    reports = (await readJson(resp)).items;
  } catch (err) {
    showToast(t("Chưa xem được báo cáo: {error}", { error: describeError(err) }), true);
    return;
  }
  state.reports = reports;
  const time = (iso) => new Date(iso).toLocaleString(uiLang === "en" ? "en-GB" : "vi-VN", { dateStyle: "short", timeStyle: "short" });
  document.getElementById("reports-list").innerHTML = reports.length
    ? reports
        .map((r) => `
          <li class="report">
            <b class="block">${escapeHtml(r.poi ? placeName(r.poi) : t("Địa điểm đã xóa"))}</b>
            <p class="m-0">${t(REPORT_KINDS[r.kind])}${r.note ? `: ${escapeHtml(r.note)}` : ""}</p>
            <p class="hint num">${time(r.created_at)}${r.poi ? `. ${t("Đang ghi:")} ${fmtOpen(r.poi)}${daysNote(r.poi) ? `, ${daysNote(r.poi)}` : ""}` : ""}</p>
            <div class="actions">
              ${r.poi ? `<button type="button" class="link" data-edit-hours="${escapeHtml(r.poi.id)}">${t("Sửa giờ mở cửa")}</button>
              <button type="button" class="link link-danger" data-delete-poi="${escapeHtml(r.poi.id)}">${t("Xóa địa điểm")}</button>` : ""}
              <button type="button" class="link" data-resolve-report="${r.id}">${t("Đã xử lý")}</button>
            </div>
          </li>`)
        .join("")
    : `<li>${messageHtml({ icon: "fa-circle-check", title: t("Không có báo cáo nào đang chờ") })}</li>`;
  const modal = document.getElementById("modal-reports");
  if (!modal.open) modal.showModal();
}

async function resolveReport(id) {
  try {
    const resp = await adminFetch(`/api/reports/${id}`, { method: "DELETE" });
    if (!resp) return;
    await readJson(resp);
  } catch (err) {
    showToast(describeError(err), true);
  }
  await openReports();
}

/* Seven day buttons; none pressed means that the days are not known */
function renderWeekdays() {
  document.querySelectorAll("[data-weekdays]").forEach((box) => {
    const chosen = new Set([...box.querySelectorAll("input:checked")].map((el) => el.value));
    box.innerHTML =
      DAY_CODES.map((code, i) => `<label class="chip"><input type="checkbox" name="days" value="${code}" ${chosen.has(code) ? "checked" : ""} aria-label="${t(DAY_NAMES[i])}" />${t(DAY_SHORT[i])}</label>`).join("") +
      `<span class="hint w-full">${t("Không chọn ngày nào nếu chưa rõ ngày nghỉ.")}</span>`;
  });
}

const timeText = (hour) => shortTime(fmtHour(hour));

/* {open_hour, close_hour, weekly_hours} of a form with open_time, close_time and days; throws a readable error */
function readHours(form) {
  const data = new FormData(form);
  const toHour = (text) => {
    const [h, m] = text.split(":").map(Number);
    return h + m / 60;
  };
  const open = toHour(data.get("open_time"));
  let close = toHour(data.get("close_time"));
  if (close <= open) close += 24; // closes after midnight
  if (close > 30) throw new Error(t("Giờ đóng cửa muộn nhất là 06:00 sáng hôm sau. Hãy kiểm tra lại giờ mở và đóng."));
  const days = data.getAll("days");
  const closeText = data.get("close_time") === "00:00" ? "24:00" : data.get("close_time");
  return { open_hour: open, close_hour: close, weekly_hours: days.length ? `${days.join(",")} ${data.get("open_time")}-${closeText}` : "" };
}

function openHours(poiId) {
  const place = state.reports.find((r) => r.poi?.id === poiId)?.poi;
  const form = document.getElementById("form-hours");
  form.reset();
  form.dataset.poi = poiId;
  form.elements.open_time.value = timeText(place.open_hour);
  form.elements.close_time.value = timeText(place.close_hour);
  form.querySelectorAll('[name="days"]').forEach((box, i) => { box.checked = Boolean(place.week?.[i].length); });
  document.getElementById("hours-place").textContent = placeName(place);
  const raw = place.weekly_hours ?? place.osm_opening_hours;
  document.getElementById("hours-current").textContent = raw
    ? t("Lịch đang lưu: {hours}. Khi lưu, mọi ngày bạn chọn sẽ có cùng một giờ.", { hours: raw })
    : t("Chưa rõ ngày nghỉ của nơi này.");
  document.getElementById("hours-error").classList.add("hidden");
  document.getElementById("modal-hours").showModal();
}

async function submitHours(event) {
  event.preventDefault();
  const form = event.target;
  const error = document.getElementById("hours-error");
  try {
    const resp = await adminFetch(`/api/pois/${encodeURIComponent(form.dataset.poi)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(readHours(form)),
    });
    if (!resp) return;
    await readJson(resp);
  } catch (err) {
    error.textContent = describeError(err);
    error.classList.remove("hidden");
    return;
  }
  closeModal(document.getElementById("modal-hours"));
  showToast(t("Đã sửa giờ mở cửa."));
  await Promise.all([refreshAfterPoiChange(), openReports()]);
}
