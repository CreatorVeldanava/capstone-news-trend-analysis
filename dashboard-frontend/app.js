"use strict";

const API = "";
const $ = (id) => document.getElementById(id);

const state = {
  topics: [],
  evolution: [],
  families: [],
  subevents: [],
  news: [],
  newsOffset: 0,
  newsLimit: 50,
  newsFilteredTotal: 0,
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

  if (heading && paragraph) {
    heading.textContent = title;
    paragraph.textContent = message;
    return;
  }

  // Struktur HTML saat ini menggunakan span, bukan strong dan p.
  const textElement = notice.querySelector(
    "span:not(.notice-icon)"
  );

  if (textElement) {
    textElement.textContent = `${title}: ${message}`;
  }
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

function displayTopicName(row) {
  return String(topicName(row) || "")
    .replace(/^\s*-?\d+_/, "")
    .replace(/_/g, " ")
    .replace(/\s+/g, " ")
    .trim() || `Topik ${topicId(row)}`;
}

function formatMetric(value) {
  return numeric(value).toLocaleString("id-ID", {
    maximumFractionDigits: 2
  });
}

function renderTopics(rows) {
  const body = $("topics-table");
  const ranking = $("top-topics");
  const totalLabel = $("topic-total-label");

  if (!body || !ranking) return;

  if (!rows.length) {
    body.innerHTML =
      '<tr><td colspan="9" class="empty-cell">Data topik historis belum tersedia.</td></tr>';
    ranking.innerHTML = emptyState("Belum ada data topik.");
    if (totalLabel) totalLabel.textContent = "0 TOPIK";
    return;
  }

  const sorted = [...rows].sort((a, b) =>
    articleCount(b) - articleCount(a)
  );

  if (totalLabel) {
    totalLabel.textContent = `${number(sorted.length)} TOPIK HISTORIS`;
  }

  body.innerHTML = sorted.map(row => {
    const name = displayTopicName(row);
    const peakDate = field(row, "peak_date", "peakdate");
    const peakCount = field(row, "peak_article_count", "peakarticlecount");

    return `
      <tr>
        <td>${safe(topicId(row))}</td>
        <td class="topic-name-cell" title="${safe(topicName(row))}">
          ${safe(name)}
        </td>
        <td>${number(articleCount(row))}</td>
        <td>${number(field(row, "active_days", "activedays", "days_active"))}</td>
        <td>${number(field(row, "source_count", "sourcecount"))}</td>
        <td>${formatMetric(field(row, "average_articles_per_active_day", "averagearticlesperactiveday"))}</td>
        <td>${safe(peakDate)} · ${number(peakCount)} artikel</td>
        <td>${safe(field(row, "first_seen", "firstseen", "first_date"))}</td>
        <td>${safe(field(row, "last_seen", "lastseen", "last_date"))}</td>
      </tr>
    `;
  }).join("");

  const top = sorted.slice(0, 7);
  const max = Math.max(1, ...top.map(articleCount));

  ranking.innerHTML = top.map((row, index) => `
    <div class="ranking-item" style="--rank-delay:${index * 70}ms">
      <span class="rank-number">${String(index + 1).padStart(2, "0")}</span>
      <div class="rank-content">
        <div class="rank-name" title="${safe(topicName(row))}">
          ${safe(displayTopicName(row))}
        </div>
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
  const selector = $("topic-selector");

  if (!body) return;

  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="6" class="empty-cell">Data evolusi belum tersedia.</td></tr>';
    ["evolution-chart", "evolution-detail-chart"].forEach(id => {
      const host = $(id);
      if (host) host.innerHTML = emptyState("Data Topic Tracking belum tersedia.");
    });
    return;
  }

  const sorted = [...rows].sort((a, b) =>
    String(field(a, "tanggal", "date")).localeCompare(
      String(field(b, "tanggal", "date"))
    )
  );

  const cleanTopicName = row => {
    const raw = String(topicName(row) || "");
    return raw
      .replace(/^\s*-?\d+_/, "")
      .replace(/_/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  };

  // Siapkan pilihan topik dari ringkasan topic modeling.
  const topicSource = state.topics.length ? state.topics : sorted;
  const topicMap = new Map();

  topicSource.forEach(row => {
    const id = String(topicId(row));
    if (!id || id === "undefined") return;

    if (!topicMap.has(id)) {
      topicMap.set(id, {
        id,
        name: cleanTopicName(row) || `Topik ${id}`
      });
    }
  });

  const topicOptions = [...topicMap.values()].sort((a, b) => {
    const numberA = Number(a.id);
    const numberB = Number(b.id);

    if (Number.isFinite(numberA) && Number.isFinite(numberB)) {
      return numberA - numberB;
    }
    return a.id.localeCompare(b.id);
  });

  if (selector) {
    const previousValue = selector.value;
    selector.innerHTML = topicOptions.map(topic =>
      `<option value="${safe(topic.id)}">${safe(topic.id)} · ${safe(topic.name)}</option>`
    ).join("");

    if (topicOptions.some(topic => topic.id === previousValue)) {
      selector.value = previousValue;
    } else if (topicOptions.length) {
      selector.value = topicOptions[0].id;
    }
  }

  const selectedTopicId = selector?.value ||
    (topicOptions.length ? topicOptions[0].id : "");

  const selectedTopic = topicOptions.find(
    topic => topic.id === selectedTopicId
  );

  const range = $("chart-date-range")?.value || "all";
  const latestDate = String(
    field(sorted[sorted.length - 1], "tanggal", "date") || ""
  );

  let cutoffDate = "";

  if ((range === "7" || range === "30") && latestDate) {
    const cutoff = new Date(`${latestDate}T00:00:00Z`);
    cutoff.setUTCDate(cutoff.getUTCDate() - (Number(range) - 1));
    cutoffDate = cutoff.toISOString().slice(0, 10);
  }

  const inSelectedRange = date =>
    !cutoffDate || date >= cutoffDate;

  // -------------------------------------------------------
  // Overview: total aktivitas seluruh topik per tanggal.
  // -------------------------------------------------------
  const totals = new Map();

  sorted.forEach(row => {
    const date = String(field(row, "tanggal", "date") || "");
    if (!date || !inSelectedRange(date)) return;

    if (!totals.has(date)) {
      totals.set(date, {
        date,
        count: 0,
        topics: new Set(),
        sources: new Set()
      });
    }

    const item = totals.get(date);
    item.count += articleCount(row);

    const name = cleanTopicName(row);
    if (name) item.topics.add(name);

    String(field(row, "sources", "source") || "")
      .split(/[,;|]/)
      .map(value => value.trim())
      .filter(Boolean)
      .forEach(source => item.sources.add(source));
  });

  const overviewPoints = [...totals.values()]
    .sort((a, b) => a.date.localeCompare(b.date))
    .map(item => ({
      date: item.date,
      count: item.count,
      topics: [...item.topics],
      sources: [...item.sources]
    }));

  drawLineChart(overviewPoints, "evolution-chart");

  // -------------------------------------------------------
  // Detail: satu topik terpilih, bukan gabungan semua topik.
  // Jumlah artikel dan sumber dihitung dari data Topic Tracking.
  const selectedRows = sorted.filter(row =>
    String(topicId(row)) === selectedTopicId
  );

  const dailyCounts = new Map();
  const dailySources = new Map();

  selectedRows.forEach(row => {
    const date = String(field(row, "tanggal", "date") || "");
    if (!date) return;

    dailyCounts.set(
      date,
      (dailyCounts.get(date) || 0) + articleCount(row)
    );

    if (!dailySources.has(date)) {
      dailySources.set(date, new Set());
    }

    const sourceValue = field(row, "sources", "source");
    String(sourceValue || "")
      .split(/[,;|]/)
      .map(value => value.trim())
      .filter(Boolean)
      .forEach(source => dailySources.get(date).add(source));
  });

  // Isi tanggal tanpa artikel dengan nol agar garis waktu utuh.
  const allDates = sorted
    .map(row => String(field(row, "tanggal", "date") || ""))
    .filter(Boolean);

  const uniqueDates = [...new Set(allDates)].sort();

  const detailPoints = uniqueDates
    .filter(inSelectedRange)
    .map(date => ({
      date,
      count: dailyCounts.get(date) || 0,
      topics: selectedTopic ? [selectedTopic.name] : [],
      sources: [...(dailySources.get(date) || new Set())]
    }));

  if (selectedTopic) {
    drawLineChart(detailPoints, "evolution-detail-chart");
  } else {
    const host = $("evolution-detail-chart");
    if (host) {
      host.innerHTML = emptyState("Pilihan topik belum tersedia.");
    }
  }

  // Tabel mengikuti topik dan rentang tanggal yang dipilih.
  const tableRows = selectedRows.filter(row =>
    inSelectedRange(String(field(row, "tanggal", "date") || ""))
  );

  if (!tableRows.length) {
    body.innerHTML = '<tr><td colspan="6" class="empty-cell">Tidak ada catatan untuk topik dan rentang tanggal ini.</td></tr>';
    return;
  }

  body.innerHTML = tableRows.slice(0, 500).map(row => `
    <tr>
      <td>${safe(field(row, "tanggal", "date"))}</td>
      <td>${safe(topicId(row))}</td>
      <td>${safe(cleanTopicName(row))}</td>
      <td>${number(articleCount(row))}</td>
      <td>${number(field(row, "unique_sources", "uniquesources", "source_count"))}</td>
      <td>${safe(field(row, "topic_share_pct", "topicsharepct", "topic_share"))}%</td>
    </tr>
  `).join("");
}

function drawLineChart(points, targetId = "evolution-chart") {
  const host = $(targetId);
  if (!host) return;

  if (!points.length) {
    host.innerHTML = emptyState("Tidak ada aktivitas pada rentang tanggal ini.");
    return;
  }

  const width = 760;
  const height = 300;
  const left = 58;
  const right = 25;
  const top = 28;
  const bottom = 52;

  const max = Math.max(1, ...points.map(point => point.count));
  const x = index =>
    left + index * (width - left - right) / Math.max(1, points.length - 1);
  const y = value =>
    height - bottom - (value / max) * (height - top - bottom);

  const coords = points.map((point, index) => [x(index), y(point.count)]);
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

  const labelIndexes = [
    0,
    Math.floor((points.length - 1) / 2),
    points.length - 1
  ].filter((value, index, array) => array.indexOf(value) === index);

  const labels = labelIndexes.map(index => `
    <text x="${x(index)}" y="${height-15}" text-anchor="middle"
      fill="currentColor" opacity=".65" font-size="11">${safe(points[index].date)}</text>
  `).join("");

  const dots = coords.map((point, index) => `
    <circle class="chart-point" data-index="${index}"
      cx="${point[0]}" cy="${point[1]}" r="5"
      fill="#D9B66F" stroke="#fff" stroke-width="2"
      tabindex="0" role="button"
      aria-label="${safe(points[index].date)}: ${number(points[index].count)} artikel"/>
  `).join("");

  host.innerHTML = `
    <div class="chart-tooltip" role="status" aria-live="polite"></div>
    <svg class="animated-chart" viewBox="0 0 ${width} ${height}"
      role="img" aria-label="Jumlah artikel per tanggal berdasarkan Topic Tracking">
      <defs>
        <linearGradient id="${targetId}-gradient" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#D9B66F" stop-opacity=".30"/>
          <stop offset="100%" stop-color="#D9B66F" stop-opacity="0"/>
        </linearGradient>
      </defs>
      ${grid}
      <polygon points="${area}" fill="url(#${targetId}-gradient)"/>
      <polyline class="chart-line" points="${line}" fill="none"
        stroke="#C49A52" stroke-width="3" stroke-linecap="round"
        stroke-linejoin="round"/>
      ${dots}
      ${labels}
    </svg>
  `;

  const tooltip = host.querySelector(".chart-tooltip");
  const circles = host.querySelectorAll(".chart-point");

  const showTooltip = (circle, event) => {
    const point = points[Number(circle.dataset.index)];
    if (!point || !tooltip) return;

    const topicNames = [...point.topics];
    const sourceNames = [...point.sources];

    tooltip.innerHTML = `
      <strong>${safe(point.date)}</strong>
      <span>${number(point.count)} artikel</span>
      <span>${number(topicNames.length)} topik aktif</span>
      <span>${number(sourceNames.length)} sumber berita</span>
      <small>${safe(sourceNames.join(", ") || "Sumber tidak tercatat")}</small>
    `;

    tooltip.classList.add("is-visible");

    if (event && Number.isFinite(event.clientX)) {
      const rect = host.getBoundingClientRect();
      const leftPosition = Math.max(
        8,
        Math.min(event.clientX - rect.left + 12, rect.width - tooltip.offsetWidth - 8)
      );
      const topPosition = Math.max(4, event.clientY - rect.top - tooltip.offsetHeight - 12);

      tooltip.style.left = `${leftPosition}px`;
      tooltip.style.top = `${topPosition}px`;
    }
  };

  circles.forEach(circle => {
    circle.addEventListener("mouseenter", event => showTooltip(circle, event));
    circle.addEventListener("mousemove", event => showTooltip(circle, event));
    circle.addEventListener("focus", () => showTooltip(circle, null));
    circle.addEventListener("mouseleave", () => tooltip.classList.remove("is-visible"));
    circle.addEventListener("blur", () => tooltip.classList.remove("is-visible"));
  });
}

function renderEvents(data) {
  const families = data.families || [];
  const subevents = data.subevents || [];
  const daily = [...(data.daily || [])].sort((a, b) =>
    String(field(a, "tanggal", "date")).localeCompare(
      String(field(b, "tanggal", "date"))
    )
  );
  const topicEvents = data.topic_events || [];

  state.families = families;
  state.subevents = subevents;
  state.events = data;

  const sumField = (rows, key) => rows.reduce(
    (total, row) => total + numeric(field(row, key)),
    0
  );

  const totalArticles = sumField(topicEvents, "total_articles");
  const evaluated = sumField(topicEvents, "event_tracking_evaluated");
  const familyArticles = sumField(topicEvents, "family_articles");
  const subeventArticles = sumField(topicEvents, "subevent_articles");

  const notEvaluated = Math.max(0, totalArticles - evaluated);
  const candidateWithoutFamily = Math.max(0, evaluated - familyArticles);

  setText("event-family-total", number(families.length));
  setText("event-subevent-total", number(subevents.length));
  setText("event-evaluated-total", number(evaluated));
  setText("event-family-article-total", number(familyArticles));

  setText(
    "event-scope-note",
    `Cakupan snapshot: ${number(totalArticles)} artikel historis. ` +
    `${number(evaluated)} artikel dievaluasi; ` +
    `${number(candidateWithoutFamily)} kandidat belum masuk family; ` +
    `${number(notEvaluated)} artikel belum dievaluasi Event Tracking.`
  );

  // Tabel event family
  $("events-table").innerHTML = families.length
    ? [...families]
        .sort((a, b) =>
          numeric(field(b, "article_count")) -
          numeric(field(a, "article_count"))
        )
        .map(row => `
          <tr>
            <td>${safe(field(row, "event_family_id", "eventfamilyid", "family_id"))}</td>
            <td>${number(field(row, "article_count", "articlecount"))}</td>
            <td>${number(field(row, "subevent_count", "subeventcount"))}</td>
            <td>${number(field(row, "topic_count", "topiccount"))}</td>
            <td>${number(field(row, "sources", "source_count"))}</td>
            <td>${safe(field(row, "first_date", "firstdate"))}</td>
            <td>${safe(field(row, "last_date", "lastdate"))}</td>
          </tr>
        `).join("")
    : '<tr><td colspan="7" class="empty-cell">Data event family belum tersedia.</td></tr>';

  // Tabel sub-event
  $("subevents-table").innerHTML = subevents.length
    ? [...subevents]
        .sort((a, b) =>
          numeric(field(b, "article_count")) -
          numeric(field(a, "article_count"))
        )
        .map(row => `
          <tr>
            <td>${safe(field(row, "event_family_id", "eventfamilyid", "family_id"))}</td>
            <td>${safe(field(row, "subevent_id", "subeventid"))}</td>
            <td>${number(field(row, "article_count", "articlecount"))}</td>
            <td>${number(field(row, "topic_count", "topiccount"))}</td>
            <td>${number(field(row, "sources", "source_count"))}</td>
            <td>${safe(field(row, "first_date", "firstdate"))}</td>
            <td>${safe(field(row, "last_date", "lastdate"))}</td>
          </tr>
        `).join("")
    : '<tr><td colspan="7" class="empty-cell">Data sub-event belum tersedia.</td></tr>';

  // Grafik ringkas Overview: artikel dalam event family
  const overviewHost = $("event-chart");
  if (overviewHost) {
    const latest = daily.slice(-12);
    const maxFamily = Math.max(
      1,
      ...latest.map(row => numeric(field(row, "family_articles")))
    );

    overviewHost.innerHTML = latest.length
      ? latest.map(row => {
          const value = numeric(field(row, "family_articles"));
          const date = String(field(row, "tanggal", "date") || "");
          const width = value / maxFamily * 100;

          return `
            <div class="event-bar-row">
              <div>
                <div class="event-bar-name">${safe(date)}</div>
                <div class="event-bar-track">
                  <span style="width:${width}%"></span>
                </div>
              </div>
              <div class="event-bar-value">${number(value)}</div>
            </div>
          `;
        }).join("")
      : '<div class="empty-placeholder">Data event harian belum tersedia.</div>';
  }

  // Grafik detail Event Tracking: tiga metrik terpisah
  const detailHost = $("event-timeline-chart");

  if (detailHost) {
    const metrics = [
      {
        key: "event_candidate_articles",
        label: "Kandidat event"
      },
      {
        key: "family_articles",
        label: "Artikel dalam family"
      },
      {
        key: "subevent_articles",
        label: "Artikel dalam sub-event"
      }
    ];

    const maxValue = Math.max(
      1,
      ...daily.flatMap(row =>
        metrics.map(metric => numeric(field(row, metric.key)))
      )
    );

    detailHost.innerHTML = daily.length
      ? daily.map(row => {
          const date = String(field(row, "tanggal", "date") || "");

          const bars = metrics.map(metric => {
            const value = numeric(field(row, metric.key));
            const width = value / maxValue * 100;

            return `
              <div class="event-timeline-metric">
                <span class="event-timeline-label">${metric.label}</span>
                <div class="event-timeline-track">
                  <span style="width:${width}%"></span>
                </div>
                <strong>${number(value)}</strong>
              </div>
            `;
          }).join("");

          return `
            <div class="event-timeline-row">
              <div class="event-timeline-date">${safe(date)}</div>
              <div class="event-timeline-bars">${bars}</div>
            </div>
          `;
        }).join("")
      : '<div class="empty-placeholder">Data perkembangan event belum tersedia.</div>';
  }
}


function renderNews(rows) {
  state.news = Array.isArray(rows) ? rows : [];
  const table = $("news-table");
  if (!table) return;

  table.innerHTML = state.news.length
    ? state.news.map(row => {
        const title = field(row, "title", "judul");
        const source = field(row, "source", "sumber");
        const date = field(row, "published_at_wib", "tanggal_wib", "published_at", "date");
        const historicalTopic = field(row, "topic_name");
        const predictedTopic = field(row, "predicted_topic_name");
        const analysisStatus = field(row, "analysis_status", "classifier_status", "assignment_status", "event_status", "topic_status");

        let topicLabel = "Belum dianalisis";
        if (historicalTopic && historicalTopic !== "Belum dianalisis") {
          topicLabel = historicalTopic;
        } else if (predictedTopic) {
          topicLabel = `Kandidat: ${predictedTopic}`;
        }

        const statusLabel = analysisStatus ||
          (predictedTopic ? "Prediksi classifier — status belum tersedia" : "Belum dianalisis");

        return `<tr>
          <td title="${safe(title)}">${safe(title)}</td>
          <td>${safe(source)}</td>
          <td>${safe(date)}</td>
          <td>${safe(topicLabel)}</td>
          <td>${safe(field(row, "event_family_id", "eventfamilyid"))}</td>
          <td>${safe(statusLabel)}</td>
        </tr>`;
      }).join("")
    : '<tr><td colspan="6" class="empty-cell">Tidak ada artikel yang cocok dengan filter.</td></tr>';

  const total = state.newsFilteredTotal;
  const start = total ? state.newsOffset + 1 : 0;
  const end = Math.min(state.newsOffset + state.news.length, total);
  setText("news-count", `${number(total)} artikel cocok · menampilkan ${number(start)}–${number(end)}`);

  const page = Math.floor(state.newsOffset / state.newsLimit) + 1;
  const pages = Math.max(1, Math.ceil(total / state.newsLimit));
  setText("news-page-info", `Halaman ${number(page)} dari ${number(pages)}`);

  if ($("news-prev")) $("news-prev").disabled = state.newsOffset <= 0;
  if ($("news-next")) $("news-next").disabled =
    state.newsOffset + state.news.length >= total;
}

async function loadNews() {
  const params = new URLSearchParams({
    limit: String(state.newsLimit),
    offset: String(state.newsOffset)
  });

  const filters = [
    ["q", $("news-search")?.value.trim()],
    ["date_from", $("news-date-from")?.value],
    ["date_to", $("news-date-to")?.value],
    ["weekday", $("news-weekday")?.value],
    ["time_from", $("news-time-from")?.value],
    ["time_to", $("news-time-to")?.value]
  ];

  filters.forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      params.set(key, value);
    }
  });

  setText("news-count", "Memuat artikel...");
  const result = await getJSON(`/api/news?${params.toString()}`);
  state.newsFilteredTotal = Number(result.filtered_total ?? result.total ?? 0);
  renderNews(result.items || []);
}

function applyNewsFilters() {
  state.newsOffset = 0;
  loadNews().catch(error => {
    setText("news-count", "Gagal memuat artikel. Periksa koneksi API.");
    console.error("News Explorer:", error);
  });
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
    const [health, status, summary, topics, evolution, events] = await Promise.all([
      getJSON("/api/health"),
      getJSON("/api/status"),
      getJSON("/api/summary"),
      getJSON("/api/topics"),
      getJSON("/api/topic-evolution"),
      getJSON("/api/events")
    ]);

    setText("connection-label", health.status === "ok" ? "API terhubung" : "API bermasalah");
    setText("api-state", health.status === "ok" ? "Terhubung" : "Bermasalah");

    animateNumber($("stat-articles"), summary.article_count);
    animateNumber($("stat-topics"), summary.topic_count);
    animateNumber($("stat-families"), summary.event_family_count);
    animateNumber($("stat-subevents"), summary.subevent_count);

    setText("stat-families", number(summary.event_family_count));
    setText("stat-subevents", number(summary.subevent_count));
    setText("latest-date", summary.latest_analysis_date || "Belum tersedia");
    setText("database-state", status.database_available ? "Tersedia" : "Belum tersedia");

    const fileEntries = Object.values(status.files || {});
    const available = fileEntries.filter(item => item.available).length;
    const totalFiles = fileEntries.length;
    setText("file-state", `${available}/${totalFiles} file tersedia`);

    setText("dataset-latest-date", summary.latest_data_date || "Belum tersedia");
    setText("dataset-historical-count", number(summary.historical_analysis_article_count));
    setText("dataset-unanalysed-count", number(summary.unanalysed_article_count));
    setText("dataset-classifier-count", number(summary.classifier_prediction_article_count));
    setText("dataset-classifier-review-count", number(summary.classifier_review_article_count));

    const databaseFetchedAt = summary.database_latest_fetched_at
      ? new Date(summary.database_latest_fetched_at).toLocaleString("id-ID", {
          timeZone: "Asia/Jakarta",
          dateStyle: "medium",
          timeStyle: "short"
        }) + " WIB"
      : "Belum tersedia";

    setText("dataset-db-fetched-at", databaseFetchedAt);
    setText("dataset-database", status.database_available ? "Tersedia" : "Belum tersedia");
    setText("dataset-files", `${available}/${totalFiles} file tersedia`);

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
    await loadNews().catch(error => console.error("News Explorer:", error));
    const refreshedAt = new Date().toLocaleString("id-ID", {
      timeZone: "Asia/Jakarta",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit"
    });
    setText("last-refresh", `Diperbarui ${refreshedAt} WIB`);

    if (!status.ready) {
      showNotice("Menunggu data integrasi",
        "API aktif. Database dan file analisis belum tersedia di komputer ini. Tidak ada angka simulasi yang ditampilkan.");
    } else if (available < totalFiles) {
      showNotice("Data belum lengkap",
        `${available} dari ${totalFiles} file analisis ditemukan. Sebagian visualisasi mungkin belum tersedia.`);
    } else {
      showNotice("Data berita dan analisis berhasil dimuat",
        `Analisis topik historis tersedia hingga ${summary.latest_analysis_date || "tanggal belum diketahui"}. Berita terbaru dalam database terbit hingga ${summary.latest_data_date || "tanggal belum diketahui"}. Database mencakup ${number(summary.article_count)} artikel, dengan ${number(summary.unanalysed_article_count)} artikel yang belum dianalisis. Berita dikumpulkan secara berkala melalui RSS dan tampilan dashboard diperbarui otomatis.`);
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

  $("news-apply")?.addEventListener("click", applyNewsFilters);

  $("news-search")?.addEventListener("keydown", event => {
    if (event.key === "Enter") applyNewsFilters();
  });

  $("news-reset")?.addEventListener("click", () => {
    ["news-search", "news-date-from", "news-date-to",
     "news-weekday", "news-time-from", "news-time-to"].forEach(id => {
      const element = $(id);
      if (element) element.value = "";
    });
    applyNewsFilters();
  });

  $("news-prev")?.addEventListener("click", () => {
    state.newsOffset = Math.max(0, state.newsOffset - state.newsLimit);
    loadNews().catch(error => console.error("News Explorer:", error));
  });

  $("news-next")?.addEventListener("click", () => {
    if (state.newsOffset + state.news.length < state.newsFilteredTotal) {
      state.newsOffset += state.newsLimit;
      loadNews().catch(error => console.error("News Explorer:", error));
    }
  });
  $("chart-date-range")?.addEventListener("change", () => {
    renderEvolution(state.evolution || []);
  });

  $("topic-selector")?.addEventListener("change", () => {
    renderEvolution(state.evolution || []);
  });

  loadDashboard();

  // Refresh API setiap 60 detik selama tab browser aktif.
  window.setInterval(() => {
    if (!document.hidden) {
      loadDashboard();
    }
  }, 60000);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initializeDashboard);
} else {
  initializeDashboard();
}
