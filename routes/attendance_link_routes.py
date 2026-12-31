"""The page a student card's QR link opens. It marks nothing without a receptionist login."""
from flask import Blueprint

attendance_link_bp = Blueprint("attendance_link", __name__, url_prefix="/api/attendance")

PAGE = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Attendance</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 420px; margin: 40px auto; padding: 0 16px; text-align: center }
  input, button { box-sizing: border-box; width: 100%; padding: 12px; margin: 6px 0; font-size: 16px }
  #box { padding: 28px 12px; border-radius: 12px; background: #eee; font-size: 22px }
</style>
<div id="box">Ready. Scan a card.</div>
<form id="login" hidden>
  <p>Receptionist login</p>
  <input id="phone" type="tel" placeholder="Phone" required>
  <input id="password" type="password" placeholder="Password" required>
  <button>Log in</button>
</form>
<script>
const $ = (id) => document.getElementById(id);
const find = (text) => (text.match(/(?:ATT:|\\/link\\/)([A-Za-z0-9_-]+)/) || [])[1];
let pending = find(location.pathname);
let typed = "";

function show(text, color) {
  $("box").textContent = text;
  $("box").style.background = color || "#eee";
  $("box").style.color = color ? "#fff" : "#000";
}

async function post(url, body) {
  const headers = { "Content-Type": "application/json" };
  const token = localStorage.getItem("scanToken");
  if (token) headers.Authorization = "Bearer " + token;
  const res = await fetch(url, { method: "POST", headers, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  return { status: res.status, ok: res.ok && data.success !== false, data };
}

async function mark(code) {
  if (!localStorage.getItem("scanToken")) {
    pending = code;
    $("login").hidden = false;
    return show("Receptionist login required");
  }
  show("Please wait...");
  try {
    const r = await post("/api/attendance/scan", { qr: "ATT:" + code });
    if (r.status === 401) {
      localStorage.removeItem("scanToken");
      return mark(code);
    }
    if (!r.ok) return show(r.data.message || "Could not mark attendance", "#c62828");
    const s = r.data.data;
    const color = { present: "#17695c", late: "#b45309" }[s.status] || "#c62828";
    show(s.name + ": " + s.status + " (" + s.time + ")", color);
  } catch {
    show("Could not reach the server. Scan again.", "#c62828");
  }
}

$("login").onsubmit = async (e) => {
  e.preventDefault();
  localStorage.removeItem("scanToken");
  try {
    const r = await post("/api/auth/login", { phone: $("phone").value, password: $("password").value });
    if (!r.ok || r.data.data.role !== "receptionist") {
      return show(r.ok ? "Only a receptionist can log in here" : r.data.message, "#c62828");
    }
    localStorage.setItem("scanToken", r.data.token);
    $("login").reset();
    $("login").hidden = true;
    if (pending) mark(pending); else show("Ready. Scan a card.");
    pending = null;
  } catch {
    show("Could not reach the server", "#c62828");
  }
};

// A hardware scanner types the card's link and presses Enter
document.addEventListener("keydown", (e) => {
  if (!$("login").hidden) return;
  if (e.key === "Enter") {
    const code = find(typed);
    typed = "";
    if (code) mark(code);
  } else if (e.key.length === 1) {
    typed += e.key;
  }
});

if (pending) mark(pending);
else if (!localStorage.getItem("scanToken")) $("login").hidden = false;
</script>
"""


@attendance_link_bp.get("/link/<token>")
def link_page(token):
    # The page reads the token from its own address
    return PAGE
