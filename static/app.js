"use strict";

const $ = (id) => document.getElementById(id);
const config = {
  dashboard: {
    title: "Dashboard",
  },
  alat: {
    title: "Data Alat",
    single: "Alat",
    description: "Satu baris mewakili satu unit fisik.",
    columns: ["ID", "Nama alat", "Kategori", "Kondisi", "Ketersediaan", "Aksi"],
  },
  peminjam: {
    title: "Data Peminjam",
    single: "Peminjam",
    columns: ["ID", "Nama peminjam", "NIM", "Email", "Aksi"],
  },
  peminjaman: {
    title: "Peminjaman",
    single: "Peminjaman",
    columns: [
      "ID",
      "Alat",
      "Peminjam",
      "Tanggal pinjam",
      "Rencana kembali",
      "Status",
      "Aksi",
    ],
  },
};
let page = "dashboard";
let records = [];
let modal = null;
let deletion = null;
let loadSequence = 0;
let toastTimer;
let recordOpening = false;
let formPending = false;
let deletePending = false;
let navigationVersion = 0;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function icon(name) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  svg.classList.add("icon");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const use = document.createElementNS(namespace, "use");
  use.setAttribute("href", `/static/icons.svg#${name}`);
  svg.append(use);
  return svg;
}

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...options.headers },
    });
  } catch {
    throw new Error(
      "Server tidak dapat dihubungi. Pastikan server PinjamLab masih berjalan.",
    );
  }
  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error("Respons server tidak valid. Muat ulang halaman.");
  }
  if (response.status === 401) {
    window.location.assign("/login");
  }
  if (!response.ok)
    throw new Error(result.error || "Permintaan gagal. Silakan coba lagi.");
  return result;
}

$("logout-button")?.addEventListener("click", async () => {
  const button = $("logout-button");
  button.disabled = true;
  try {
    await api("auth/logout", { method: "POST" });
    window.location.assign("/login");
  } catch (error) {
    notify(error.message);
    button.disabled = false;
  }
});

function notify(message) {
  clearTimeout(toastTimer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => {
    $("toast").hidden = true;
  }, 4000);
}

function badge(status) {
  const color =
    {
      Tersedia: "green",
      Baik: "green",
      Dipinjam: "blue",
      Dikembalikan: "gray",
      Perawatan: "amber",
    }[status] || "gray";
  return el("span", status, `badge ${color}`);
}

