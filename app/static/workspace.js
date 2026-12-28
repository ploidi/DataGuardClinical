"use strict";

const $ = (id) => document.getElementById(id);
const PAGE = 12;
const severities = ["critical", "high", "medium", "low"];
const state = {
  view: "dashboard", defaults: [], rules: [], fields: [], run: null,
  findingsOffset: 0, selectedFile: null, comparison: null, comparisonOptions: new Map(),
};
const title = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const shortId = (id) => id.slice(0, 8);
const localDate = (timestamp) => new Intl.DateTimeFormat("en", {
  dateStyle: "medium", timeStyle: "short",
}).format(new Date(timestamp));

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function note(message = "", error = false) {
  const node = $("notice");
  node.textContent = message;
  node.hidden = !message;
  node.classList.toggle("error", error);
}

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "The request could not be completed.");
  }
  return response.json();
}

function post(path, body) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

function action(handler) {
  return async (event) => {
    event.preventDefault();
    const control = event.submitter || event.currentTarget;
    if (control.disabled) return;
    control.disabled = true;
    note();
    try {
      await handler(event);
    } catch (error) {
      note(error.message, true);
    } finally {
      control.disabled = false;
    }
  };
}

function setOptions(node, entries, placeholder) {
  const first = new Option(placeholder, "");
  node.replaceChildren(first, ...entries.map(([value, label]) => new Option(label, value)));
}

