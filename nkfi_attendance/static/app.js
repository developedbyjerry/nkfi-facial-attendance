"use strict";

const views = ["setupView", "departmentsView", "pinView", "homeView", "changePinView"];
const $ = (id) => document.getElementById(id);

let selected = null; // { code, name, has_pin } chosen on the picker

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
    if (Array.isArray(detail)) detail = "PINs must be exactly 4 digits.";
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
    name.className = "name";
    name.textContent = d.name;
    const state = document.createElement("span");
    state.className = "state";
    state.textContent = d.has_pin ? "Log in" : "No HOD PIN yet: set one";
    btn.append(name, state);
    btn.addEventListener("click", () => showPin(d));
    li.append(btn);
    list.append(li);
  }
  show("departmentsView");
}

function showPin(department) {
  selected = department;
  const first = !department.has_pin;
  $("pinTitle").textContent = department.name;
  $("pinHelp").textContent = first
    ? "Choose a 4-digit HOD PIN for this Department. Only its HOD should know it."
    : "Enter this Department's HOD PIN.";
  $("confirmRow").hidden = !first;
  $("pinConfirm").required = first;
  $("pinSubmit").textContent = first ? "Set PIN and log in" : "Log in";
  $("pinForm").reset();
  show("pinView");
  $("pinInput").focus();
}

function showHome(department) {
  $("homeTitle").textContent = department.name;
  $("subtitle").textContent = `Central PC · ${department.name}`;
  show("homeView");
}

$("setupBtn").addEventListener("click", async () => {
  try {
    await api("POST", "/api/setup", { role: "central_pc" });
    say("This machine is now the Central PC. Each HOD can set their PIN below.");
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
      if (pin !== $("pinConfirm").value) throw new Error("The two PINs don't match.");
      await api("PUT", `/api/departments/${selected.code}/pin`, { pin });
    }
    const login = await api("POST", "/api/sessions", { department: selected.code, pin });
    sessionStorage.setItem("hodToken", login.token);
    const me = await api("GET", "/api/me");
    say("");
    showHome(me.department);
  } catch (e) {
    say(e.message, "error");
    $("pinForm").reset();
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
  $("subtitle").textContent = "Central PC";
  say("You're logged out.");
  showDepartments();
});

$("changePinBtn").addEventListener("click", () => {
  say("");
  $("changePinForm").reset();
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
    $("changePinForm").reset();
    $("currentPin").focus();
  }
});

start().catch((e) => say(e.message, "error"));
