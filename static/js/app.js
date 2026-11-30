"use strict";

const API_URL = "/api/tasks";

const PRIORITY_LABELS = {
  low: "Basse",
  medium: "Moyenne",
  high: "Haute",
};

const ICONS = {
  edit: '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/></svg>',
  delete: '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5"/></svg>',
};

const state = {
  filter: "all",
  query: "",
  tasks: [],
};

const elements = {};
let searchTimer;
let toastTimer;

document.addEventListener("DOMContentLoaded", () => {
  cacheElements();
  bindEvents();
  setTodayLabel();
  loadTasks();
});

function cacheElements() {
  elements.createForm = document.getElementById("create-form");
  elements.newTitle = document.getElementById("new-title");
  elements.newDescription = document.getElementById("new-description");
  elements.newDue = document.getElementById("new-due");
  elements.newPriority = document.getElementById("new-priority");
  elements.list = document.getElementById("task-list");
  elements.loading = document.getElementById("loading");
  elements.empty = document.getElementById("empty-state");
  elements.emptyTitle = document.getElementById("empty-title");
  elements.emptySubtitle = document.getElementById("empty-subtitle");
  elements.stats = document.getElementById("stats");
  elements.search = document.getElementById("search");
  elements.filters = document.querySelectorAll(".filter");
  elements.dialog = document.getElementById("edit-dialog");
  elements.editForm = document.getElementById("edit-form");
  elements.editId = document.getElementById("edit-id");
  elements.editTitle = document.getElementById("edit-title-input");
  elements.editDescription = document.getElementById("edit-description");
  elements.editDue = document.getElementById("edit-due");
  elements.editPriority = document.getElementById("edit-priority");
  elements.editCompleted = document.getElementById("edit-completed");
  elements.toast = document.getElementById("toast");
}

function bindEvents() {
  elements.createForm.addEventListener("submit", handleCreate);

  elements.search.addEventListener("input", (event) => {
    state.query = event.target.value.trim();
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadTasks, 220);
  });

  elements.filters.forEach((button) => {
    button.addEventListener("click", () => {
      state.filter = button.dataset.filter;
      elements.filters.forEach((item) => item.classList.toggle("is-active", item === button));
      loadTasks();
    });
  });

  elements.list.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const task = findTask(button);
    if (!task) return;
    if (button.dataset.action === "edit") openEditDialog(task);
    if (button.dataset.action === "delete") removeTask(task);
  });

  elements.list.addEventListener("change", (event) => {
    if (!event.target.matches("input.toggle")) return;
    const task = findTask(event.target);
    if (!task) return;
    updateTask(task.id, { completed: event.target.checked });
  });

  elements.editForm.addEventListener("submit", handleEdit);
  document.getElementById("edit-cancel").addEventListener("click", () => elements.dialog.close());
  document.getElementById("edit-close").addEventListener("click", () => elements.dialog.close());
  elements.dialog.addEventListener("click", (event) => {
    if (event.target === elements.dialog) elements.dialog.close();
  });
}

/* ---------- API ---------- */

async function request(url, options = {}) {
  let response;
  try {
    response = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw new Error("Impossible de contacter le serveur.");
  }

  if (!response.ok) {
    let message = `Erreur ${response.status}`;
    try {
      const body = await response.json();
      if (body.error) message = body.error;
    } catch {
      // Le serveur n'a pas renvoyé de JSON exploitable.
    }
    throw new Error(message);
  }

  return response.status === 204 ? null : response.json();
}

async function loadTasks() {
  elements.loading.hidden = false;
  elements.list.hidden = true;
  elements.empty.hidden = true;

  try {
    const params = new URLSearchParams({ status: state.filter, q: state.query });
    const [filtered, all] = await Promise.all([
      request(`${API_URL}?${params}`),
      request(API_URL),
    ]);
    state.tasks = filtered.tasks;
    renderTasks();
    updateCounts(all.tasks);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    elements.loading.hidden = true;
    elements.list.hidden = false;
  }
}