function setView(name) {
  state.view = name;
  document.querySelectorAll(".view").forEach((section) => { section.hidden = section.id !== name; });
  document.querySelectorAll("[data-view]").forEach((button) => {
    const active = button.dataset.view === name;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}

async function navigate(name) {
  setView(name);
  if (name === "history") await history();
  if (name === "audit") await audit();
  if (name === "compare") await comparisonChoices();
}

function button(label, handler, className = "button") {
  const control = el("button", label, className);
  control.type = "button";
  control.addEventListener("click", action(handler));
  return control;
}

function badge(severity) {
  return el("span", title(severity), "severity " + severity);
}

function rows(target, entries, columns, emptyMessage) {
  if (!entries.length) {
    const cell = el("td", emptyMessage);
    cell.colSpan = columns;
    const row = el("tr");
    row.append(cell);
    $(target).replaceChildren(row);
    return;
  }
  $(target).replaceChildren(...entries.map((entry) => {
    const row = el("tr");
    entry.forEach((value) => {
      const cell = el("td");
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value;
      row.append(cell);
    });
    return row;
  }));
}

function paginate(target, offset, count, hasNext, callback, total) {
  const controls = el("div", undefined, "actions");
  const previous = button("Previous", () => callback(Math.max(0, offset - PAGE)));
  const next = button("Next", () => callback(offset + PAGE));
  previous.disabled = offset === 0;
  next.disabled = !hasNext;
  controls.append(previous, next);
  const suffix = total === undefined ? "" : " of " + total;
  $(target).replaceChildren(el("span", count ? `${offset + 1}–${offset + count}${suffix}` : "0 records"), controls);
}

function metric(label, value, detail, accent = false) {
  const item = el("div", undefined, accent ? "metric accent" : "metric");
  item.append(el("span", label), el("strong", value), el("small", detail));
  return item;
}

async function openRun(id) {
  const run = await api("/api/runs/" + id + "?limit=" + PAGE);
  state.run = run;
  state.findingsOffset = 0;
  $("severity-filter").value = "";
  setOptions($("rule-filter"), run.config.rules.map((rule) => [rule.id, rule.id]), "All rules");
  setView("dashboard");
  $("empty").hidden = true;
  $("results").hidden = false;
  $("upload-panel").hidden = true;
  $("run-label").textContent = `${run.source.toUpperCase()} · ${localDate(run.created_at)} · ${shortId(run.id)}`;
  $("exports").replaceChildren(...["csv", "json", "pdf"].map((format) => {
    const link = el("a", "↓ " + format.toUpperCase(), "button");
    link.href = `/api/runs/${run.id}/report/${format}`;
    link.download = "";
    link.setAttribute("aria-label", "Download " + format.toUpperCase() + " report");
    return link;
  }));
  const summary = run.summary;
  $("metrics").replaceChildren(
    metric("Records scanned", summary.rows, "Imported visit records"),
    metric("Total findings", summary.findings, "Across active validation rules"),
    metric("Affected records", summary.affected, "With at least one finding"),
    metric("Pass rate", summary.pass_rate + "%", "Records with zero findings", true),
  );
  $("quality-percent").textContent = summary.pass_rate + "%";
  $("quality-progress").value = summary.pass_rate;
  $("clean-count").textContent = `${summary.rows - summary.affected} passed`;
  $("affected-count").textContent = `${summary.affected} affected`;
  drawSeverity();
  drawFindings(run);
}

function drawSeverity() {
  const counts = state.run.summary.severity;
  const selected = $("severity-filter").value;
  $("severity-chart").replaceChildren(...severities.map((severity) => {
    const control = button(undefined, async () => {
      $("severity-filter").value = selected === severity ? "" : severity;
      await filteredFindings(0);
    }, "chart-row");
    control.setAttribute("aria-pressed", String(selected === severity));
    const progress = el("progress", undefined, severity);
    progress.max = Math.max(1, ...Object.values(counts));
    progress.value = counts[severity];
    progress.setAttribute("aria-hidden", "true");
    control.append(el("span", title(severity)), progress, el("strong", counts[severity]));
    return control;
  }));
}

function drawFindings(run) {
  rows("finding-rows", run.findings.map((item) => [
    `#${item.row}`, badge(item.severity), el("span", item.rule_id, "rule-name"), item.message,
    button("View", () => showFinding(item), "button table-button"),
  ]), 5, "No findings match this view.");
  paginate("finding-pagination", state.findingsOffset, run.findings.length,
    state.findingsOffset + PAGE < run.matched, filteredFindings, run.matched);
}

async function filteredFindings(offset) {
  const runId = state.run.id;
  const query = new URLSearchParams({ offset, limit: PAGE });
  if ($("severity-filter").value) query.set("severity", $("severity-filter").value);
  if ($("rule-filter").value) query.set("rule", $("rule-filter").value);
  const result = await api(`/api/runs/${runId}?${query}`);
  if (state.run.id !== runId || state.view !== "dashboard") return;
  state.findingsOffset = offset;
  drawSeverity();
  drawFindings(result);
}

function showFinding(item) {
  $("record-title").textContent = `Record #${item.row}`;
  const entries = [
    ["Severity", title(item.severity)], ["Rule", item.rule_id], ["Fields", item.fields.join(", ")],
    ["Finding", item.message], ["Comparison identity", item.stable ? "Visit identifier" : "Record position"],
  ];
  $("record-details").replaceChildren(...entries.flatMap(([label, value]) => [el("dt", label), el("dd", value)]));
  $("record-dialog").showModal();
}

async function inspectFile() {
  const file = $("file").files[0];
  if (!file) throw new Error("Choose a file first.");
  const body = new FormData();
  body.append("file", file);
  const inspection = await api("/api/inspect", { method: "POST", body });
  if ($("file").files[0] !== file) return;
  state.selectedFile = file;
  const required = new Set(state.rules.flatMap((rule) => [rule.field, rule.other]).filter(Boolean));
  const fields = [...new Set([...state.fields, ...required])];
  $("mapping-info").textContent = `${inspection.rows} records detected. Map each field used by the active rules.`;
  $("mapping-fields").replaceChildren(...fields.map((field) => {
    const label = el("label", field);
    const select = el("select");
    select.name = field;
    select.required = required.has(field);
    setOptions(select, inspection.columns.map((column) => [column, column]), "Unmapped");
    select.value = inspection.columns.includes(field) ? field : "";
    label.append(select);
    return label;
  }));
  $("mapping-form").hidden = false;
}

async function submitFile() {
  const mapping = Object.fromEntries([...new FormData($("mapping-form"))].filter(([, value]) => value));
  const body = new FormData();
  body.append("file", state.selectedFile);
  body.append("config", JSON.stringify({ mapping, rules: state.rules }));
  const result = await api("/api/runs", { method: "POST", body });
  await openRun(result.id);
  note("Validation completed.");
}

async function sample(name, open = true) {
  const run = await post("/api/demo", { sample: name, rules: state.rules });
  if (open) {
    await openRun(run.id);
    return;
  }
  const baseline = $("before-run").value;
  await comparisonChoices();
  if (baseline) $("before-run").value = baseline;
  $("after-run").value = run.id;
  $("comparison-results").hidden = true;
  note("Follow-up sample is ready to compare.");
}

async function history(offset = 0) {
  const items = await api(`/api/runs?limit=${PAGE + 1}&offset=${offset}`);
  rows("history-rows", items.slice(0, PAGE).map((run) => [
    shortId(run.id), localDate(run.created_at), run.source.toUpperCase(), run.summary.rows,
    run.summary.findings, run.summary.pass_rate + "%",
    button("Open run", () => openRun(run.id), "button table-button"),
  ]), 7, "No runs yet. Validate a sample or upload a file to get started.");
  paginate("history-pagination", offset, Math.min(PAGE, items.length), items.length > PAGE, history);
}

async function audit(offset = 0) {
  const items = await api(`/api/audit?limit=${PAGE + 1}&offset=${offset}`);
  rows("audit-rows", items.slice(0, PAGE).map((item) => [
    item.sequence, localDate(item.created_at), item.action, shortId(item.run_id),
    Object.entries(item.detail).map(([name, value]) => `${name}: ${name === "before" ? shortId(value) : value}`).join(" · "),
  ]), 5, "No audit events yet.");
  paginate("audit-pagination", offset, Math.min(PAGE, items.length), items.length > PAGE, audit);
}

async function comparisonChoices(offset = 0) {
  const runs = await api(`/api/runs?limit=${PAGE + 1}&offset=${offset}`);
  const before = $("before-run").value || state.run?.id || "";
  const after = $("after-run").value;
  const selected = [before, after].filter(Boolean);
  const labels = new Map(runs.slice(0, PAGE).map(run => [
    run.id, `${localDate(run.created_at)} · ${run.summary.findings} findings · ${shortId(run.id)}`,
  ]));
  for (const id of selected) {
    if (!labels.has(id) && state.comparisonOptions.has(id)) labels.set(id, state.comparisonOptions.get(id));
  }
  if (state.run?.id === before && !labels.has(before)) {
    labels.set(before, `${localDate(state.run.created_at)} · ${state.run.summary.findings} findings · ${shortId(before)}`);
  }
  state.comparisonOptions = labels;
  setOptions($("before-run"), [...labels], "Choose baseline");
  setOptions($("after-run"), [...labels], "Choose follow-up");
  if (labels.has(before)) $("before-run").value = before;
  if (labels.has(after)) $("after-run").value = after;
  paginate("compare-pagination", offset, Math.min(PAGE, runs.length), runs.length > PAGE, comparisonChoices);
  $("compare-pagination").hidden = offset === 0 && runs.length <= PAGE;
}

async function compareRuns() {
  $("comparison-results").hidden = true;
  const params = new URLSearchParams({ before: $("before-run").value, after: $("after-run").value });
  const result = await api("/api/compare?" + params);
  const entries = [
    ...result.closed.map((item) => ["Closed", `#${item.row}`, "—", badge(item.severity), item.rule_id]),
    ...result.opened.map((item) => ["Opened", "—", `#${item.row}`, badge(item.severity), item.rule_id]),
    ...result.persistent.map((item) => ["Persistent", `#${item.before_row}`, `#${item.row}`, badge(item.severity), item.rule_id]),
  ];
  state.comparison = entries;
  $("comparison-metrics").replaceChildren(
    metric("Before → after", `${result.before.pass_rate}% → ${result.after.pass_rate}%`, "Record pass rate", true),
    metric("Closed", result.closed.length, "Baseline findings resolved"),
    metric("Opened", result.opened.length, "New follow-up findings"),
    metric("Persistent", result.persistent.length, "Findings in both runs"),
  );
  $("comparison-note").hidden = !result.position_fallback;
  $("comparison-results").hidden = false;
  comparisonPage(0);
}

function comparisonPage(offset) {
  const entries = state.comparison.slice(offset, offset + PAGE);
  rows("comparison-rows", entries, 5, "No findings across the selected runs.");
  paginate("comparison-pagination", offset, entries.length, offset + PAGE < state.comparison.length,
    comparisonPage, state.comparison.length);
}

function showRules() {
  $("rule-editor").value = JSON.stringify(state.rules, null, 2);
  $("rule-count").textContent = `${state.rules.length} active rules for new runs in this browser tab.`;
}

async function applyRules() {
  let rules;
  try {
    rules = JSON.parse($("rule-editor").value);
  } catch {
    throw new Error("Rules JSON must be a valid array.");
  }
  if (!Array.isArray(rules) || rules.length === 0) throw new Error("Provide at least one rule in a JSON array.");
  state.rules = (await post("/api/rules/check", { rules })).rules;
  $("mapping-form").hidden = true;
  showRules();
  note("Rule set applied to new validations.");
}

async function initialize() {
  const schema = await api("/api/schema");
  state.fields = schema.fields;
  state.defaults = schema.rules;
  state.rules = schema.rules;
  showRules();
  document.querySelectorAll("[data-view]").forEach((control) => {
    control.addEventListener("click", action(() => navigate(control.dataset.view)));
  });
  $("upload-show").addEventListener("click", action(() => {
    $("upload-panel").hidden = false;
    $("file").focus();
  }));
  $("upload-close").addEventListener("click", action(() => { $("upload-panel").hidden = true; }));
  $("file").addEventListener("change", () => { $("mapping-form").hidden = true; });
  $("upload-form").addEventListener("submit", action(inspectFile));
  $("mapping-form").addEventListener("submit", action(submitFile));
  $("sample-button").addEventListener("click", action(() => sample("seeded")));
  $("empty-history").addEventListener("click", action(() => navigate("history")));
  $("severity-filter").addEventListener("change", action(() => filteredFindings(0)));
  $("rule-filter").addEventListener("change", action(() => filteredFindings(0)));
  $("clear-filters").addEventListener("click", action(async () => {
    $("severity-filter").value = "";
    $("rule-filter").value = "";
    await filteredFindings(0);
  }));
  $("rules-form").addEventListener("submit", action(applyRules));
  $("reset-rules").addEventListener("click", action(() => {
    state.rules = state.defaults;
    $("mapping-form").hidden = true;
    showRules();
    note("Default rules restored.");
  }));
  $("compare-form").addEventListener("submit", action(compareRuns));
  for (const id of ["before-run", "after-run"]) {
    $(id).addEventListener("change", () => { $("comparison-results").hidden = true; });
  }
  $("corrected-sample").addEventListener("click", action(() => sample("one_fix", false)));
  $("clean-sample").addEventListener("click", action(() => sample("clean", false)));
}

initialize().catch((error) => note(error.message, true));
