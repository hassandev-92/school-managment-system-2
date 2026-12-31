"""The page a student card's QR link opens. It marks nothing without a receptionist login."""
from flask import Blueprint

from models.common import ok
from models.school import schools, users

attendance_link_bp = Blueprint("attendance_link", __name__, url_prefix="/api/attendance")

PAGE = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Attendance</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@700&family=Figtree:wght@400;500;600&display=swap">
<style>
  * { box-sizing: border-box }
  [hidden] { display: none !important }
  body { margin: 0; min-height: 100vh; display: grid; grid-template-columns: 1fr 1fr; background: #fff; color: #17212b; font-family: Figtree, system-ui, sans-serif }
  h1, h2 { font-family: "Bricolage Grotesque", Figtree, sans-serif; margin: 0 }
  aside { background: #0c332e; color: #fff; padding: 46px; display: flex; flex-direction: column; justify-content: space-between; gap: 24px }
  .logo { width: 48px; height: 48px; border-radius: 10px; background: #f2b134; display: grid; place-items: center }
  aside h1 { font-size: 46px; line-height: 1.25 }
  aside p { color: #ffffffb3; line-height: 1.5 }
  main { width: 100%; max-width: 384px; margin: auto; padding: 32px 0 }
  main h2 { font-size: 30px; margin-bottom: 20px }
  #box { padding: 22px 14px; margin-bottom: 20px; border-radius: 8px; background: #eef6f4; font-size: 20px; font-weight: 600; text-align: center }
  label { display: block; font-size: 14px; font-weight: 500; margin-bottom: 16px }
  input { display: block; width: 100%; margin-top: 8px; padding: 11px 14px; font: inherit; border: 1px solid #cbd5e1; border-radius: 8px }
  button { width: 100%; padding: 11px; font: inherit; font-size: 14px; font-weight: 600; color: #fff; background: #17695c; border: 0; border-radius: 8px; cursor: pointer }
  button:hover { background: #12544a }
  fieldset { border: 0; margin: 0; padding: 0 }
  :focus-visible { outline: 2px solid #f2b134; outline-offset: 2px }
  @media (max-width: 760px) {
    body { display: block }
    aside { padding: 20px }
    aside h1 { font-size: 26px }
    aside p, aside small { display: none }
    main { padding: 24px 20px }
  }
</style>
<aside>
  <div class="logo"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#0c332e" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 10 12 5 2 10l10 5 10-5v6M6 12v5c3 3 9 3 12 0v-5"/></svg></div>
  <div>
    <h1>Every student record in one place.</h1>
    <p>Scan a student card to mark today's attendance.</p>
  </div>
  <small>School Management System</small>
</aside>
<main>
  <h2>Attendance</h2>
  <div id="box" role="status">Ready. Scan a card.</div>
  <form id="login" hidden>
    <fieldset id="reg" hidden disabled>
      <label>Receptionist name<input id="name" required></label>
    </fieldset>
    <label>Phone<input id="phone" type="tel" required></label>
    <label>Password<input id="password" type="password" minlength="6" required></label>
    <fieldset id="adm" hidden disabled>
      <p>Admin approval</p>
      <label>Admin phone<input id="aphone" type="tel" required></label>
      <label>Admin password<input id="apassword" type="password" required></label>
      <label>Admin code<input id="acode" type="password" required></label>
    </fieldset>
    <button id="go">Log in</button>
  </form>
</main>
<script>
const $ = (id) => document.getElementById(id);
const find = (text) => (text.match(/(?:ATT:|\\/link\\/)([A-Za-z0-9_-]+)/) || [])[1];
let pending = find(location.pathname);
let typed = "";
let school = null; // set when this campus has no receptionist yet

function show(text, color) {
  $("box").textContent = text;
  $("box").style.background = color || "";
  $("box").style.color = color ? "#fff" : "";
}

async function post(url, body, token = localStorage.getItem("scanToken")) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const res = await fetch(url, { method: "POST", headers, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  return { status: res.status, ok: res.ok && data.success !== false, data };
}

async function showForm(code) {
  let info = { registered: true };
  try {
    const res = await fetch("/api/attendance/link/" + code + "/status");
    info = (await res.json()).data;
  } catch {}
  school = info.registered ? null : info;
  for (const id of ["reg", "adm"]) $(id).hidden = $(id).disabled = !school;
  $("go").textContent = school ? "Register" : "Log in";
  $("login").hidden = false;
  show(school ? "Register a receptionist for " + school.school_name + ", " + school.campus : "Receptionist login required");
}

async function register() {
  const admin = await post("/api/auth/login",
    { phone: $("aphone").value, password: $("apassword").value, admin_code: $("acode").value }, null);
  if (!admin.ok) return admin.data.message;
  if (admin.data.data.role !== "admin" || admin.data.data.school_name !== school.school_name) {
    return "Use the admin account of " + school.school_name;
  }
  const r = await post("/api/receptionists",
    { name: $("name").value, phone: $("phone").value, password: $("password").value, campus: school.campus },
    admin.data.token);
  if (!r.ok) return Object.values(r.data.errors || {}).join(". ") || r.data.message;
}

async function mark(code) {
  if (!localStorage.getItem("scanToken")) {
    pending = code;
    return showForm(code);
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
    if (school) {
      const problem = await register();
      if (problem) return show(problem, "#c62828");
      school = null;
      for (const id of ["reg", "adm"]) $(id).hidden = $(id).disabled = true;
      $("go").textContent = "Log in";
    }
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


@attendance_link_bp.get("/link/<token>/status")
def link_status(token):
    """Does this card's school and campus already have a receptionist?"""
    student = users.find_one({"qr_token": token, "role": "student"})
    if not student:
        return ok({"registered": True})
    school = schools.find_one({"_id": student["school_id"]})
    found = users.find_one({"role": "receptionist", "school_id": student["school_id"],
                            "campus": student.get("campus")})
    return ok({"registered": bool(found), "school_name": school["name"], "campus": student.get("campus")})