function dateLabel(value) {
  return new Intl.DateTimeFormat("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date(`${value}T12:00:00`));
}

function todayInLab() {
  const parts = new Intl.DateTimeFormat("id-ID", {
    timeZone: document.body.dataset.labTimeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const { year, month, day } = Object.fromEntries(
    parts.map(({ type, value }) => [type, value]),
  );
  return [year, month, day].join("-");
}

function cell(row, value, className) {
  const td = el("td", typeof value === "string" ? value : undefined, className);
  if (value instanceof Node) td.append(value);
  row.append(td);
  return td;
}

function emptyRow(body, columns, searching = false) {
  const row = el("tr");
  const td = el("td", undefined, "empty-cell");
  td.colSpan = columns;
  td.append(
    el("strong", searching ? "Tidak ada hasil yang cocok" : "Belum ada data"),
    el(
      "span",
      searching
        ? "Coba kata kunci atau filter lain."
        : "Gunakan tombol tambah untuk membuat data pertama.",
    ),
  );
  row.append(td);
  body.append(row);
}

function rowAction(action, title, id) {
  const button = el("button", title, `action-button ${action}`);
  button.type = "button";
  button.dataset.action = action;
  button.dataset.id = id;
  button.setAttribute("aria-label", `${title} ${id}`);
  return button;
}

function rowActions(record) {
  const wrap = el("div", undefined, "row-actions");
  for (const [action, title] of [
    ["detail", "Lihat"],
    ["edit", "Ubah"],
    ["delete", "Hapus"],
  ]) {
    wrap.append(rowAction(action, title, record.id));
  }
  return wrap;
}

function renderList() {
  const query = $("search").value.trim().toLocaleLowerCase("id");
  const status = $("status-filter").value;
  const visible = records.filter(
    (r) =>
      Object.values(r).some((v) =>
        String(v).toLocaleLowerCase("id").includes(query),
      ) &&
      (!status || r.status === status),
  );
  const head = el("tr");
  config[page].columns.forEach((name) => {
    const header = el("th", name);
    header.scope = "col";
    head.append(header);
  });
  $("table-head").replaceChildren(head);
  const body = $("table-body");
  body.replaceChildren();
  visible.forEach((r) => {
    const row = el("tr");
    cell(row, r.id);
    if (page === "alat") {
      cell(row, r.nama, "cell-main");
      cell(row, r.kategori);
      cell(row, badge(r.kondisi));
      cell(row, badge(r.status));
    } else if (page === "peminjam") {
      cell(row, r.nama, "cell-main");
      cell(row, r.nim);
      cell(row, r.email);
    } else {
      cell(row, r.alat_nama, "cell-main");
      const person = el("span", r.peminjam_nama);
      person.append(el("span", r.peminjam_nim, "cell-sub"));
      cell(row, person);
      cell(row, dateLabel(r.tanggal_pinjam));
      cell(row, dateLabel(r.tanggal_kembali_rencana));
      cell(row, badge(r.status));
    }
    cell(row, rowActions(r));
    body.append(row);
  });
  if (!visible.length)
    emptyRow(body, config[page].columns.length, Boolean(query || status));
  $("result-count").textContent = `${visible.length} data`;
}

function renderDashboard(data) {
  const stats = [
    ["Total alat", data.total_alat, "#alat", "box"],
    ["Alat tersedia", data.alat_tersedia, "#alat?status=Tersedia", "available"],
    ["Peminjaman aktif", data.peminjaman_aktif, "#peminjaman?status=Dipinjam", "clipboard"],
    ["Total peminjam", data.total_peminjam, "#peminjam", "users"],
  ];
  $("stats-grid").replaceChildren(
    ...stats.map(([title, total, href, symbol]) => {
      const card = el("a", undefined, "stat-card");
      card.href = href;
      const label = el("span", undefined, "stat-title");
      const arrow = icon("right-arrow");
      arrow.classList.add("stat-arrow");
      label.append(icon(symbol), title, arrow);
      card.append(
        label,
        el("strong", String(total), "stat-number"),
      );
      return card;
    }),
  );
  const body = $("recent-body");
  body.replaceChildren();
  data.terbaru.forEach((r) => {
    const row = el("tr");
    const detailLink = el("a", r.id, "text-link");
    detailLink.href = `#peminjaman?cari=${encodeURIComponent(r.id)}`;
    cell(row, detailLink);
    cell(row, r.alat_nama, "cell-main");
    cell(row, r.peminjam_nama);
    cell(row, dateLabel(r.tanggal_pinjam));
    cell(row, badge(r.status));
    cell(row, rowAction("detail", "Lihat", r.id));
    body.append(row);
  });
  if (!data.terbaru.length) emptyRow(body, 6);
}

async function loadPage() {
  const sequence = ++loadSequence;
  $("load-error").hidden = true;
  $("loading-status").hidden = false;
  $("main").setAttribute("aria-busy", "true");
  try {
    const result = await api(page === "dashboard" ? "dashboard" : page);
    if (sequence !== loadSequence) return;
    if (page === "dashboard") renderDashboard(result.data);
    else {
      records = result.data;
      renderList();
    }
  } catch (error) {
    if (sequence !== loadSequence) return;
    $("load-error-text").textContent = error.message;
    $("load-error").hidden = false;
  } finally {
    if (sequence === loadSequence) {
      $("loading-status").hidden = true;
      $("main").setAttribute("aria-busy", "false");
    }
  }
}

function navigate() {
  navigationVersion += 1;
  const [requested, query = ""] = (location.hash.slice(1) || "dashboard").split(
    "?",
  );
  const params = new URLSearchParams(query);
  page = Object.hasOwn(config, requested) ? requested : "dashboard";
  const info = config[page];
  $("page-title").textContent = info.title;
  $("page-description").textContent = info.description || "";
  $("page-description").hidden = !info.description;
  $("add-button").replaceChildren(
    icon("plus"),
    el(
      "span",
      page === "dashboard" ? "Tambah Peminjaman" : `Tambah ${info.single}`,
    ),
  );
  $("dashboard-section").hidden = page !== "dashboard";
  $("list-section").hidden = page === "dashboard";
  document.querySelectorAll("[data-page]").forEach((link) => {
    const active = link.dataset.page === page;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  $("search").value = params.get("cari") || "";
  const searchLabel = page === "peminjaman" ? "Cari transaksi" : `Cari ${info.single?.toLowerCase() || "data"}`;
  $("search").placeholder = searchLabel + "…";
  $("search").setAttribute("aria-label", searchLabel);
  const statuses =
    page === "alat"
      ? ["Tersedia", "Dipinjam", "Perawatan"]
      : ["Dipinjam", "Dikembalikan"];
  $("status-filter").replaceChildren(
    new Option("Semua status", ""),
    ...statuses.map((s) => new Option(s, s)),
  );
  $("status-filter").hidden = page === "peminjam";
  $("status-filter").value =
    page !== "peminjam" && statuses.includes(params.get("status"))
      ? params.get("status")
      : "";
  records = [];
  if (page !== "dashboard") renderList();
  loadPage();
}

function makeField(name, label, value = "", options = {}) {
  const wrap = el("div", undefined, "field");
  const labelNode = el("label", label);
  labelNode.htmlFor = `field-${name}`;
  let control;
  if (options.choices) {
    control = el("select");
    control.append(new Option(`Pilih ${label.toLowerCase()}`, ""));
    options.choices.forEach((choice) => {
      const item =
        typeof choice === "string" ? { value: choice, label: choice } : choice;
      control.append(new Option(item.label, item.value));
    });
  } else {
    control = el("input");
    control.type = options.type || "text";
    if (options.maximumDate) control.max = options.maximumDate;
    if (options.maximum) control.maxLength = options.maximum;
    if (options.pattern) {
      control.pattern = options.pattern;
      control.title = "Gunakan 5 sampai 20 digit angka.";
      control.inputMode = "numeric";
    }
  }
  control.id = `field-${name}`;
  control.name = name;
  control.required = true;
  control.value = value;
  control.disabled = Boolean(options.readOnly);
  wrap.append(labelNode, control);
  if (options.hint) wrap.append(el("p", options.hint, "field-hint"));
  return wrap;
}

async function openRecord(mode, id = null) {
  if (recordOpening || formPending || deletePending) return;
  recordOpening = true;
  const version = navigationVersion;
  const entity = page === "dashboard" ? "peminjaman" : page;
  $("add-button").disabled = true;
  try {
    const record = id ? (await api(`${entity}/${id}`)).data : {};
    const readOnly = mode === "detail";
    const fields = [];
    if (entity === "alat") {
      fields.push(
        makeField("nama", "Nama alat", record.nama, { maximum: 100, readOnly }),
        makeField("kategori", "Kategori", record.kategori, {
          maximum: 60,
          readOnly,
        }),
        makeField("kondisi", "Kondisi", record.kondisi || "Baik", {
          choices: ["Baik", "Perawatan"],
          readOnly,
        }),
      );
      if (readOnly)
        fields.push(
          makeField("status", "Status ketersediaan", record.status, {
            readOnly,
          }),
        );
    } else if (entity === "peminjam") {
      fields.push(
        makeField("nama", "Nama peminjam", record.nama, {
          maximum: 100,
          readOnly,
        }),
        makeField("nim", "NIM", record.nim, {
          maximum: 20,
          pattern: "[0-9]{5,20}",
          readOnly,
        }),
        makeField("email", "Email", record.email, {
          type: "email",
          maximum: 120,
          readOnly,
        }),
      );
    } else {
      const [tools, people] = await Promise.all([api("alat"), api("peminjam")]);
      if (!tools.data.length || !people.data.length)
        throw new Error(
          "Tambahkan minimal satu alat dan satu peminjam sebelum mencatat transaksi.",
        );
      const localDate = todayInLab();
      fields.push(
        makeField("alat_id", "Alat", record.alat_id, {
          choices: tools.data.map((a) => ({
            value: a.id,
            label: `${a.nama} · ${a.id} (${a.status})`,
          })),
          readOnly,
          hint:
            mode === "create"
              ? "Untuk status Dipinjam, pilih alat yang tersedia."
              : mode === "edit"
                ? "Ganti alat hanya untuk memperbaiki pencatatan."
                : undefined,
        }),
        makeField("peminjam_id", "Peminjam", record.peminjam_id, {
          choices: people.data.map((p) => ({
            value: p.id,
            label: `${p.nama} · ${p.nim}`,
          })),
          readOnly,
        }),
        makeField(
          "tanggal_pinjam",
          "Tanggal pinjam",
          record.tanggal_pinjam || localDate,
          {
            type: "date",
            maximumDate: localDate,
            readOnly,
            hint: readOnly
              ? undefined
              : "Tanggal pinjam tidak boleh melewati hari ini.",
          },
        ),
        makeField(
          "tanggal_kembali_rencana",
          "Rencana kembali",
          record.tanggal_kembali_rencana || localDate,
          { type: "date", readOnly },
        ),
        makeField("status", "Status", record.status || "Dipinjam", {
          choices: ["Dipinjam", "Dikembalikan"],
          readOnly,
        }),
      );
    }
    if (version !== navigationVersion) return;
    modal = { entity, mode, id };
    $("form-fields").replaceChildren(...fields);
    $("dialog-title").textContent =
      `${{ create: "Tambah", edit: "Ubah", detail: "Detail" }[mode]} ${config[entity].single}${id ? ` (${id})` : ""}`;
    $("form-error").hidden = true;
    $("save-button").hidden = readOnly;
    $("cancel-dialog").textContent = readOnly ? "Tutup" : "Batal";
    $("record-dialog").showModal();
  } catch (error) {
    notify(error.message);
  } finally {
    recordOpening = false;
    $("add-button").disabled = false;
  }
}

function setFormPending(pending) {
  formPending = pending;
  $("save-button").disabled = pending;
  $("close-dialog").disabled = pending;
  $("cancel-dialog").disabled = pending;
  $("record-dialog").setAttribute("aria-busy", String(pending));
  $("form-fields")
    .querySelectorAll("input, select")
    .forEach((field) => {
      field.disabled = pending;
    });
}

function closeRecord() {
  if (!formPending) $("record-dialog").close();
}

$("record-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!modal || modal.mode === "detail" || formPending) return;
  const data = Object.fromEntries(new FormData(event.target));
  const target = modal;
  setFormPending(true);
  $("form-error").hidden = true;
  try {
    const result = await api(
      `${target.entity}${target.id ? `/${target.id}` : ""}`,
      { method: target.id ? "PUT" : "POST", body: JSON.stringify(data) },
    );
    $("record-dialog").close();
    notify(result.message);
    await loadPage();
  } catch (error) {
    $("form-error").textContent = error.message;
    $("form-error").hidden = false;
  } finally {
    setFormPending(false);
  }
});

$("table-body").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button || recordOpening || formPending || deletePending) return;
  if (button.dataset.action !== "delete") {
    openRecord(button.dataset.action, button.dataset.id);
    return;
  }
  const record = records.find((r) => r.id === button.dataset.id);
  if (!record) return;
  if (page === "peminjaman" && record.status === "Dipinjam") {
    notify("Catat pengembalian sebelum transaksi aktif dihapus.");
    return;
  }
  deletion = { entity: page, id: record.id };
  $("delete-description").textContent =
    page === "peminjaman"
      ? `Riwayat transaksi ${record.id} (${record.alat_nama}) akan dihapus. Tindakan ini tidak dapat dibatalkan.`
      : `${config[page].single} ${record.id} (${record.nama}) akan dihapus. Data yang masih digunakan oleh transaksi tidak dapat dihapus.`;
  $("delete-error").hidden = true;
  $("delete-dialog").showModal();
});

$("delete-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!deletion || deletePending) return;
  const target = deletion;
  deletePending = true;
  $("confirm-delete").disabled = true;
  $("cancel-delete").disabled = true;
  $("delete-dialog").setAttribute("aria-busy", "true");
  try {
    const result = await api(`${target.entity}/${target.id}`, {
      method: "DELETE",
    });
    $("delete-dialog").close();
    notify(result.message);
    await loadPage();
  } catch (error) {
    $("delete-error").textContent = error.message;
    $("delete-error").hidden = false;
  } finally {
    deletePending = false;
    $("confirm-delete").disabled = false;
    $("cancel-delete").disabled = false;
    $("delete-dialog").setAttribute("aria-busy", "false");
  }
});

