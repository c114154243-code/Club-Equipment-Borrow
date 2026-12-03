"""Club equipment borrowing demo: Flask + SQLite.

Data-structure concepts used in this project:
- Dictionary: equipment/loan rows are exposed as keyed dictionaries for lookup.
- List: history records and table rows are rendered/filtered as lists.
- Stack: undo snapshots are stored in SQLite and popped in LIFO order.
"""
from contextlib import contextmanager
from datetime import datetime
import hmac
import json
import os
import secrets
import sqlite3

from flask import Flask, abort, flash, redirect, render_template_string, request, session, url_for
from markupsafe import Markup

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "local-development-secret-change-before-deploy")
DB_PATH = os.environ.get("DATABASE_PATH", "club_equipment.db")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "change-me-now")

SAMPLES = [
    ("E001", "音響麥克風組", 3, "組"), ("E002", "手提式擴音機", 3, "台"),
    ("E003", "單槍投影機", 2, "台"), ("E004", "移動式投影布幕", 2, "組"),
    ("E005", "折疊長桌", 10, "張"), ("E006", "塑膠椅", 40, "張"),
    ("E007", "動力延長線", 3, "卷"), ("E008", "手推車", 3, "台"),
]


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def database():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    with database() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS equipment (
                item_id TEXT PRIMARY KEY, name TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
                available INTEGER NOT NULL CHECK(available >= 0), unit TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS loans (
                id INTEGER PRIMARY KEY AUTOINCREMENT, loan_code TEXT UNIQUE NOT NULL,
                item_id TEXT NOT NULL, borrower TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
                returned INTEGER NOT NULL DEFAULT 0 CHECK(returned >= 0),
                borrowed_at TEXT NOT NULL, returned_at TEXT,
                FOREIGN KEY(item_id) REFERENCES equipment(item_id)
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, details TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS undo_stack (
                id INTEGER PRIMARY KEY AUTOINCREMENT, snapshot TEXT NOT NULL, created_at TEXT NOT NULL
            );
        """)
        if conn.execute("SELECT COUNT(*) FROM equipment").fetchone()[0] == 0:
            conn.executemany("INSERT INTO equipment(item_id,name,quantity,available,unit) VALUES(?,?,?,?,?)",
                             [(i, n, q, q, u) for i, n, q, u in SAMPLES])


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def snapshot(conn):
    """Push current mutable data onto the undo stack before every change."""
    data = {
        "equipment": [dict(r) for r in conn.execute("SELECT * FROM equipment ORDER BY item_id")],
        "loans": [dict(r) for r in conn.execute("SELECT * FROM loans ORDER BY id")],
    }
    conn.execute("INSERT INTO undo_stack(snapshot,created_at) VALUES(?,?)",
                 (json.dumps(data, ensure_ascii=False), now_text()))


def log_action(conn, action, details):
    conn.execute("INSERT INTO history(action,details,created_at) VALUES(?,?,?)",
                 (action, details, now_text()))


def csrf_field():
    token = session.setdefault("csrf_token", secrets.token_hex(24))
    return Markup(f'<input type="hidden" name="csrf_token" value="{token}">')


@app.before_request
def protect_pages():
    if request.endpoint != "login" and not session.get("logged_in"):
        return redirect(url_for("login"))
    if request.method == "POST":
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            abort(400, "表單驗證失敗，請重新載入頁面後再試。")


BASE = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }}｜社團器材借用系統</title><style>
:root{--ink:#172554;--blue:#2563eb;--bg:#f4f7fb;--muted:#64748b}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#1e293b;font:16px/1.6 system-ui,-apple-system,"Noto Sans TC",sans-serif}
header{background:#10234b;color:white;padding:18px max(20px,calc((100% - 1120px)/2));display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}header strong{font-size:20px}nav{display:flex;gap:8px;flex-wrap:wrap}nav a{color:#dbeafe;text-decoration:none;padding:7px 10px;border-radius:8px}nav a:hover{background:#263f70}main{max-width:1120px;margin:28px auto;padding:0 18px}.card{background:white;border:1px solid #e2e8f0;border-radius:14px;padding:22px;margin-bottom:18px;box-shadow:0 4px 16px #0f172a08}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}.stat{font-size:30px;font-weight:750;color:var(--ink)}h1{font-size:27px;color:var(--ink);margin:0 0 18px}h2{font-size:20px;margin-top:0;color:var(--ink)}.muted{color:var(--muted)}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:11px 9px;border-bottom:1px solid #e2e8f0;vertical-align:top}th{color:#475569;background:#f8fafc}form.inline{display:inline-flex;gap:6px;align-items:center}input,select{font:inherit;padding:9px 10px;border:1px solid #cbd5e1;border-radius:8px;max-width:100%}button,.btn{font:inherit;border:0;border-radius:8px;background:var(--blue);color:white;padding:9px 14px;text-decoration:none;cursor:pointer;display:inline-block}button.danger{background:#dc2626}button.secondary,.btn.secondary{background:#475569}.form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;align-items:end}.field{display:grid;gap:5px}.flash{padding:11px 14px;border-radius:9px;background:#dcfce7;margin:10px 0}.warning{background:#fef3c7;padding:12px;border-radius:8px}.pill{padding:3px 9px;border-radius:99px;background:#dbeafe;color:#1d4ed8;white-space:nowrap}footer{text-align:center;color:#64748b;padding:15px}.actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap}@media(max-width:600px){main{margin:18px auto;padding:0 12px}.card{padding:16px;overflow-x:auto}table{min-width:650px}}
</style></head><body><header><strong>📦 社團器材借用登記系統</strong><nav><a href="{{ url_for('dashboard') }}">總覽</a><a href="{{ url_for('equipment_page') }}">器材管理</a><a href="{{ url_for('borrow_page') }}">借出登記</a><a href="{{ url_for('loans_page') }}">借還作業</a><a href="{{ url_for('history_page') }}">歷程查詢</a><a href="{{ url_for('logout') }}">登出</a></nav></header><main>
{% with messages=get_flashed_messages() %}{% for message in messages %}<div class="flash">{{ message }}</div>{% endfor %}{% endwith %}{{ content|safe }}</main><footer>期末專題示範｜Dictionary（編號查找）・List（歷程）・Stack（復原）</footer></body></html>"""


def page(title, body, **context):
    return render_template_string(BASE, title=title,
        content=Markup(render_template_string(body, csrf=csrf_field(), **context)))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", ""), ADMIN_PASSWORD):
            session.clear()
            session["logged_in"] = True
            session["csrf_token"] = secrets.token_hex(24)
            return redirect(url_for("dashboard"))
        flash("密碼錯誤，請再試一次。")
    return page("登入", """<section class=card style="max-width:460px;margin:8vh auto"><h1>管理者登入</h1><p class=muted>登入後可管理器材與借還資料。</p><form method=post><div class=field><label>管理密碼</label><input name=password type=password required autofocus></div><p><button>登入</button></p></form><p class=warning>初次使用密碼為 <b>change-me-now</b>。正式公開部署前，請在主機環境變數設定 ADMIN_PASSWORD 和 SECRET_KEY。</p></section>""")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def dashboard():
    with database() as conn:
        equipment = [dict(r) for r in conn.execute("SELECT * FROM equipment ORDER BY item_id")]
        active = [dict(r) for r in conn.execute("""SELECT l.*,e.name,e.unit FROM loans l JOIN equipment e USING(item_id)
            WHERE l.returned < l.quantity ORDER BY l.id DESC LIMIT 8""")]
        total = sum(e["quantity"] for e in equipment)
        available = sum(e["available"] for e in equipment)
        count = conn.execute("SELECT COUNT(*) FROM loans WHERE returned < quantity").fetchone()[0]
    body = """<h1>管理總覽</h1><div class=grid><section class=card><div class=muted>器材品項</div><div class=stat>{{ equipment|length }}</div></section><section class=card><div class=muted>器材總數</div><div class=stat>{{ total }}</div></section><section class=card><div class=muted>目前可借</div><div class=stat>{{ available }}</div></section><section class=card><div class=muted>尚未全數歸還借用單</div><div class=stat>{{ count }}</div></section></div>
    <section class=card><div class=actions><h2 style="margin-right:auto">近期未結案借用</h2><a class=btn href="{{ url_for('borrow_page') }}">＋ 登記借出</a></div>{% if active %}<table><tr><th>借用單</th><th>器材</th><th>借用人</th><th>借出/已還</th><th>借出時間</th></tr>{% for l in active %}<tr><td>{{ l.loan_code }}</td><td>{{ l.name }}（{{ l.item_id }}）</td><td>{{ l.borrower }}</td><td>{{ l.quantity }}/{{ l.returned }}</td><td>{{ l.borrowed_at }}</td></tr>{% endfor %}</table>{% else %}<p class=muted>目前沒有未歸還借用。</p>{% endif %}</section>
    <section class=card><h2>器材可借一覽</h2><table><tr><th>編號</th><th>名稱</th><th>可借/總數</th></tr>{% for e in equipment %}<tr><td>{{ e.item_id }}</td><td>{{ e.name }}</td><td>{{ e.available }}/{{ e.quantity }}{{ e.unit }}</td></tr>{% endfor %}</table></section>"""
    return page("總覽", body, equipment=equipment, total=total, available=available, count=count, active=active)


@app.route("/equipment", methods=["GET", "POST"])
def equipment_page():
    if request.method == "POST":
        item_id = request.form.get("item_id", "").strip().upper()
        name = request.form.get("name", "").strip()
        unit = request.form.get("unit", "").strip()
        try: quantity = int(request.form.get("quantity", ""))
        except ValueError: quantity = 0
        if not item_id or not name or quantity <= 0 or quantity > 10000:
            flash("請填寫編號、名稱及 1–10000 的整數總數量。")
        else:
            with database() as conn:
                if conn.execute("SELECT 1 FROM equipment WHERE item_id=?", (item_id,)).fetchone():
                    flash("器材編號已存在。")
                else:
                    snapshot(conn)
                    conn.execute("INSERT INTO equipment(item_id,name,quantity,available,unit) VALUES(?,?,?,?,?)",
                                 (item_id, name, quantity, quantity, unit))
                    log_action(conn, "新增器材", f"{item_id} {name}，數量 {quantity}{unit}")
                    flash("器材新增成功。")
        return redirect(url_for("equipment_page"))
    with database() as conn:
        items = [dict(r) for r in conn.execute("SELECT * FROM equipment ORDER BY item_id")]
    body = """<h1>器材資訊管理</h1><section class=card><h2>新增器材</h2><form method=post><div class=form-grid>{{ csrf|safe }}<label class=field>器材編號<input name=item_id placeholder="例如 E009" required maxlength=20></label><label class=field>器材名稱<input name=name required maxlength=80></label><label class=field>總數量<input name=quantity type=number min=1 max=10000 required></label><label class=field>單位<input name=unit placeholder="台、組、張"></label><button>新增器材</button></div></form></section>
    <section class=card><h2>器材清單</h2><table><tr><th>編號</th><th>名稱/單位</th><th>可借/總數</th><th>修改資料</th><th>刪除</th></tr>{% for e in items %}<tr><td>{{ e.item_id }}</td><td>{{ e.name }} / {{ e.unit or '—' }}</td><td>{{ e.available }}/{{ e.quantity }}</td><td><form class=inline method=post action="{{ url_for('edit_equipment',item_id=e.item_id) }}">{{ csrf|safe }}<input name=name value="{{ e.name }}" required aria-label="名稱"><input name=unit value="{{ e.unit }}" aria-label="單位"><input name=quantity type=number min=1 max=10000 value="{{ e.quantity }}" required aria-label="總數"><button class=secondary>儲存</button></form></td><td><form method=post action="{{ url_for('delete_equipment',item_id=e.item_id) }}" onsubmit="return confirm('確定刪除 {{ e.item_id }}？')">{{ csrf|safe }}<button class=danger>刪除</button></form></td></tr>{% endfor %}</table></section>"""
    return page("器材管理", body, items=items)


@app.post("/equipment/<item_id>/edit")
def edit_equipment(item_id):
    name = request.form.get("name", "").strip(); unit = request.form.get("unit", "").strip()
    try: quantity = int(request.form.get("quantity", ""))
    except ValueError: quantity = 0
    with database() as conn:
        item = conn.execute("SELECT * FROM equipment WHERE item_id=?", (item_id,)).fetchone()
        if not item: abort(404)
        borrowed = item["quantity"] - item["available"]
        if not name or quantity < 1 or quantity > 10000 or quantity < borrowed:
            flash(f"資料無效；總數量不可小於目前借出數 {borrowed}。")
        else:
            snapshot(conn)
            conn.execute("UPDATE equipment SET name=?,unit=?,quantity=?,available=? WHERE item_id=?",
                         (name, unit, quantity, quantity-borrowed, item_id))
            log_action(conn, "修改器材", f"{item_id} {name}，總數量改為 {quantity}")
            flash("器材資料已更新。")
    return redirect(url_for("equipment_page"))


@app.post("/equipment/<item_id>/delete")
def delete_equipment(item_id):
    with database() as conn:
        item = conn.execute("SELECT * FROM equipment WHERE item_id=?", (item_id,)).fetchone()
        if not item: abort(404)
        has_loans = conn.execute("SELECT 1 FROM loans WHERE item_id=? LIMIT 1", (item_id,)).fetchone()
        if has_loans:
            flash("此器材已有借用歷程，為保留紀錄不能刪除。")
        else:
            snapshot(conn)
            conn.execute("DELETE FROM equipment WHERE item_id=?", (item_id,))
            log_action(conn, "刪除器材", f"{item_id} {item['name']}")
            flash("器材已刪除。")
    return redirect(url_for("equipment_page"))


@app.route("/borrow", methods=["GET", "POST"])
def borrow_page():
    if request.method == "POST":
        item_id=request.form.get("item_id", "").strip(); borrower=request.form.get("borrower", "").strip()
        try: quantity=int(request.form.get("quantity", ""))
        except ValueError: quantity=0
        with database() as conn:
            item=conn.execute("SELECT * FROM equipment WHERE item_id=?", (item_id,)).fetchone()
            if not borrower or not item or quantity <= 0 or quantity > (item["available"] if item else 0):
                flash("借用資料無效，請確認借用人、器材與可借數量。")
            else:
                snapshot(conn)
                next_id=conn.execute("SELECT COALESCE(MAX(id),0)+1 FROM loans").fetchone()[0]
                code=f"L{next_id:04d}"
                conn.execute("INSERT INTO loans(loan_code,item_id,borrower,quantity,borrowed_at) VALUES(?,?,?,?,?)",
                             (code,item_id,borrower,quantity,now_text()))
                conn.execute("UPDATE equipment SET available=available-? WHERE item_id=?",(quantity,item_id))
                log_action(conn,"借出",f"{code}��{item['name']} {quantity}{item['unit']}｜{borrower}")
                flash(f"借出登記成功，借用單號：{code}")
        return redirect(url_for("loans_page"))
    with database() as conn:
        items=[dict(r) for r in conn.execute("SELECT * FROM equipment WHERE available>0 ORDER BY item_id")]
    body="""<h1>借出登記</h1><section class=card><p class=muted>選擇器材並輸入借用人與數量；系統會檢查庫存並自動產生借用單。</p><form method=post><div class=form-grid>{{ csrf|safe }}<label class=field>器材<select name=item_id required>{% for e in items %}<option value="{{ e.item_id }}">{{ e.item_id }}｜{{ e.name }}（可借 {{ e.available }}{{ e.unit }}）</option>{% endfor %}</select></label><label class=field>借用人姓名<input name=borrower required maxlength=80></label><label class=field>借用數量<input name=quantity type=number min=1 required></label><button {% if not items %}disabled{% endif %}>確認借出</button></div>{% if not items %}<p class=muted>目前沒有可借器材。</p>{% endif %}</form></section>"""
    return page("借出登記",body,items=items)


@app.route("/loans")
def loans_page():
    q=request.args.get("q", "").strip()
    with database() as conn:
        loans=[dict(r) for r in conn.execute("""SELECT l.*,e.name,e.unit FROM loans l JOIN equipment e USING(item_id)
            WHERE (?='' OR l.loan_code LIKE ? OR l.borrower LIKE ? OR l.item_id LIKE ? OR e.name LIKE ?)
            ORDER BY l.id DESC LIMIT 300""",(q,f"%{q}%",f"%{q}%",f"%{q}%",f"%{q}%"))]
    body="""<h1>借還作業</h1><section class=card><form method=get class=actions><input name=q value="{{ q }}" placeholder="搜尋單號、姓名或器材"><button>搜尋</button><a class="btn secondary" href="{{ url_for('loans_page') }}">清除</a></form><p class=muted>可分批歸還；已歸還數量會保留在借用紀錄中。</p><table><tr><th>借用單</th><th>器材</th><th>借用人</th><th>借出數</th><th>已歸還</th><th>狀態</th><th>借出時間</th><th>歸還作業</th></tr>{% for l in loans %}<tr><td>{{ l.loan_code }}</td><td>{{ l.name }}<br><span class=muted>{{ l.item_id }}</span></td><td>{{ l.borrower }}</td><td>{{ l.quantity }}{{ l.unit }}</td><td>{{ l.returned }}{{ l.unit }}</td><td>{% if l.returned == l.quantity %}<span class=pill>已全數歸還</span>{% else %}<span class=pill>借出中</span>{% endif %}</td><td>{{ l.borrowed_at }}</td><td>{% if l.returned < l.quantity %}<form class=inline method=post action="{{ url_for('return_loan',loan_id=l.id) }}">{{ csrf|safe }}<input name=quantity type=number min=1 max="{{ l.quantity-l.returned }}" value="{{ l.quantity-l.returned }}" required style="width:90px"><button>登記歸還</button></form>{% else %}{{ l.returned_at or '—' }}{% endif %}</td></tr>{% else %}<tr><td colspan=8>沒有符合的借用紀錄。</td></tr>{% endfor %}</table></section>"""
    return page("借還作業",body,loans=loans,q=q)


@app.post("/return/<int:loan_id>")
def return_loan(loan_id):
    try: quantity=int(request.form.get("quantity", ""))
    except ValueError: quantity=0
    with database() as conn:
        loan=conn.execute("SELECT * FROM loans WHERE id=?",(loan_id,)).fetchone()
        if not loan: abort(404)
        remaining=loan["quantity"]-loan["returned"]
        if quantity <= 0 or quantity > remaining:
            flash(f"歸還數量無效；此借用單尚欠 {remaining} 件。")
        else:
            snapshot(conn)
            returned=loan["returned"]+quantity
            conn.execute("UPDATE loans SET returned=?,returned_at=? WHERE id=?",
                         (returned,now_text() if returned==loan["quantity"] else None,loan_id))
            conn.execute("UPDATE equipment SET available=available+? WHERE item_id=?",(quantity,loan["item_id"]))
            log_action(conn,"歸還",f"{loan['loan_code']}｜歸還 {quantity} 件｜{loan['borrower']}")
            flash("歸還登記成功。")
    return redirect(url_for("loans_page"))


@app.route("/history")
def history_page():
    q=request.args.get("q", "").strip()
    with database() as conn:
        rows=[dict(r) for r in conn.execute("SELECT * FROM history WHERE (?='' OR action LIKE ? OR details LIKE ?) ORDER BY id DESC LIMIT 500",
                                               (q,f"%{q}%",f"%{q}%"))]
        undo_count=conn.execute("SELECT COUNT(*) FROM undo_stack").fetchone()[0]
    body="""<h1>歷程查詢與操作復原</h1><section class=card><div class=actions><form method=get class=actions><input name=q value="{{ q }}" placeholder="搜尋動作、器材或借用人"><button>查詢</button><a class="btn secondary" href="{{ url_for('history_page') }}">清除</a></form><form method=post action="{{ url_for('undo') }}" onsubmit="return confirm('確定復原最近一次資料操作？')">{{ csrf|safe }}<button class=danger {% if not undo_count %}disabled{% endif %}>復原最近操作（Stack：{{ undo_count }}）</button></form></div><p class=muted>歷程以 List 方式依時間倒序顯示；復原採用 Stack 後進先出。復原不會刪除歷程，而會新增一筆復原紀錄。</p><table><tr><th>時間</th><th>動作</th><th>內容</th></tr>{% for r in rows %}<tr><td>{{ r.created_at }}</td><td>{{ r.action }}</td><td>{{ r.details }}</td></tr>{% else %}<tr><td colspan=3>目前沒有符合的歷程。</td></tr>{% endfor %}</table></section>"""
    return page("歷程查詢",body,rows=rows,q=q,undo_count=undo_count)


@app.post("/undo")
def undo():
    with database() as conn:
        entry=conn.execute("SELECT * FROM undo_stack ORDER BY id DESC LIMIT 1").fetchone()
        if not entry:
            flash("目前沒有可復原的操作。")
        else:
            data=json.loads(entry["snapshot"])
            conn.execute("DELETE FROM loans")
            conn.execute("DELETE FROM equipment")
            conn.executemany("INSERT INTO equipment(item_id,name,quantity,available,unit) VALUES(:item_id,:name,:quantity,:available,:unit)",data["equipment"])
            conn.executemany("INSERT INTO loans(id,loan_code,item_id,borrower,quantity,returned,borrowed_at,returned_at) VALUES(:id,:loan_code,:item_id,:borrower,:quantity,:returned,:borrowed_at,:returned_at)",data["loans"])
            conn.execute("DELETE FROM undo_stack WHERE id=?",(entry["id"],))
            log_action(conn,"復原操作","已還原最近一次器材或借還資料變更")
            flash("最近一次操作已復原。")
    return redirect(url_for("history_page"))


@app.errorhandler(400)
def bad_request(error):
    return page("操作失敗", "<section class=card><h1>表單驗證失敗</h1><p>{{ message }}</p><a class=btn href=\"{{ url_for('dashboard') }}\">回總覽</a></section>", message=getattr(error, "description", "請重新操作。")), 400


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)

