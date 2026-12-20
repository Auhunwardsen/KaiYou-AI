"use strict";

const statuses = { all: "All tasks", blocked: "Blocked", running: "Running", queued: "Queued", done: "Done" };
const statusOrder = Object.keys(statuses);
const filters = document.querySelector("#filters");
const list = document.querySelector("#tasks");
const search = document.querySelector("#search");
const owner = document.querySelector("#owner");
const clear = document.querySelector("#clear");
const emptyMessage = document.querySelector("#empty-message");
const refreshMessage = document.querySelector("#refresh-message");
const connection = document.querySelector("#connection");
const refreshButton = document.querySelector("#refresh");
const updated = document.querySelector("#updated");
const checked = document.querySelector("#checked");
const count = document.querySelector("#result-count");
const copyStatus = document.querySelector("#copy-status");
const handoff = document.querySelector("#handoff");
const handoffText = document.querySelector("#handoff-text");
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const refreshTimeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" });
const refreshDelay = 4000;
let tasks = [];
let currentFilter = "all";
let previousData;
let refreshTimer;
let refreshing = false;

function node(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function displayTime(value, formatter = dateFormat) {
  const time = node("time", formatter.format(new Date(value)));
  time.dateTime = value;
  return time;
}

function updateOwners() {
  const selected = owner.value;
  const owners = new Set(tasks.map(task => task.owner));
  if (selected) owners.add(selected);
  const names = [...owners].sort((a, b) => a.localeCompare(b));
  owner.replaceChildren(new Option("All owners", ""), ...names.map(name => new Option(name, name)));
  owner.value = selected;
}

function render() {
  const focusId = document.activeElement?.dataset.copyId;
  const query = search.value.trim().toLowerCase();
  const matchingOwnerAndSearch = tasks.filter(task => (!owner.value || task.owner === owner.value)
    && [task.id, task.title, task.owner, task.detail, task.status, statuses[task.status]]
      .some(value => value.toLowerCase().includes(query)));
  const totals = new Map();
  for (const task of matchingOwnerAndSearch) totals.set(task.status, (totals.get(task.status) ?? 0) + 1);
  for (const button of filters.children) {
    const filter = button.dataset.filter;
    button.setAttribute("aria-pressed", String(filter === currentFilter));
    button.querySelector("strong").textContent = filter === "all" ? matchingOwnerAndSearch.length : (totals.get(filter) ?? 0);
  }
  const matches = matchingOwnerAndSearch.filter(task => currentFilter === "all" || task.status === currentFilter);
  const result = previousData === undefined ? "Waiting for board data" : `${matches.length} of ${tasks.length} tasks`;
  if (count.textContent !== result) count.textContent = result;
  emptyMessage.hidden = matches.length > 0 || previousData === undefined;
  emptyMessage.textContent = tasks.length ? "No tasks match these filters." : "The project board is empty.";
  list.replaceChildren(...matches.map(renderTask));
  if (focusId) {
    const target = list.querySelector(`[data-copy-id="${CSS.escape(focusId)}"]`);
    (target ?? search).focus({ preventScroll: true });
  }
}

function renderTask(task) {
  const row = node("article", "", "task");
  const content = node("div", "", "task-content");
  const meta = node("div", "", "task-meta");
  meta.append(node("span", task.owner, "task-owner"), node("code", task.id), displayTime(task.updated));
  content.append(node("h3", task.title), meta);
  if (task.detail) content.append(node("p", task.detail));

  const status = node("span", statuses[task.status], "pill");
  status.dataset.status = task.status;
  const copy = node("button", "Copy handoff", "button");
  copy.type = "button";
  copy.dataset.copyId = task.id;
  copy.setAttribute("aria-label", `Copy handoff for ${task.title}`);
  copy.addEventListener("click", () => copyHandoff(task, copy));
  const actions = node("div", "", "task-actions");
  actions.append(status, copy);
  row.append(content, actions);
  return row;
}

async function copyHandoff(task, button) {
  const text = [
    `KaiYou task: ${task.title}`,
    `Task ID: ${task.id}`,
    `Owner: ${task.owner}`,
    `Status: ${statuses[task.status]}`,
    `Updated (UTC): ${task.updated}`,
    "Details:",
    task.detail || "No details recorded."
  ].join("\n");
  try {
    await navigator.clipboard.writeText(text);
    copyStatus.textContent = `Copied handoff for ${task.title}.`;
    button.textContent = "Copied";
    window.setTimeout(() => { button.textContent = "Copy handoff"; }, 2000);
  } catch {
    handoffText.value = text;
    if (!handoff.open) handoff.showModal();
    handoffText.focus();
    handoffText.select();
  }
}

for (const [filter, label] of Object.entries(statuses)) {
  const button = node("button", label, "metric");
  button.type = "button";
  button.dataset.filter = filter;
  button.append(node("strong", "0"));
  button.addEventListener("click", () => {
    currentFilter = filter;
    render();
  });
  filters.append(button);
}
search.addEventListener("input", render);
owner.addEventListener("change", () => {
  updateOwners();
  render();
});
clear.addEventListener("click", () => {
  currentFilter = "all";
  owner.value = "";
  search.value = "";
  updateOwners();
  render();
});

function setConnection(state, label) {
  connection.dataset.state = state;
  if (connection.textContent !== label) connection.textContent = label;
}

function renderSnapshot() {
  const newest = tasks.reduce((latest, task) => task.updated > latest ? task.updated : latest, "");
  updated.replaceChildren(newest ? displayTime(newest) : "—");
  updateOwners();
  render();
}

async function refresh() {
  if (refreshing) return;
  refreshing = true;
  window.clearTimeout(refreshTimer);
  refreshButton.setAttribute("aria-disabled", "true");
  try {
    const response = await fetch("/progress.json", { cache: "no-store", signal: AbortSignal.timeout(3000) });
    if (!response.ok) throw new Error("Progress unavailable");
    const data = await response.text();
    if (data !== previousData) {
      const board = JSON.parse(data);
      if (board.schema_version !== 1 || !Array.isArray(board.tasks)) throw new Error("Invalid progress file");
      const priorTasks = tasks;
      const priorData = previousData;
      tasks = board.tasks.sort((a, b) => statusOrder.indexOf(a.status) - statusOrder.indexOf(b.status)
        || b.updated.localeCompare(a.updated) || a.title.localeCompare(b.title));
      try {
        previousData = data;
        renderSnapshot();
      } catch (error) {
        tasks = priorTasks;
        previousData = priorData;
        renderSnapshot();
        throw error;
      }
    }
    checked.replaceChildren(displayTime(new Date().toISOString(), refreshTimeFormat));
    refreshMessage.hidden = true;
    setConnection("live", "Live · every 4 seconds");
  } catch {
    const hasSnapshot = previousData !== undefined;
    setConnection(hasSnapshot ? "stale" : "offline", hasSnapshot ? "Stale · retrying" : "Unavailable · retrying");
    refreshMessage.textContent = hasSnapshot
      ? "Refresh failed. These tasks reflect the last successful refresh."
      : "The board could not load. It will retry automatically.";
    refreshMessage.hidden = false;
  } finally {
    refreshing = false;
    refreshButton.removeAttribute("aria-disabled");
    refreshTimer = window.setTimeout(refresh, refreshDelay);
  }
}

refreshButton.addEventListener("click", refresh);
render();
refresh();