$("recent-body").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action='detail']");
  if (button) openRecord("detail", button.dataset.id);
});
$("add-button").addEventListener("click", () => {
  if (page === "dashboard") {
    history.pushState(null, "", "#peminjaman");
    navigate();
  }
  openRecord("create");
});
$("close-dialog").addEventListener("click", closeRecord);
$("cancel-dialog").addEventListener("click", closeRecord);
$("cancel-delete").addEventListener("click", () => {
  if (!deletePending) $("delete-dialog").close();
});
$("record-dialog").addEventListener("cancel", (event) => {
  if (formPending) event.preventDefault();
});
$("delete-dialog").addEventListener("cancel", (event) => {
  if (deletePending) event.preventDefault();
});
document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  $("main").focus();
});
function updateListFilters() {
  renderList();
  const params = new URLSearchParams();
  const query = $("search").value.trim();
  if (query) params.set("cari", query);
  if (!$("status-filter").hidden && $("status-filter").value) {
    params.set("status", $("status-filter").value);
  }
  const queryString = params.toString();
  history.replaceState(
    null,
    "",
    `#${page}${queryString ? `?${queryString}` : ""}`,
  );
}

$("search").addEventListener("input", updateListFilters);
$("status-filter").addEventListener("change", updateListFilters);
$("retry-button").addEventListener("click", loadPage);
window.addEventListener("hashchange", navigate);
navigate();