async function handleCreate(event) {
  event.preventDefault();

  const payload = {
    title: elements.newTitle.value,
    description: elements.newDescription.value,
    due_date: elements.newDue.value,
    priority: elements.newPriority.value,
  };

  if (!payload.title.trim()) {
    showToast("Le titre est obligatoire.", true);
    elements.newTitle.focus();
    return;
  }

  const button = elements.createForm.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await request(API_URL, { method: "POST", body: JSON.stringify(payload) });
    elements.createForm.reset();
    elements.newPriority.value = "medium";
    elements.newTitle.focus();
    showToast("Tâche ajoutée avec succès.");
    await loadTasks();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function updateTask(id, changes) {
  try {
    await request(`${API_URL}/${id}`, {
      method: "PUT",
      body: JSON.stringify(changes),
    });
    await loadTasks();
  } catch (error) {
    showToast(error.message, true);
    await loadTasks();
  }
}

async function removeTask(task) {
  if (!window.confirm(`Supprimer la tâche « ${task.title} » ?`)) return;

  try {
    await request(`${API_URL}/${task.id}`, { method: "DELETE" });
    showToast("Tâche supprimée.");
    await loadTasks();
  } catch (error) {
    showToast(error.message, true);
  }
}

/* ---------- Rendu ---------- */

function renderTasks() {
  elements.list.replaceChildren(...state.tasks.map(buildTaskElement));
  updateEmptyState();
}

function buildTaskElement(task) {
  const item = document.createElement("li");
  item.className = `task${task.completed ? " is-done" : ""}`;
  item.dataset.id = String(task.id);

  const toggle = document.createElement("input");
  toggle.type = "checkbox";
  toggle.className = "toggle";
  toggle.checked = task.completed;
  toggle.setAttribute("aria-label", task.completed ? "Marquer comme non terminée" : "Marquer comme terminée");

  const body = document.createElement("div");
  body.className = "task-body";

  const top = document.createElement("div");
  top.className = "task-top";

  const title = document.createElement("h3");
  title.className = "task-title";
  title.textContent = task.title;

  const badge = document.createElement("span");
  badge.className = `badge badge--${task.priority}`;
  badge.textContent = PRIORITY_LABELS[task.priority] || task.priority;

  top.append(title, badge);
  body.append(top);

  if (task.description) {
    const description = document.createElement("p");
    description.className = "task-desc";
    description.textContent = task.description;
    body.append(description);
  }

  const meta = document.createElement("div");
  meta.className = "task-meta";

  if (task.due_date) {
    const due = document.createElement("span");
    const overdue = !task.completed && task.due_date < todayISO();
    due.className = overdue ? "overdue" : "";
    due.textContent = `${overdue ? "En retard · " : ""}${formatDate(task.due_date)}`;
    meta.append(due);
  }

  const created = document.createElement("span");
  created.textContent = `Créée le ${formatDate(task.created_at.slice(0, 10))}`;
  meta.append(created);
  body.append(meta);

  const actions = document.createElement("div");
  actions.className = "task-actions";
  actions.append(
    makeIconButton("edit", "Modifier la tâche"),
    makeIconButton("delete", "Supprimer la tâche")
  );

  item.append(toggle, body, actions);
  return item;
}

function makeIconButton(action, label) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `icon-btn${action === "delete" ? " icon-btn--danger" : ""}`;
  button.dataset.action = action;
  button.setAttribute("aria-label", label);
  button.title = label;
  button.innerHTML = ICONS[action];
  return button;
}

function updateCounts(tasks) {
  const total = tasks.length;
  const done = tasks.filter((task) => task.completed).length;
  const active = total - done;

  document.querySelector('[data-count="all"]').textContent = String(total);
  document.querySelector('[data-count="active"]').textContent = String(active);
  document.querySelector('[data-count="done"]').textContent = String(done);
  elements.stats.textContent = `${active} en cours · ${done} terminée${done > 1 ? "s" : ""}`;
}

function updateEmptyState() {
  const isEmpty = state.tasks.length === 0;
  elements.empty.hidden = !isEmpty;

  if (!isEmpty) return;

  if (state.query) {
    elements.emptyTitle.textContent = "Aucun résultat";
    elements.emptySubtitle.textContent = `Aucune tâche ne correspond à « ${state.query} ».`;
  } else if (state.filter === "active") {
    elements.emptyTitle.textContent = "Tout est à jour !";
    elements.emptySubtitle.textContent = "Aucune tâche en cours pour le moment.";
  } else if (state.filter === "done") {
    elements.emptyTitle.textContent = "Aucune tâche terminée";
    elements.emptySubtitle.textContent = "Les tâches terminées apparaîtront ici.";
  } else {
    elements.emptyTitle.textContent = "Aucune tâche pour le moment";
    elements.emptySubtitle.textContent = "Ajoutez votre première tâche avec le formulaire ci-dessus.";
  }
}

/* ---------- Modale d'édition ---------- */

function openEditDialog(task) {
  elements.editId.value = String(task.id);
  elements.editTitle.value = task.title;
  elements.editDescription.value = task.description || "";
  elements.editDue.value = task.due_date || "";
  elements.editPriority.value = task.priority;
  elements.editCompleted.checked = task.completed;
  elements.dialog.showModal();
  elements.editTitle.focus();
}

async function handleEdit(event) {
  event.preventDefault();

  const id = Number(elements.editId.value);
  const payload = {
    title: elements.editTitle.value,
    description: elements.editDescription.value,
    due_date: elements.editDue.value,
    priority: elements.editPriority.value,
    completed: elements.editCompleted.checked,
  };

  if (!payload.title.trim()) {
    showToast("Le titre est obligatoire.", true);
    elements.editTitle.focus();
    return;
  }

  const button = elements.editForm.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await request(`${API_URL}/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    elements.dialog.close();
    showToast("Tâche mise à jour.");
    await loadTasks();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

/* ---------- Utilitaires ---------- */

function findTask(element) {
  const row = element.closest("li.task");
  if (!row) return null;
  const id = Number(row.dataset.id);
  return state.tasks.find((task) => task.id === id) || null;
}

function showToast(message, isError = false) {
  clearTimeout(toastTimer);
  elements.toast.textContent = message;
  elements.toast.classList.toggle("is-error", isError);
  elements.toast.classList.add("is-visible");
  toastTimer = setTimeout(() => elements.toast.classList.remove("is-visible"), 3000);
}

function setTodayLabel() {
  const today = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());
  document.getElementById("today-label").textContent = today;
}

function todayISO() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function formatDate(value) {
  if (!value) return "";
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}
