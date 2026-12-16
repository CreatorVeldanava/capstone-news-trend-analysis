"use strict";

const API = "";
const $ = (id) => document.getElementById(id);

const state = {
  topics: [],
  evolution: [],
  families: [],
  subevents: [],
  news: [],
  events: {},
  currentView: "overview",
  loading: false
};

const pages = {
  overview: ["Ringkasan Analisis", "Pusat pemantauan tren dan perkembangan berita."],
  topics: ["Analisis Topik", "Jelajahi topik dan karakteristik aktivitas pemberitaan."],
  evolution: ["Evolusi Topik", "Amati perubahan aktivitas topik dari waktu ke waktu."],
  events: ["Event Intelligence", "Telusuri hubungan kelompok peristiwa dan sub-event."],
  news: ["Eksplorasi Berita", "Cari dan telusuri artikel berdasarkan hasil analisis."]
};

function normalizeKey(value) {
  return String(value ?? "").toLowerCase().replace(/[^a-z0-9]/g, "");
}

function field(row, ...names) {
  if (!row) return "";
  const entries = Object.entries(row);
  for (const name of names) {
    const target = normalizeKey(name);
    const found = entries.find(([key]) => normalizeKey(key) === target);
    if (found && found[1] !== null && found[1] !== undefined && found[1] !== "") {
      return found[1];
    }
  }
  return "";
}

function numeric(value) {
  if (typeof value === "number") return Number.isFinite(value) ? value : 0;
  const parsed = Number(String(value ?? "").replace(/,/g, "").replace("%", "").trim());
  return Number.isFinite(parsed) ? parsed : 0;
}

function number(value) {
  return numeric(value).toLocaleString("id-ID");
}

function safe(value) {
  return String(value ?? "—").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[char]));
}

function setText(id, value) {
  const element = $(id);
  if (element) element.textContent = value;
}

