"""
VendorBridge ERP — Flask Application
Converted from vendorbridge_erp.html
"""

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
import sqlite3, os
from datetime import datetime, date
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = "vendorbridge-secret-2024"
DB = os.path.join(os.path.dirname(__file__), "vendorbridge.db")


# ── Database helpers ────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS vendors (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        name      TEXT NOT NULL,
        category  TEXT,
        gst       TEXT,
        email     TEXT,
        phone     TEXT,
        city      TEXT,
        address   TEXT,
        rating    REAL DEFAULT 0,
        status    TEXT DEFAULT 'Active',
        created   TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS rfqs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        rfq_id      TEXT UNIQUE,
        title       TEXT NOT NULL,
        category    TEXT,
        deadline    TEXT,
        quantity    INTEGER,
        budget      REAL,
        details     TEXT,
        status      TEXT DEFAULT 'Active',
        vendors_cnt INTEGER DEFAULT 0,
        responses   INTEGER DEFAULT 0,
        created     TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS quotations (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        rfq_id          INTEGER REFERENCES rfqs(id),
        vendor_id       INTEGER REFERENCES vendors(id),
        unit_price      REAL,
        total_price     REAL,
        delivery_days   INTEGER,
        validity_days   INTEGER,
        notes           TEXT,
        status          TEXT DEFAULT 'Draft',
        created         TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS purchase_orders (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        po_number       TEXT UNIQUE,
        rfq_id          INTEGER REFERENCES rfqs(id),
        vendor_id       INTEGER REFERENCES vendors(id),
        amount          REAL,
        delivery_addr   TEXT,
        expected_del    TEXT,
        instructions    TEXT,
        order_date      TEXT DEFAULT CURRENT_TIMESTAMP,
        status          TEXT DEFAULT 'Pending'
    );

    CREATE TABLE IF NOT EXISTS invoices (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        inv_number  TEXT UNIQUE,
        po_id       INTEGER REFERENCES purchase_orders(id),
        inv_date    TEXT,
        due_date    TEXT,
        tax_rate    REAL DEFAULT 18,
        notes       TEXT,
        status      TEXT DEFAULT 'Pending',
        created     TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS approvals (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        ref_type    TEXT,
        ref_id      INTEGER,
        ref_label   TEXT,
        vendor      TEXT,
        amount      REAL,
        category    TEXT,
        remarks     TEXT,
        status      TEXT DEFAULT 'Pending',
        submitted   TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS activity_logs (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        user    TEXT,
        action  TEXT,
        module  TEXT,
        ts      TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        created TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.commit()
    conn.close()


# ── Context helper ──────────────────────────────────────────────────────────
def get_counts():
    conn = get_db()
    c = conn.cursor()
    counts = {
        "pending_approvals": c.execute("SELECT COUNT(*) FROM approvals WHERE status='Pending'").fetchone()[0],
        "active_rfqs":       c.execute("SELECT COUNT(*) FROM rfqs WHERE status='Active'").fetchone()[0],
        "total_vendors":     c.execute("SELECT COUNT(*) FROM vendors").fetchone()[0],
        "purchase_orders":   c.execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0],
    }
    conn.close()
    return counts


# ── Auth decorator ──────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


# ── Routes ──────────────────────────────────────────────────────────────────
@app.route("/")
def landing():
    if 'user_id' in session:
        return redirect(url_for('dashboard_view'))
    return render_template("landing.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard_view'))
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password"], password):
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            session['user_email'] = user['email']
            flash('Welcome back, ' + user['name'] + '!', 'success')
            return redirect(url_for('dashboard_view'))
        flash('Invalid email or password.', 'danger')
    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if 'user_id' in session:
        return redirect(url_for('dashboard_view'))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not name or not email or not password:
            flash('All fields are required.', 'danger')
            return render_template("signup.html")
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template("signup.html")
        conn = get_db()
        existing = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if existing:
            conn.close()
            flash('Email already registered. Please log in.', 'danger')
            return render_template("signup.html")
        conn.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)",
                     (name, email, generate_password_hash(password)))
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        session['user_id'] = user['id']
        session['user_name'] = user['name']
        session['user_email'] = user['email']
        conn.close()
        flash('Account created successfully! Welcome to VendorBridge.', 'success')
        return redirect(url_for('dashboard_view'))
    return render_template("signup.html")


@app.route("/logout")
def logout():
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('landing'))


@app.route("/dashboard")
@login_required
def dashboard_view():
    conn = get_db()
    recent_pos = conn.execute("""
        SELECT po.po_number, v.name vendor_name, po.amount, po.status
        FROM purchase_orders po JOIN vendors v ON po.vendor_id=v.id
        ORDER BY po.id DESC LIMIT 4
    """).fetchall()
    pending_approvals = conn.execute("""
        SELECT ref_label, vendor, amount, status, submitted FROM approvals
        WHERE status='Pending' ORDER BY id DESC LIMIT 4
    """).fetchall()
    cat_spend = conn.execute("""
        SELECT r.category, COALESCE(SUM(po.amount),0) total
        FROM purchase_orders po
        JOIN rfqs r ON po.rfq_id=r.id
        GROUP BY r.category ORDER BY total DESC
    """).fetchall()
    conn.close()
    return render_template("dashboard.html", counts=get_counts(),
                           recent_pos=recent_pos, pending_approvals=pending_approvals,
                           cat_spend=cat_spend, page="dashboard")


@app.route("/vendors", methods=["GET","POST"])
@login_required
def vendors():
    conn = get_db()
    if request.method == "POST":
        conn.execute("""INSERT INTO vendors (name,category,gst,email,phone,city,address)
                        VALUES (?,?,?,?,?,?,?)""",
                     (request.form["name"], request.form["category"], request.form["gst"],
                      request.form["email"], request.form["phone"], request.form["city"],
                      request.form["address"]))
        conn.execute("INSERT INTO activity_logs (user,action,module) VALUES (?,?,?)",
                     (session.get('user_name','System'), f"Registered vendor {request.form['name']}", "Vendors"))
        conn.commit()
        flash("Vendor registered successfully.", "success")
        return redirect(url_for("vendors"))

    search  = request.args.get("q","")
    cat     = request.args.get("cat","")
    status  = request.args.get("status","")
    query   = "SELECT * FROM vendors WHERE 1=1"
    params  = []
    if search:  query += " AND name LIKE ?";     params.append(f"%{search}%")
    if cat:     query += " AND category=?";      params.append(cat)
    if status:  query += " AND status=?";        params.append(status)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return render_template("vendors.html", vendors=rows, counts=get_counts(),
                           search=search, cat=cat, status=status, page="vendors")


@app.route("/rfq", methods=["GET","POST"])
@login_required
def rfq():
    conn = get_db()
    if request.method == "POST":
        last = conn.execute("SELECT MAX(id) FROM rfqs").fetchone()[0] or 0
        year = datetime.now().year
        rfq_id = f"RFQ-{year}-{last+1:03d}"
        conn.execute("""INSERT INTO rfqs (rfq_id,title,category,deadline,quantity,budget,details)
                        VALUES (?,?,?,?,?,?,?)""",
                     (rfq_id, request.form["title"], request.form["category"],
                      request.form["deadline"], request.form["quantity"], request.form["budget"],
                      request.form["details"]))
        conn.execute("INSERT INTO activity_logs (user,action,module) VALUES (?,?,?)",
                     (session.get('user_name','System'), f"{rfq_id} created", "RFQ"))
        conn.commit()
        flash(f"RFQ {rfq_id} created.", "success")
        return redirect(url_for("rfq"))

    rows = conn.execute("SELECT * FROM rfqs ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("rfq.html", rfqs=rows, counts=get_counts(), page="rfq")


@app.route("/quotations", methods=["GET","POST"])
@login_required
def quotations():
    conn = get_db()
    if request.method == "POST":
        conn.execute("""INSERT INTO quotations (rfq_id,vendor_id,unit_price,total_price,
                        delivery_days,validity_days,notes,status)
                        VALUES (?,?,?,?,?,?,?,?)""",
                     (request.form["rfq_id"], request.form["vendor_id"],
                      request.form["unit_price"], request.form["total_price"],
                      request.form["delivery_days"], request.form["validity_days"],
                      request.form["notes"],
                      "Submitted" if "submit" in request.form else "Draft"))
        conn.execute("INSERT INTO activity_logs (user,action,module) VALUES (?,?,?)",
                     (session.get('user_name','System'), f"Quotation submitted for RFQ #{request.form['rfq_id']}", "Quotations"))
        conn.commit()
        flash("Quotation submitted.", "success")
        return redirect(url_for("quotations"))

    rfqs = conn.execute("SELECT id,rfq_id,title FROM rfqs WHERE status IN ('Active','Closing')").fetchall()
    quotes = conn.execute("""
        SELECT q.*, r.rfq_id rfq_label, r.title rfq_title, v.name vendor_name
        FROM quotations q
        JOIN rfqs r ON q.rfq_id=r.id
        JOIN vendors v ON q.vendor_id=v.id
        ORDER BY q.id DESC
    """).fetchall()
    # Group by rfq
    rfq_groups = {}
    for q in quotes:
        key = q["rfq_label"]
        rfq_groups.setdefault(key, {"title":q["rfq_title"],"quotes":[]})
        rfq_groups[key]["quotes"].append(q)
    vendors_list = conn.execute("SELECT id,name FROM vendors WHERE status='Active'").fetchall()
    conn.close()
    return render_template("quotations.html", rfqs=rfqs, rfq_groups=rfq_groups,
                           vendors_list=vendors_list, counts=get_counts(), page="quotations")


@app.route("/compare")
@login_required
def compare():
    conn = get_db()
    rfq_id = request.args.get("rfq_id")
    active_rfqs = conn.execute("SELECT id,rfq_id,title FROM rfqs WHERE status IN ('Active','Closing','Awarded')").fetchall()
    quotes = []
    selected_rfq = None
    if rfq_id:
        selected_rfq = conn.execute("SELECT * FROM rfqs WHERE id=?", (rfq_id,)).fetchone()
        quotes = conn.execute("""
            SELECT q.*, v.name vendor_name, v.rating, v.city
            FROM quotations q JOIN vendors v ON q.vendor_id=v.id
            WHERE q.rfq_id=? AND q.status='Submitted'
            ORDER BY q.total_price ASC
        """, (rfq_id,)).fetchall()
    elif active_rfqs:
        return redirect(url_for("compare", rfq_id=active_rfqs[0]["id"]))
    conn.close()
    return render_template("compare.html", active_rfqs=active_rfqs, quotes=quotes,
                           selected_rfq=selected_rfq, counts=get_counts(), page="compare")


@app.route("/approvals", methods=["GET","POST"])
@login_required
def approvals():
    conn = get_db()
    if request.method == "POST":
        action  = request.form["action"]
        appr_id = request.form["approval_id"]
        remarks = request.form.get("remarks","")
        row     = conn.execute("SELECT * FROM approvals WHERE id=?", (appr_id,)).fetchone()
        new_status = "Approved" if action=="approve" else "Rejected"
        conn.execute("UPDATE approvals SET status=?,remarks=? WHERE id=?", (new_status,remarks,appr_id))
        conn.execute("INSERT INTO activity_logs (user,action,module) VALUES (?,?,?)",
                     (session.get('user_name','System'), f"{row['ref_label']} {new_status}", "Approvals"))
        if action == "approve":
            # auto-create PO
            last = conn.execute("SELECT MAX(id) FROM purchase_orders").fetchone()[0] or 0
            year = datetime.now().year
            po_num = f"PO-{year}-{last+1:03d}"
            conn.execute("INSERT INTO purchase_orders (po_number,rfq_id,vendor_id,amount,status) VALUES (?,0,0,?,?)",
                         (po_num, row["amount"], "Pending"))
            flash(f"Approved! Purchase Order {po_num} generated.", "success")
        else:
            flash("Rejected. Notification sent to Procurement Officer.", "danger")
        conn.commit()
        return redirect(url_for("approvals"))

    rows    = conn.execute("SELECT * FROM approvals ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("approvals.html", approvals=rows, counts=get_counts(), page="approvals")


@app.route("/purchase_orders", methods=["GET","POST"])
@login_required
def purchase_orders():
    conn = get_db()
    if request.method == "POST":
        last   = conn.execute("SELECT MAX(id) FROM purchase_orders").fetchone()[0] or 0
        year   = datetime.now().year
        po_num = f"PO-{year}-{last+1:03d}"
        conn.execute("""INSERT INTO purchase_orders
                        (po_number,rfq_id,vendor_id,amount,delivery_addr,expected_del,instructions)
                        VALUES (?,?,?,0,?,?,?)""",
                     (po_num, request.form.get("rfq_id",0),
                      request.form.get("vendor_id",0),
                      request.form["delivery_addr"], request.form["expected_del"],
                      request.form["instructions"]))
        conn.execute("INSERT INTO activity_logs (user,action,module) VALUES (?,?,?)",
                     (session.get('user_name','System'), f"{po_num} created", "Purchase Orders"))
        conn.commit()
        flash(f"Purchase Order {po_num} generated.", "success")
        return redirect(url_for("purchase_orders"))

    rows = conn.execute("""
        SELECT po.*, v.name vendor_name, r.rfq_id rfq_label
        FROM purchase_orders po
        LEFT JOIN vendors v ON po.vendor_id=v.id
        LEFT JOIN rfqs r ON po.rfq_id=r.id
        ORDER BY po.id DESC
    """).fetchall()
    rfqs    = conn.execute("SELECT id,rfq_id FROM rfqs").fetchall()
    vendors = conn.execute("SELECT id,name FROM vendors WHERE status='Active'").fetchall()

    metrics = {
        "total_value": conn.execute("SELECT COALESCE(SUM(amount),0) FROM purchase_orders").fetchone()[0],
        "delivered":   conn.execute("SELECT COUNT(*) FROM purchase_orders WHERE status='Delivered'").fetchone()[0],
        "shipped":     conn.execute("SELECT COUNT(*) FROM purchase_orders WHERE status='Shipped'").fetchone()[0],
        "pending":     conn.execute("SELECT COUNT(*) FROM purchase_orders WHERE status='Pending'").fetchone()[0],
    }
    conn.close()
    return render_template("purchase_orders.html", pos=rows, rfqs=rfqs, vendors=vendors,
                           metrics=metrics, counts=get_counts(), page="purchase_orders")


@app.route("/invoices", methods=["GET","POST"])
@login_required
def invoices():
    conn = get_db()
    if request.method == "POST":
        last   = conn.execute("SELECT MAX(id) FROM invoices").fetchone()[0] or 0
        year   = datetime.now().year
        inv_num = f"INV-{year}-{last+1:03d}"
        conn.execute("""INSERT INTO invoices (inv_number,po_id,inv_date,due_date,tax_rate,notes)
                        VALUES (?,?,?,?,?,?)""",
                     (inv_num, request.form["po_id"], request.form["inv_date"],
                      request.form["due_date"], request.form["tax_rate"], request.form["notes"]))
        conn.execute("INSERT INTO activity_logs (user,action,module) VALUES (?,?,?)",
                     (session.get('user_name','System'), f"{inv_num} generated", "Invoices"))
        conn.commit()
        flash(f"Invoice {inv_num} generated.", "success")
        return redirect(url_for("invoices"))

    rows = conn.execute("""
        SELECT inv.*, po.po_number, v.name vendor_name, po.amount po_amount
        FROM invoices inv
        JOIN purchase_orders po ON inv.po_id=po.id
        JOIN vendors v ON po.vendor_id=v.id
        ORDER BY inv.id DESC
    """).fetchall()
    pos = conn.execute("SELECT id,po_number FROM purchase_orders").fetchall()
    # Show the first invoice as preview
    preview = rows[0] if rows else None
    conn.close()
    return render_template("invoices.html", invoices=rows, pos=pos, preview=preview,
                           counts=get_counts(), page="invoices")


@app.route("/logs")
@login_required
def logs():
    conn = get_db()
    rows = conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 50").fetchall()
    # Build dynamic notifications from real data
    notifs = []
    pending_count = conn.execute("SELECT COUNT(*) FROM approvals WHERE status='Pending'").fetchone()[0]
    if pending_count > 0:
        notifs.append({"color":"amber", "title":f"{pending_count} approval(s) pending your review", "sub":"Check the Approvals page"})
    closing_rfqs = conn.execute("SELECT rfq_id, deadline FROM rfqs WHERE status='Active' AND deadline >= date('now') ORDER BY deadline ASC LIMIT 1").fetchone()
    if closing_rfqs:
        notifs.append({"color":"blue", "title":f"{closing_rfqs['rfq_id']} deadline: {closing_rfqs['deadline']}", "sub":"Review responses before closing"})
    shipped = conn.execute("SELECT po.po_number, po.expected_del FROM purchase_orders po WHERE po.status='Shipped' LIMIT 1").fetchone()
    if shipped:
        notifs.append({"color":"green", "title":f"{shipped['po_number']} shipped", "sub":f"Expected delivery: {shipped['expected_del'] or 'TBD'}"})
    pending_inv = conn.execute("SELECT inv_number FROM invoices WHERE status='Pending' LIMIT 1").fetchone()
    if pending_inv:
        notifs.append({"color":"red", "title":f"Invoice {pending_inv['inv_number']} pending", "sub":"Needs review and processing"})
    if not notifs:
        notifs.append({"color":"green", "title":"All caught up!", "sub":"No pending notifications"})
    audit = conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 10").fetchall()
    conn.close()
    return render_template("logs.html", logs=rows, notifs=notifs, audit=audit,
                           counts=get_counts(), page="logs")


@app.route("/reports")
@login_required
def reports():
    conn = get_db()
    vendor_rows = conn.execute("""
        SELECT v.name, COUNT(po.id) orders,
               ROUND(AVG(po.amount),0) avg_amt,
               v.rating, COALESCE(SUM(po.amount),0) spend
        FROM vendors v LEFT JOIN purchase_orders po ON po.vendor_id=v.id
        GROUP BY v.id ORDER BY spend DESC
    """).fetchall()
    # Compute real summary metrics
    total_spend = conn.execute("SELECT COALESCE(SUM(amount),0) FROM purchase_orders").fetchone()[0]
    total_po_count = conn.execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0]
    avg_po = total_spend / total_po_count if total_po_count else 0
    delivered = conn.execute("SELECT COUNT(*) FROM purchase_orders WHERE status='Delivered'").fetchone()[0]
    on_time_pct = round(delivered * 100 / total_po_count) if total_po_count else 0
    # Category-wise spending for the bar chart
    cat_spend = conn.execute("""
        SELECT r.category, COALESCE(SUM(po.amount),0) total
        FROM purchase_orders po
        JOIN rfqs r ON po.rfq_id=r.id
        GROUP BY r.category ORDER BY total DESC
    """).fetchall()
    conn.close()
    metrics = {
        "total_spend": total_spend,
        "avg_po": avg_po,
        "total_orders": total_po_count,
        "on_time_pct": on_time_pct,
        "delivered": delivered,
    }
    return render_template("reports.html", vendors=vendor_rows, metrics=metrics,
                           cat_spend=cat_spend, counts=get_counts(), page="reports")


@app.route("/api/approve/<int:appr_id>", methods=["POST"])
def api_approve(appr_id):
    conn = get_db()
    action = request.json.get("action","approve")
    status = "Approved" if action=="approve" else "Rejected"
    conn.execute("UPDATE approvals SET status=? WHERE id=?", (status, appr_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "status": status})


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
