"use strict";

const views = ["setupView", "departmentsView", "pinView", "homeView", "changePinView"];
const $ = (id) => document.getElementById(id);

let selected = null; // { code, name, has_pin } chosen on the picker

// ---- Boxed PIN entry: one real input drawn as four character boxes ----

function refreshPin(input) {
  const digits = input.value;
  input.parentElement.querySelectorAll(".pin-box").forEach((box, i) => {
    box.textContent = i < digits.length ? "\u25CF" : "";
    box.classList.toggle("filled", i < digits.length);
    box.classList.toggle("current", i === Math.min(digits.length, 3));
  });
}

for (const input of document.querySelectorAll(".pin-input")) {
  for (let i = 0; i < 4; i++) {
    const box = document.createElement("span");
    box.className = "pin-box";
    box.setAttribute("aria-hidden", "true");
    input.parentElement.append(box);
  }
  input.addEventListener("input", () => {
    input.value = input.value.replace(/\D/g, "").slice(0, 4);
    refreshPin(input);
  });
  input.addEventListener("focus", () => refreshPin(input));
  refreshPin(input);
}

function clearForm(form) {
  form.reset();
  form.querySelectorAll(".pin-input").forEach(refreshPin);
}

function show(view) {
  for (const v of views) $(v).hidden = v !== view;
  $("hodNav").hidden = !["homeView", "changePinView"].includes(view);
}

function say(text, kind = "ok") {
  const m = $("message");
  m.textContent = text;
  m.className = `message ${kind}`;
  m.hidden = !text;
}

function token() {
  return sessionStorage.getItem("hodToken");
}

async function api(method, path, body) {
  const headers = { "Content-Type": "application/json" };
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const res = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data = null;
  if (res.status !== 204) data = await res.json().catch(() => null);
  if (!res.ok) {
    let detail = data && data.detail;
    if (Array.isArray(detail)) detail = "A PIN is exactly 4 digits. Check it and try again.";
    const err = new Error(detail || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

async function start() {
  say("");
  const setup = await api("GET", "/api/setup");
  if (!setup.configured) return show("setupView");
  if (token()) {
    try {
      const me = await api("GET", "/api/me");
      return showHome(me.department);
    } catch {
      sessionStorage.removeItem("hodToken");
    }
  }
  await showDepartments();
}

async function showDepartments() {
  const list = $("departmentList");
  list.replaceChildren();
  for (const d of await api("GET", "/api/departments")) {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    const name = document.createElement("span");
    name.className = "line-name";
    name.textContent = d.name;
    const state = document.createElement("span");
    state.className = d.has_pin ? "line-note action" : "line-note unset";
    state.textContent = d.has_pin ? "Log in" : "Set HOD PIN";
    btn.append(name, state);
    btn.addEventListener("click", () => showPin(d));
    li.append(btn);
    list.append(li);
  }
  show("departmentsView");
}

function showPin(department) {
  selected = department;
  say("");
  const first = !department.has_pin;
  $("pinTitle").textContent = department.name;
  $("pinHelp").textContent = first
    ? "This Department has no HOD PIN yet. Choose 4 digits that only you, the HOD, will know."
    : "Enter your 4-digit HOD PIN.";
  $("confirmRow").hidden = !first;
  $("pinConfirm").required = first;
  $("pinSubmit").textContent = first ? "Set PIN and log in" : "Log in";
  clearForm($("pinForm"));
  show("pinView");
  $("pinInput").focus();
}

function showHome(department) {
  $("homeTitle").textContent = department.name;
  show("homeView");
}

$("setupBtn").addEventListener("click", async () => {
  try {
    await api("POST", "/api/setup", { role: "central_pc" });
    say("This computer is now the Central PC. Each HOD can now set their PIN.");
    await showDepartments();
  } catch (e) {
    say(e.message, "error");
  }
});

$("pinBack").addEventListener("click", () => {
  say("");
  showDepartments();
});

$("pinForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const pin = $("pinInput").value;
  try {
    if (!selected.has_pin) {
      if (pin !== $("pinConfirm").value) throw new Error("The two PINs don't match. Type the same 4 digits in both.");
      await api("PUT", `/api/departments/${selected.code}/pin`, { pin });
    }
    const login = await api("POST", "/api/sessions", { department: selected.code, pin });
    sessionStorage.setItem("hodToken", login.token);
    const me = await api("GET", "/api/me");
    say("");
    showHome(me.department);
  } catch (e) {
    say(e.message, "error");
    clearForm($("pinForm"));
    $("pinInput").focus();
  }
});

$("logoutBtn").addEventListener("click", async () => {
  try {
    await api("DELETE", "/api/sessions");
  } catch {
    /* already logged out */
  }
  sessionStorage.removeItem("hodToken");
  say("You're logged out.");
  showDepartments();
});

$("changePinBtn").addEventListener("click", () => {
  say("");
  clearForm($("changePinForm"));
  show("changePinView");
  $("currentPin").focus();
});

$("changePinCancel").addEventListener("click", start);

$("changePinForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const newPin = $("newPin").value;
  try {
    if (newPin !== $("newPinConfirm").value) throw new Error("The two new PINs don't match.");
    const me = await api("GET", "/api/me");
    await api("POST", `/api/departments/${me.department.code}/pin/change`, {
      current_pin: $("currentPin").value,
      new_pin: newPin,
    });
    say("HOD PIN changed. Any other open logins for this Department have ended.");
    showHome(me.department);
  } catch (e) {
    say(e.message, "error");
    clearForm($("changePinForm"));
    $("currentPin").focus();
  }
});

start().catch((e) => say(e.message, "error"));
