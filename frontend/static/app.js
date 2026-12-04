const state = { filter: "all", editingId: null };

const elements = {
  form: document.getElementById("task-form"),
  title: document.getElementById("title"),
  description: document.getElementById("description"),
  status: document.getElementById("status"),
  submit: document.getElementById("submit-button"),
  cancel: document.getElementById("cancel-edit"),
  formHeading: document.getElementById("form-heading"),
  message: document.getElementById("message"),
  list: document.getElementById("task-list"),
  filters: document.querySelectorAll(".filter-button"),
};

const statusLabels = { todo: "To do", in_progress: "In progress", done: "Done" };

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error("The server returned an invalid response.");
  }
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function showMessage(text) {
  elements.message.textContent = text;
  elements.message.hidden = !text;
}

function resetForm() {
  state.editingId = null;
  elements.form.reset();
  elements.submit.textContent = "Add task";
  elements.formHeading.textContent = "Add a task";
  elements.cancel.hidden = true;
}

function createButton(label, className, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.textContent = label;
  button.addEventListener("click", onClick);
  return button;
}

function createTaskCard(task) {
  const card = document.createElement("article");
  card.className = "task-card";

  const main = document.createElement("div");
  main.className = "task-main";

  const title = document.createElement("h3");
  title.className = "task-title";
  title.textContent = task.title;
  main.append(title);

  if (task.description) {
    const description = document.createElement("p");
    description.className = "task-description";
    description.textContent = task.description;
    main.append(description);
  }

  const meta = document.createElement("div");
  meta.className = "task-meta";
  const badge = document.createElement("span");
  badge.className = `badge ${task.status}`;
  badge.textContent = statusLabels[task.status] || task.status;
  const date = document.createElement("span");
  date.className = "task-date";
  const created = new Date(task.created_at);
  date.textContent = Number.isNaN(created.getTime())
    ? task.created_at
    : created.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  meta.append(badge, date);
  main.append(meta);

  const actions = document.createElement("div");
  actions.className = "task-actions";
  const nextStatus = task.status === "done" ? "todo" : "done";
  const toggleLabel = task.status === "done" ? "Reopen" : "Complete";
  actions.append(
    createButton(toggleLabel, "action-button", () => updateTask(task.id, { status: nextStatus })),
    createButton("Edit", "action-button", () => startEdit(task)),
    createButton("Delete", "action-button danger", () => deleteTask(task.id))
  );

  card.append(main, actions);
  return card;
}

function renderTasks(tasks) {
  elements.list.replaceChildren();
  if (tasks.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No tasks here yet. Add one above to get started.";
    elements.list.append(empty);
    return;
  }
  tasks.forEach((task) => elements.list.append(createTaskCard(task)));
}

function renderStats(stats) {
  for (const key of ["total", "todo", "in_progress", "done"]) {
    document.getElementById(`stat-${key}`).textContent = stats[key];
  }
}

async function loadData() {
  try {
    showMessage("");
    const [tasksResponse, stats] = await Promise.all([
      api(`/api/tasks?status=${encodeURIComponent(state.filter)}`),
      api("/api/stats"),
    ]);
    renderTasks(tasksResponse.tasks);
    renderStats(stats);
  } catch (error) {
    showMessage(error.message);
  }
}

async function updateTask(id, changes) {
  try {
    showMessage("");
    await api(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify(changes) });
    await loadData();
  } catch (error) {
    showMessage(error.message);
  }
}

async function deleteTask(id) {
  if (!window.confirm("Delete this task?")) return;
  try {
    showMessage("");
    await api(`/api/tasks/${id}`, { method: "DELETE" });
    if (state.editingId === id) resetForm();
    await loadData();
  } catch (error) {
    showMessage(error.message);
  }
}

function startEdit(task) {
  state.editingId = task.id;
  elements.title.value = task.title;
  elements.description.value = task.description;
  elements.status.value = task.status;
  elements.submit.textContent = "Update task";
  elements.formHeading.textContent = "Edit task";
  elements.cancel.hidden = false;
  elements.form.scrollIntoView({ behavior: "smooth", block: "center" });
  elements.title.focus();
}

elements.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = {
    title: elements.title.value.trim(),
    description: elements.description.value.trim(),
    status: elements.status.value,
  };
  try {
    showMessage("");
    if (state.editingId) {
      await api(`/api/tasks/${state.editingId}`, { method: "PATCH", body: JSON.stringify(payload) });
    } else {
      await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
    }
    resetForm();
    await loadData();
  } catch (error) {
    showMessage(error.message);
  }
});

elements.cancel.addEventListener("click", () => {
  resetForm();
  showMessage("");
});

elements.filters.forEach((button) => {
  button.addEventListener("click", () => {
    state.filter = button.dataset.filter;
    elements.filters.forEach((item) => item.classList.toggle("is-active", item === button));
    loadData();
  });
});

loadData();
