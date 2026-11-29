from contextlib import asynccontextmanager, contextmanager
from datetime import date
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

DB_PATH = Path(__file__).resolve().parent.parent / "lifeos.db"


@contextmanager
def connect():
    """Yield a configured SQLite connection and always close it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS habits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS habit_checkins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
                day TEXT NOT NULL,
                UNIQUE(habit_id, day)
            );
            """
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="LifeOS",
    version="0.1.0",
    description="A local-first personal dashboard for tasks and habits.",
    lifespan=lifespan,
)


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class TaskUpdate(BaseModel):
    done: bool


class HabitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


def clean_text(value: str, label: str) -> str:
    value = value.strip()
    if not value:
        raise HTTPException(status_code=422, detail=f"{label} cannot be blank")
    return value


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> HTMLResponse:
    return HTMLResponse(HTML)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/tasks")
def list_tasks() -> list[dict]:
    with connect() as db:
        rows = db.execute(
            "SELECT id, title, done, created_at FROM tasks ORDER BY done, id DESC"
        ).fetchall()
    return [{**dict(row), "done": bool(row["done"])} for row in rows]


@app.post("/api/tasks", status_code=201)
def create_task(payload: TaskCreate) -> dict:
    title = clean_text(payload.title, "Task title")
    with connect() as db:
        cur = db.execute("INSERT INTO tasks(title) VALUES (?)", (title,))
        row = db.execute(
            "SELECT id, title, done, created_at FROM tasks WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
    return {**dict(row), "done": bool(row["done"])}


@app.patch("/api/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdate) -> dict:
    with connect() as db:
        cur = db.execute(
            "UPDATE tasks SET done = ? WHERE id = ?",
            (int(payload.done), task_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Task not found")
        row = db.execute(
            "SELECT id, title, done, created_at FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
    return {**dict(row), "done": bool(row["done"])}


@app.delete("/api/tasks/{task_id}", status_code=204)
def delete_task(task_id: int) -> Response:
    with connect() as db:
        cur = db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Task not found")
    return Response(status_code=204)


@app.get("/api/habits")
def list_habits() -> list[dict]:
    today = date.today().isoformat()
    with connect() as db:
        rows = db.execute(
            """
            SELECT h.id, h.name,
                   EXISTS(
                       SELECT 1 FROM habit_checkins c
                       WHERE c.habit_id = h.id AND c.day = ?
                   ) AS checked
            FROM habits h
            ORDER BY h.id DESC
            """,
            (today,),
        ).fetchall()
    return [{**dict(row), "checked": bool(row["checked"])} for row in rows]


@app.post("/api/habits", status_code=201)
def create_habit(payload: HabitCreate) -> dict:
    name = clean_text(payload.name, "Habit name")
    try:
        with connect() as db:
            cur = db.execute("INSERT INTO habits(name) VALUES (?)", (name,))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="That habit already exists") from exc
    return {"id": cur.lastrowid, "name": name, "checked": False}


@app.post("/api/habits/{habit_id}/checkin")
def checkin_habit(habit_id: int) -> dict:
    today = date.today().isoformat()
    with connect() as db:
        exists = db.execute(
            "SELECT id FROM habits WHERE id = ?", (habit_id,)
        ).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        db.execute(
            "INSERT OR IGNORE INTO habit_checkins(habit_id, day) VALUES (?, ?)",
            (habit_id, today),
        )
    return {"habit_id": habit_id, "day": today, "checked": True}


@app.get("/api/summary")
def summary() -> dict[str, int]:
    today = date.today().isoformat()
    with connect() as db:
        tasks = db.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(done), 0) AS completed FROM tasks"
        ).fetchone()
        habits = db.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(
                       EXISTS(
                           SELECT 1 FROM habit_checkins c
                           WHERE c.habit_id = h.id AND c.day = ?
                       )
                   ), 0) AS completed
            FROM habits h
            """,
            (today,),
        ).fetchone()
    return {
        "tasks_total": tasks["total"],
        "tasks_completed": tasks["completed"],
        "habits_total": habits["total"],
        "habits_completed_today": habits["completed"],
    }


HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#f4f6f8">
<title>LifeOS — Your day, in focus</title>
<style>
:root{font-family:Inter,ui-sans-serif,system-ui,-apple-system,sans-serif;color:#20242b;background:#f4f6f8}
*{box-sizing:border-box}body{max-width:960px;margin:40px auto;padding:0 20px}
header{display:flex;align-items:flex-start;justify-content:space-between;gap:16px}
h1{font-size:32px;letter-spacing:-1px;margin:0 0 5px}.muted{color:#68717d}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:24px}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:22px}
.card,.stat{background:#fff;border:1px solid #e4e8ed;border-radius:14px}
.card{padding:20px;box-shadow:0 4px 18px #1c273305}.stat{padding:14px 16px}
.stat b{display:block;font-size:25px;letter-spacing:-.5px}.stat span{font-size:13px;color:#68717d}
h2{font-size:18px;margin:0 0 15px}
form{display:flex;gap:8px}input[type=text]{min-width:0;flex:1;padding:11px 12px;border:1px solid #d7dde5;border-radius:8px;font:inherit}
button{padding:10px 14px;border:0;border-radius:8px;background:#202a36;color:#fff;font:inherit;cursor:pointer}
button:focus-visible,input:focus-visible{outline:3px solid #89b4f8;outline-offset:2px}
.item{display:flex;align-items:center;gap:10px;padding:11px 0;border-bottom:1px solid #eef0f3}
.item:last-child{border:0}.item span{flex:1;overflow-wrap:anywhere}
.item .done{text-decoration:line-through;color:#8b929b}
.item input{width:17px;height:17px}.delete{background:#f0f2f5;color:#3e4650;padding:7px 10px}
.empty{color:#89919b;padding:14px 0;font-size:14px}
#notice{min-height:20px;margin-top:12px;font-size:13px;color:#a33}
@media(max-width:650px){body{margin:24px auto}.grid{grid-template-columns:1fr}header{flex-direction:column}.stats{gap:8px}}
</style>
</head>
<body>
<header>
  <div><h1>LifeOS</h1><div class="muted">A calmer place to organize your day.</div></div>
  <div id="date" class="muted"></div>
</header>
<section class="stats" aria-label="Today's progress">
  <div class="stat"><b id="taskstat">0/0</b><span>Tasks completed</span></div>
  <div class="stat"><b id="habitstat">0/0</b><span>Habits completed today</span></div>
</section>
<main class="grid">
  <section class="card" aria-labelledby="tasks-heading">
    <h2 id="tasks-heading">Tasks</h2>
    <form id="taskform"><input id="taskinput" type="text" placeholder="What needs doing?" maxlength="200" required aria-label="New task"><button>Add</button></form>
    <div id="tasks" aria-live="polite"></div>
  </section>
  <section class="card" aria-labelledby="habits-heading">
    <h2 id="habits-heading">Daily habits</h2>
    <form id="habitform"><input id="habitinput" type="text" placeholder="Add a habit" maxlength="80" required aria-label="New habit"><button>Add</button></form>
    <div id="habits" aria-live="polite"></div>
  </section>
</main>
<div id="notice" role="status" aria-live="polite"></div>
<script>
const $ = selector => document.querySelector(selector);
$('#date').textContent = new Date().toLocaleDateString(undefined,{weekday:'long',year:'numeric',month:'long',day:'numeric'});
async function api(path, options={}) {
  const response = await fetch(path,{headers:{'Content-Type':'application/json'},...options});
  if (!response.ok) {
    let message = 'Something went wrong.';
    try { message = (await response.json()).detail || message; } catch (_) {}
    throw new Error(message);
  }
  return response.status === 204 ? null : response.json();
}
function escapeHtml(value) {
  return value.replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
}
function notify(message='') { $('#notice').textContent = message; }
async function refresh() {
  try {
    const [tasks,habits,stats] = await Promise.all([api('/api/tasks'),api('/api/habits'),api('/api/summary')]);
    $('#taskstat').textContent = stats.tasks_completed + '/' + stats.tasks_total;
    $('#habitstat').textContent = stats.habits_completed_today + '/' + stats.habits_total;
    $('#tasks').innerHTML = tasks.length ? tasks.map(task =>
      '<div class="item"><input type="checkbox" aria-label="Complete '+escapeHtml(task.title)+'" '+(task.done?'checked':'')+' onchange="toggleTask('+task.id+',this.checked)"><span class="'+(task.done?'done':'')+'">'+escapeHtml(task.title)+'</span><button class="delete" onclick="removeTask('+task.id+')">Delete</button></div>'
    ).join('') : '<div class="empty">No tasks yet. Add your first one above.</div>';
    $('#habits').innerHTML = habits.length ? habits.map(habit =>
      '<div class="item"><input type="checkbox" aria-label="Check in for '+escapeHtml(habit.name)+'" '+(habit.checked?'checked disabled':'')+' onchange="checkHabit('+habit.id+')"><span>'+escapeHtml(habit.name)+'</span><small class="muted">'+(habit.checked?'Done today':'Today')+'</small></div>'
    ).join('') : '<div class="empty">Add a small habit you want to repeat.</div>';
    notify();
  } catch(error) { notify(error.message); }
}
window.toggleTask = async (id,done) => { try { await api('/api/tasks/'+id,{method:'PATCH',body:JSON.stringify({done})}); await refresh(); } catch(e){notify(e.message);} };
window.removeTask = async id => { try { await api('/api/tasks/'+id,{method:'DELETE'}); await refresh(); } catch(e){notify(e.message);} };
window.checkHabit = async id => { try { await api('/api/habits/'+id+'/checkin',{method:'POST'}); await refresh(); } catch(e){notify(e.message);} };
$('#taskform').addEventListener('submit',async event=>{
  event.preventDefault(); const input=$('#taskinput');
  try { await api('/api/tasks',{method:'POST',body:JSON.stringify({title:input.value})}); input.value=''; await refresh(); }
  catch(e){notify(e.message);}
});
$('#habitform').addEventListener('submit',async event=>{
  event.preventDefault(); const input=$('#habitinput');
  try { await api('/api/habits',{method:'POST',body:JSON.stringify({name:input.value})}); input.value=''; await refresh(); }
  catch(e){notify(e.message);}
});
refresh();
</script>
</body>
</html>"""