async function getJSON(path) {
  const response = await fetch(`${API}${path}`, {
    headers: { Accept: "application/json" }
  });
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

function showNotice(title, message, visible = true) {
  const notice = $("data-notice");
  if (!notice) return;
  notice.classList.toggle("hidden", !visible);
  const heading = notice.querySelector("strong");
  const paragraph = notice.querySelector("p");
  if (heading) heading.textContent = title;
  if (paragraph) paragraph.textContent = message;
}

function animateNumber(element, target) {
  if (!element) return;
  const finalValue = numeric(target);
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    element.textContent = number(finalValue);
    return;
  }

  const start = performance.now();
  const duration = 850;

  function frame(now) {
    const progress = Math.min((now - start) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 4);
    element.textContent = number(Math.round(finalValue * eased));
    if (progress < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

function emptyState(message) {
  return `<div class="empty-state">${safe(message)}</div>`;
}

function topicId(row) {
  return field(row, "topic_id", "topicid", "topic");
}

function topicName(row) {
  return field(row, "topic_name", "topicname", "name") ||
    `Topik ${topicId(row) || "Tidak diketahui"}`;
}

function articleCount(row) {
  return numeric(field(row, "total_articles", "totalarticles", "article_count",
    "articlecount", "articles", "count"));
}

function renderTopics(rows) {
  const body = $("topics-table");
  const ranking = $("top-topics");
  if (!body || !ranking) return;

  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="6" class="empty-cell">Data topik belum tersedia.</td></tr>';
    ranking.innerHTML = emptyState("Belum ada data topik.");
    return;
  }

  const sorted = [...rows].sort((a, b) => articleCount(b) - articleCount(a));

  body.innerHTML = sorted.map(row => `
    <tr>
      <td>${safe(topicId(row))}</td>
      <td>${safe(topicName(row))}</td>
      <td>${number(articleCount(row))}</td>
      <td>${number(field(row, "active_days", "activedays", "days_active"))}</td>
      <td>${safe(field(row, "first_seen", "firstseen", "first_date"))}</td>
      <td>${safe(field(row, "last_seen", "lastseen", "last_date"))}</td>
    </tr>
  `).join("");

  const top = sorted.slice(0, 7);
  const max = Math.max(1, ...top.map(articleCount));

  ranking.innerHTML = top.map((row, index) => `
    <div class="ranking-item" style="--rank-delay:${index * 70}ms">
      <span class="rank-number">${String(index + 1).padStart(2, "0")}</span>
      <div class="rank-content">
        <div class="rank-name">${safe(topicName(row))}</div>
        <div class="rank-track">
          <div class="rank-fill" style="--bar-width:${articleCount(row) / max * 100}%"></div>
        </div>
      </div>
      <span class="rank-value">${number(articleCount(row))}</span>
    </div>
  `).join("");
}

function renderEvolution(rows) {
  const body = $("evolution-table");
  if (!body) return;

  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="6" class="empty-cell">Data evolusi belum tersedia.</td></tr>';
    $("evolution-chart").innerHTML = emptyState("Data Topic Tracking belum tersedia.");
    setText("chart-date-range", "Menunggu data");
    return;
  }

  const sorted = [...rows].sort((a, b) =>
    String(field(a, "tanggal", "date")).localeCompare(
      String(field(b, "tanggal", "date"))
    )
  );

  body.innerHTML = sorted.slice(0, 500).map(row => `
    <tr>
      <td>${safe(field(row, "tanggal", "date"))}</td>
      <td>${safe(topicId(row))}</td>
      <td>${safe(topicName(row))}</td>
      <td>${number(articleCount(row))}</td>
      <td>${number(field(row, "unique_sources", "uniquesources", "source_count"))}</td>
      <td>${safe(field(row, "topic_share_pct", "topicsharepct", "topic_share"))}%</td>
    </tr>
  `).join("");

  const totals = new Map();
  sorted.forEach(row => {
    const date = String(field(row, "tanggal", "date") || "");
    if (!date) return;
    totals.set(date, (totals.get(date) || 0) + articleCount(row));
  });

  drawLineChart([...totals.entries()].sort((a, b) => a[0].localeCompare(b[0])).slice(-30));
}

function drawLineChart(points) {
  const host = $("evolution-chart");
  if (!host) return;
  if (!points.length) {
    host.innerHTML = emptyState("Tidak ada tanggal valid untuk grafik.");
    return;
  }

  const width = 760;
  const height = 270;
  const left = 54;
  const right = 22;
  const top = 22;
  const bottom = 43;
  const max = Math.max(1, ...points.map(point => point[1]));
  const x = index => left + index * (width - left - right) / Math.max(1, points.length - 1);
  const y = value => height - bottom - (value / max) * (height - top - bottom);

  const coords = points.map((point, index) => [x(index), y(point[1])]);
  const line = coords.map(point => point.join(",")).join(" ");
  const area = `${left},${height-bottom} ${line} ${coords[coords.length-1][0]},${height-bottom}`;

  const grid = [0, 0.25, 0.5, 0.75, 1].map(ratio => {
    const yy = y(max * ratio);
    return `
      <line x1="${left}" y1="${yy}" x2="${width-right}" y2="${yy}"
        stroke="currentColor" opacity=".13" stroke-dasharray="4 6"/>
      <text x="${left-10}" y="${yy+4}" text-anchor="end"
        fill="currentColor" opacity=".55" font-size="11">${Math.round(max*ratio)}</text>
    `;
  }).join("");

  const labels = [0, Math.floor((points.length-1)/2), points.length-1]
    .filter((value, index, array) => array.indexOf(value) === index)
    .map(index => `
      <text x="${x(index)}" y="${height-12}" text-anchor="middle"
        fill="currentColor" opacity=".6" font-size="11">${safe(points[index][0])}</text>
    `).join("");

  const dots = coords.map((point, index) => `
    <circle class="chart-point" cx="${point[0]}" cy="${point[1]}" r="4.5"
      fill="#D9B66F" stroke="currentColor" stroke-width="2">
      <title>${safe(points[index][0])}: ${number(points[index][1])} artikel</title>
    </circle>
  `).join("");

  host.innerHTML = `
    <svg class="animated-chart" viewBox="0 0 ${width} ${height}"
      role="img" aria-label="Grafik aktivitas artikel per tanggal">
      <defs>
        <linearGradient id="chartAreaGradient" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#D9B66F" stop-opacity=".30"/>
          <stop offset="100%" stop-color="#D9B66F" stop-opacity="0"/>
        </linearGradient>
      </defs>
      ${grid}
      <polygon points="${area}" fill="url(#chartAreaGradient)"/>
      <polyline class="chart-line" points="${line}" fill="none"
        stroke="#C49A52" stroke-width="3" stroke-linecap="round"
        stroke-linejoin="round"/>
      ${dots}
      ${labels}
    </svg>
  `;

  setText("chart-date-range", `${points[0][0]} — ${points[points.length-1][0]}`);
}

function renderEvents(data) {
  const families = data.families || [];
  const subevents = data.subevents || [];
  const daily = [...(data.daily || [])].sort((a, b) =>
    String(field(a, "tanggal", "date")).localeCompare(
      String(field(b, "tanggal", "date"))
    )
  );

  state.families = families;
  state.subevents = subevents;
  state.events = data;

  $("events-table").innerHTML = families.length ? families.map(row => `
    <tr>
      <td>${safe(field(row, "event_family_id", "eventfamilyid", "family_id"))}</td>
      <td>${number(field(row, "article_count", "articlecount"))}</td>
      <td>${number(field(row, "subevent_count", "subeventcount"))}</td>
      <td>${safe(field(row, "first_date", "firstdate"))}</td>
      <td>${safe(field(row, "last_date", "lastdate"))}</td>
      <td>${number(field(row, "topic_count", "topiccount"))}</td>
    </tr>
  `).join("") : '<tr><td colspan="6" class="empty-cell">Data event belum tersedia.</td></tr>';

  $("subevents-table").innerHTML = subevents.length ? subevents.map(row => `
    <tr>
      <td>${safe(field(row, "event_family_id", "eventfamilyid", "family_id"))}</td>
      <td>${safe(field(row, "subevent_id", "subeventid"))}</td>
      <td>${number(field(row, "article_count", "articlecount"))}</td>
      <td>${safe(field(row, "first_date", "firstdate"))}</td>
      <td>${safe(field(row, "last_date", "lastdate"))}</td>
    </tr>
  `).join("") : '<tr><td colspan="5" class="empty-cell">Data sub-event belum tersedia.</td></tr>';

  setText("event-family-total", number(families.length));
  setText("event-subevent-total", number(subevents.length));

  const host = $("event-chart");
  const latest = daily.slice(-12);
  if (!latest.length) {
    host.innerHTML = emptyState("Data event harian belum tersedia.");
    return;
  }

  const max = Math.max(1, ...latest.map(row =>
    numeric(field(row, "family_articles", "familyarticles", "article_count"))
  ));

  host.innerHTML = latest.map((row, index) => {
    const value = numeric(field(row, "family_articles", "familyarticles", "article_count"));
    const date = field(row, "tanggal", "date");
    const height = Math.max(3, value / max * 100);
    return `
      <div class="mini-bar-wrap" style="--bar-delay:${index * 55}ms">
        <div class="mini-bar" style="--bar-height:${height}px"
          title="${safe(date)}: ${number(value)} artikel"></div>
        <span class="mini-label">${safe(String(date).slice(5))}</span>
      </div>
    `;
  }).join("");
}

function renderNews(rows) {
  state.news = rows;
  const input = $("news-search");
  const query = input ? input.value.trim().toLowerCase() : "";

  const filtered = rows.filter(row => [
    field(row, "title", "judul"),
    field(row, "source", "sumber"),
    topicName(row),
    field(row, "event_family_id", "eventfamilyid")
  ].some(value => String(value).toLowerCase().includes(query)));

  $("news-table").innerHTML = filtered.length ? filtered.slice(0, 300).map(row => `
    <tr>
      <td title="${safe(field(row, "title", "judul"))}">${safe(field(row, "title", "judul"))}</td>
      <td>${safe(field(row, "source", "sumber"))}</td>
      <td>${safe(field(row, "tanggal_wib", "published_at_wib", "published_at", "date"))}</td>
      <td>${safe(field(row, "topic_name", "topicname", "topic_id", "topicid"))}</td>
      <td>${safe(field(row, "event_family_id", "eventfamilyid"))}</td>
      <td>${safe(field(row, "assignment_status", "event_status", "topic_status"))}</td>
    </tr>
  `).join("") : '<tr><td colspan="6" class="empty-cell">Tidak ada artikel yang cocok atau data belum tersedia.</td></tr>';

  setText("news-count", `${number(filtered.length)} artikel cocok · maksimum 300 ditampilkan`);
}

async function loadDashboard() {
  if (state.loading) return;
  state.loading = true;

  const refresh = $("refresh-button");
  if (refresh) {
    refresh.disabled = true;
    refresh.classList.add("is-loading");
  }

  setText("connection-label", "Memuat data...");
  try {
    const [health, status, summary, topics, evolution, events, news] = await Promise.all([
      getJSON("/api/health"),
      getJSON("/api/status"),
      getJSON("/api/summary"),
      getJSON("/api/topics"),
      getJSON("/api/topic-evolution"),
      getJSON("/api/events"),
      getJSON("/api/news?limit=500")
    ]);

    setText("connection-label", health.status === "ok" ? "API terhubung" : "API bermasalah");
    setText("api-state", health.status === "ok" ? "Terhubung" : "Bermasalah");

    animateNumber($("stat-articles"), summary.article_count);
    animateNumber($("stat-topics"), summary.topic_count);
    animateNumber($("stat-families"), summary.event_family_count);
    animateNumber($("stat-subevents"), summary.subevent_count);

    setText("stat-families", number(summary.event_family_count));
    setText("stat-subevents", number(summary.subevent_count));
    setText("latest-date", summary.latest_data_date || "Belum tersedia");
    setText("database-state", status.database_available ? "Tersedia" : "Belum tersedia");

    const available = Object.values(status.files || {}).filter(item => item.available).length;
    setText("file-state", `${available}/7 file tersedia`);

    setText("dataset-latest-date", summary.latest_data_date || "Belum tersedia");
    setText("dataset-database", status.database_available ? "Tersedia" : "Belum tersedia");
    setText("dataset-files", `${available}/7 file tersedia`);

    const updatedAt = status.latest_file_modified_at
      ? new Date(status.latest_file_modified_at).toLocaleString("id-ID", {
          timeZone: "Asia/Jakarta",
          dateStyle: "medium",
          timeStyle: "short"
        }) + " WIB"
      : "Belum tersedia";

    setText("dataset-updated-at", updatedAt);

    state.topics = topics.items || [];
    state.evolution = evolution.items || [];

    renderTopics(state.topics);
    renderEvolution(state.evolution);
    renderEvents(events);
    renderNews(news.items || []);

    if (!status.ready) {
      showNotice("Menunggu data integrasi",
        "API aktif. Database dan file analisis belum tersedia di komputer ini. Tidak ada angka simulasi yang ditampilkan.");
    } else if (available < 7) {
      showNotice("Data belum lengkap",
        `${available} dari 7 file analisis ditemukan. Sebagian visualisasi mungkin belum tersedia.`);
    } else {
      showNotice("Data analisis berhasil dimuat",
        `Tanggal data terbaru: ${summary.latest_data_date || "belum diketahui"}. Data mengikuti snapshot yang tersedia, bukan berita real-time.`);
    }
  } catch (error) {
    setText("connection-label", "API tidak terhubung");
    setText("api-state", "Tidak terhubung");
    showNotice("Backend belum aktif",
      "Jalankan server FastAPI dan periksa koneksi lokal.");
    console.error("NewsScope:", error);
  } finally {
    state.loading = false;
    if (refresh) {
      refresh.disabled = false;
      refresh.classList.remove("is-loading");
    }
  }
}

function switchView(name) {
  if (!pages[name]) return;

  state.currentView = name;
  document.querySelectorAll(".view-section").forEach(element => {
    element.classList.toggle("active", element.id === `view-${name}`);
  });

  document.querySelectorAll(".nav-link").forEach(button => {
    const active = button.dataset.view === name;
    button.classList.toggle("active", active);
    button.setAttribute("aria-current", active ? "page" : "false");
  });

  setText("page-title", pages[name][0]);
  setText("page-description", pages[name][1]);
  setText("page-breadcrumb", pages[name][0]);

  $("sidebar")?.classList.remove("open");
}

function initializeDashboard() {
  document.querySelectorAll("[data-view]").forEach(button => {
    button.addEventListener("click", () => switchView(button.dataset.view));
});

  $("refresh-button")?.addEventListener("click", loadDashboard);

  $("menu-toggle")?.addEventListener("click", () => {
    $("sidebar")?.classList.toggle("open");
  });

  $("news-search")?.addEventListener("input", () => renderNews(state.news));

  loadDashboard();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initializeDashboard);
} else {
  initializeDashboard();
}
