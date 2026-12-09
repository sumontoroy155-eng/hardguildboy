import os
import hmac
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "")
if not app.secret_key:
    raise RuntimeError("Set SECRET_KEY in Railway Variables before starting the app.")

DB_PATH = os.environ.get("DB_PATH", "/data/guilds.db")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def connect_db():
    folder = os.path.dirname(DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect_db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS guilds (
                guild_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                glory INTEGER NOT NULL DEFAULT 0,
                rank INTEGER,
                source TEXT NOT NULL DEFAULT 'manual',
                updated_at TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS members (
                uid TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                name TEXT NOT NULL,
                glory INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(guild_id) REFERENCES guilds(guild_id) ON DELETE CASCADE
            )
        """)

def csrf_token():
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token

app.jinja_env.globals["csrf_token"] = csrf_token

def verify_csrf():
    submitted = request.form.get("_csrf", "")
    expected = session.get("_csrf", "")
    if not expected or not hmac.compare_digest(submitted, expected):
        abort(400, "Invalid form token. Reload the page and try again.")

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapped

def fetch_guild(guild_id):
    with connect_db() as con:
        guild = con.execute(
            "SELECT * FROM guilds WHERE guild_id = ?", (guild_id,)
        ).fetchone()
        if not guild:
            return None
        members = con.execute(
            "SELECT uid, name, glory FROM members WHERE guild_id = ? ORDER BY glory DESC",
            (guild_id,)
        ).fetchall()
    result = dict(guild)
    result["members"] = [dict(row) for row in members]
    return result

@app.get("/")
def home():
    return render_template("index.html")

@app.get("/api/guild/<guild_id>")
def guild_api(guild_id):
    guild_id = guild_id.strip()
    if not guild_id or len(guild_id) > 40:
        return jsonify(error="সঠিক Guild ID দাও।"), 400
    guild = fetch_guild(guild_id)
    if not guild:
        return jsonify(error="এই Guild ID এখনো ডেটাবেজে যোগ করা হয়নি।"), 404
    return jsonify(guild)

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if not ADMIN_PASSWORD:
        return "Railway Variables-এ ADMIN_PASSWORD সেট করা হয়নি।", 503
    if request.method == "POST":
        verify_csrf()
        supplied = request.form.get("password", "")
        if hmac.compare_digest(supplied, ADMIN_PASSWORD):
            session.clear()
            session["is_admin"] = True
            session["_csrf"] = secrets.token_urlsafe(32)
            return redirect(url_for("admin"))
        flash("পাসওয়ার্ড সঠিক নয়।", "error")
    return render_template("login.html")

@app.post("/admin/logout")
@admin_required
def admin_logout():
    verify_csrf()
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin", methods=["GET", "POST"])
@admin_required
def admin():
    if request.method == "POST":
        verify_csrf()
        action = request.form.get("action", "save_guild")
        try:
            if action == "delete":
                guild_id = request.form.get("guild_id", "").strip()
                with connect_db() as con:
                    con.execute("DELETE FROM members WHERE guild_id = ?", (guild_id,))
                    con.execute("DELETE FROM guilds WHERE guild_id = ?", (guild_id,))
                flash("Guild মুছে ফেলা হয়েছে।", "success")
            elif action == "save_member":
                uid = request.form.get("uid", "").strip()
                guild_id = request.form.get("guild_id", "").strip()
                name = request.form.get("member_name", "").strip()
                glory = int(request.form.get("member_glory", "0"))
                if not uid or len(uid) > 40 or not name or len(name) > 80 or glory < 0:
                    raise ValueError("সদস্যের তথ্য সঠিকভাবে দাও।")
                with connect_db() as con:
                    exists = con.execute("SELECT 1 FROM guilds WHERE guild_id=?", (guild_id,)).fetchone()
                    if not exists:
                        raise ValueError("আগে Guild তৈরি করো।")
                    con.execute("""
                        INSERT INTO members(uid,guild_id,name,glory) VALUES(?,?,?,?)
                        ON CONFLICT(uid) DO UPDATE SET
                        guild_id=excluded.guild_id, name=excluded.name, glory=excluded.glory
                    """, (uid, guild_id, name, glory))
                flash("সদস্যের Glory সংরক্ষণ হয়েছে।", "success")
            else:
                guild_id = request.form.get("guild_id", "").strip()
                name = request.form.get("name", "").strip()
                glory = int(request.form.get("glory", "0"))
                rank_text = request.form.get("rank", "").strip()
                rank = int(rank_text) if rank_text else None
                if not guild_id or len(guild_id) > 40:
                    raise ValueError("Guild ID সঠিক নয়।")
                if not name or len(name) > 80 or glory < 0 or (rank is not None and rank < 1):
                    raise ValueError("Guild-এর তথ্য সঠিকভাবে দাও।")
                with connect_db() as con:
                    con.execute("""
                        INSERT INTO guilds(guild_id,name,glory,rank,source,updated_at)
                        VALUES(?,?,?,?,?,?)
                        ON CONFLICT(guild_id) DO UPDATE SET
                        name=excluded.name, glory=excluded.glory, rank=excluded.rank,
                        source='manual', updated_at=excluded.updated_at
                    """, (guild_id, name, glory, rank, "manual", utc_now()))
                flash("Guild Glory সংরক্ষণ হয়েছে।", "success")
        except (ValueError, TypeError) as exc:
            flash(str(exc), "error")
        return redirect(url_for("admin"))

    with connect_db() as con:
        guilds = con.execute("SELECT * FROM guilds ORDER BY glory DESC").fetchall()
    return render_template("admin.html", guilds=guilds)

@app.get("/health")
def health():
    return jsonify(status="ok", app="BMN GUILD GLORY BOT")

# API integration is intentionally not enabled until you have an official,
# authorized provider endpoint and its documented response format.
# Never enter Free Fire account passwords, access tokens, or session cookies here.

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
