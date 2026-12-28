"""Read-only monitoring inventory foundation.

Vendor polling adapters are intentionally not enabled until each OLT model/firmware
and its supported read-only CLI/SNMP commands are validated.
"""
from datetime import datetime
from flask import Blueprint, request, redirect, flash
from app import app, conn, auth, page, log

bp = Blueprint("monitoring", __name__)

def init_monitoring():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS pon_ports(
          id INTEGER PRIMARY KEY, olt_id INTEGER NOT NULL, pon_name TEXT NOT NULL,
          admin_state TEXT DEFAULT 'Unknown', description TEXT DEFAULT '',
          created_at TEXT NOT NULL, UNIQUE(olt_id, pon_name));
        CREATE TABLE IF NOT EXISTS onus(
          id INTEGER PRIMARY KEY, olt_id INTEGER NOT NULL, pon_name TEXT NOT NULL,
          onu_id TEXT NOT NULL, serial TEXT DEFAULT '', name TEXT DEFAULT '',
          status TEXT DEFAULT 'Unknown', rx_power REAL, last_updated TEXT NOT NULL,
          UNIQUE(olt_id, pon_name, onu_id));
        CREATE TABLE IF NOT EXISTS signal_history(
          id INTEGER PRIMARY KEY, onu_id INTEGER NOT NULL, rx_power REAL,
          status TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'manual',
          recorded_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS alarms(
          id INTEGER PRIMARY KEY, olt_id INTEGER NOT NULL, onu_id INTEGER,
          severity TEXT NOT NULL, message TEXT NOT NULL,
          state TEXT NOT NULL DEFAULT 'Open', created_at TEXT NOT NULL,
          cleared_at TEXT DEFAULT '');
        """)
init_monitoring()

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

@bp.get("/monitoring")
@auth
def overview():
    with conn() as c:
        olts=c.execute("SELECT id,name,brand,model,status FROM olts ORDER BY name").fetchall()
        ports=c.execute("SELECT COUNT(*) n FROM pon_ports").fetchone()["n"]
        onus=c.execute("SELECT COUNT(*) n FROM onus").fetchone()["n"]
        online=c.execute("SELECT COUNT(*) n FROM onus WHERE status='Online'").fetchone()["n"]
        open_alarms=c.execute("SELECT COUNT(*) n FROM alarms WHERE state='Open'").fetchone()["n"]
        recent=c.execute("""SELECT a.*,o.name olt_name FROM alarms a LEFT JOIN olts o ON o.id=a.olt_id
                            ORDER BY a.id DESC LIMIT 8""").fetchall()
    return page("""
    <h1>Monitoring Center</h1>
    <p class="muted">Monitoring inventory and alarm workspace. Live polling is not active until a validated vendor adapter is configured.</p>
    <div class="stats">
      <div class="stat">PON Ports<b>{{ports}}</b></div><div class="stat">ONU Records<b>{{onus}}</b></div>
      <div class="stat">ONU Online <b style="color:#12966a">{{online}}</b></div>
      <div class="stat">Open Alarms<b style="color:#ce4652">{{alarms}}</b></div>
    </div>
    <section class="card"><h2>OLT Devices</h2><div class="wrap"><table>
    <tr><th>OLT</th><th>Vendor / Model</th><th>Connection</th><th>Monitoring</th></tr>
    {% for x in olts %}<tr><td>{{x.name}}</td><td>{{x.brand}} · {{x.model or 'Model not set'}}</td><td>{{x.status}}</td><td><span class="tag">Adapter pending</span></td></tr>{% else %}<tr><td colspan="4">Add OLT devices first.</td></tr>{% endfor %}
    </table></div></section>
    <section class="card"><h2>Monitoring Modules</h2>
    <p><a class="btn" href="/monitoring/ports">PON Ports</a> <a class="btn" href="/monitoring/onus">ONU Inventory</a> <a class="btn" href="/monitoring/alarms">Alarms</a> <a class="btn" href="/monitoring/history">Signal History</a></p>
    <p class="muted">ONU/port records can be entered for the initial inventory. They are labelled as manual records and must not be treated as live OLT telemetry.</p></section>
    <section class="card"><h2>Recent Alarms</h2>{% for a in recent %}<p><b>{{a.severity}}</b> · {{a.olt_name or 'OLT'}} · {{a.message}} <small>{{a.created_at}}</small></p>{% else %}<p class="muted">No alarms recorded.</p>{% endfor %}</section>
    """,ports=ports,onus=onus,online=online,alarms=open_alarms,olts=olts,recent=recent)

@bp.route("/monitoring/ports", methods=["GET","POST"])
@auth
def ports():
    if request.method=="POST":
        try:
            oid=int(request.form["olt_id"]); name=request.form["pon_name"].strip()
            if not name: raise ValueError("PON name is required")
            with conn() as c:
                c.execute("INSERT INTO pon_ports(olt_id,pon_name,admin_state,description,created_at) VALUES(?,?,?,?,?)",
                          (oid,name,request.form.get("admin_state","Unknown"),request.form.get("description","").strip(),now()))
            log(None,"INFO",f"Manual PON port record added: {name}"); flash("PON port record saved")
        except Exception as e: flash("Could not save PON port: "+str(e),"error")
        return redirect("/monitoring/ports")
    with conn() as c:
        olts=c.execute("SELECT id,name FROM olts ORDER BY name").fetchall()
        rows=c.execute("""SELECT p.*,o.name olt_name FROM pon_ports p JOIN olts o ON o.id=p.olt_id
                          ORDER BY o.name,p.pon_name""").fetchall()
    return page("""
    <h1>PON Port Inventory</h1><section class="card"><h2>Add PON port</h2>
    <form method="post"><div class="grid"><div><label>OLT</label><select name="olt_id" required>{% for o in olts %}<option value="{{o.id}}">{{o.name}}</option>{% endfor %}</select></div>
    <div><label>PON name / number</label><input name="pon_name" placeholder="PON 1/1/1" required></div>
    <div><label>Admin state</label><select name="admin_state"><option>Unknown</option><option>Enabled</option><option>Disabled</option></select></div>
    <div><label>Description</label><input name="description"></div></div><button {% if not olts %}disabled{% endif %}>Save port</button></form></section>
    <section class="card"><div class="wrap"><table><tr><th>OLT</th><th>PON</th><th>Admin state</th><th>Description</th><th>Record source</th></tr>
    {% for p in rows %}<tr><td>{{p.olt_name}}</td><td>{{p.pon_name}}</td><td>{{p.admin_state}}</td><td>{{p.description}}</td><td>Manual</td></tr>{% else %}<tr><td colspan="5">No PON ports recorded.</td></tr>{% endfor %}</table></div></section>
    """,olts=olts,rows=rows)

@bp.route("/monitoring/onus", methods=["GET","POST"])
@auth
def onus():
    if request.method=="POST":
        try:
            oid=int(request.form["olt_id"]); pon=request.form["pon_name"].strip()
            onu=request.form["onu_id"].strip(); status=request.form.get("status","Unknown")
            rxraw=request.form.get("rx_power","").strip(); rx=float(rxraw) if rxraw else None
            if not pon or not onu or status not in ("Unknown","Online","Offline","LOS"): raise ValueError("Check PON, ONU ID and status")
            stamp=now()
            with conn() as c:
                cur=c.execute("""INSERT INTO onus(olt_id,pon_name,onu_id,serial,name,status,rx_power,last_updated)
                    VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(olt_id,pon_name,onu_id) DO UPDATE SET
                    serial=excluded.serial,name=excluded.name,status=excluded.status,rx_power=excluded.rx_power,last_updated=excluded.last_updated""",
                    (oid,pon,onu,request.form.get("serial","").strip(),request.form.get("name","").strip(),status,rx,stamp))
                row=c.execute("SELECT id FROM onus WHERE olt_id=? AND pon_name=? AND onu_id=?",(oid,pon,onu)).fetchone()
                c.execute("INSERT INTO signal_history(onu_id,rx_power,status,source,recorded_at) VALUES(?,?,?,?,?)",(row["id"],rx,status,"manual",stamp))
                if status in ("Offline","LOS"):
                    severity="Critical" if status=="LOS" else "Warning"
                    c.execute("INSERT INTO alarms(olt_id,onu_id,severity,message,created_at) VALUES(?,?,?,?,?)",
                              (oid,row["id"],severity,f"{pon} ONU {onu} reported {status} (manual record)",stamp))
            log(None,"INFO",f"Manual ONU record saved: {pon}/{onu}"); flash("ONU record and signal history saved")
        except Exception as e: flash("Could not save ONU: "+str(e),"error")
        return redirect("/monitoring/onus")
    with conn() as c:
        olts=c.execute("SELECT id,name FROM olts ORDER BY name").fetchall()
        rows=c.execute("""SELECT u.*,o.name olt_name FROM onus u JOIN olts o ON o.id=u.olt_id
                          ORDER BY o.name,u.pon_name,u.onu_id LIMIT 500""").fetchall()
    return page("""
    <h1>ONU Inventory</h1><section class="card"><h2>Add / Update ONU record</h2>
    <form method="post"><div class="grid"><div><label>OLT</label><select name="olt_id" required>{% for o in olts %}<option value="{{o.id}}">{{o.name}}</option>{% endfor %}</select></div>
    <div><label>PON</label><input name="pon_name" placeholder="PON 1/1/1" required></div><div><label>ONU ID</label><input name="onu_id" required></div>
    <div><label>ONU name</label><input name="name"></div><div><label>Serial</label><input name="serial"></div>
    <div><label>Recorded status</label><select name="status"><option>Unknown</option><option>Online</option><option>Offline</option><option>LOS</option></select></div>
    <div><label>RX Power (dBm)</label><input name="rx_power" type="number" step="0.01" placeholder="-23.50"></div></div>
    <button {% if not olts %}disabled{% endif %}>Save ONU</button></form><p class="muted">Manual entry only; automatic discovery/polling is not enabled.</p></section>
    <section class="card"><div class="wrap"><table><tr><th>OLT</th><th>PON / ONU</th><th>Name / Serial</th><th>Status</th><th>RX dBm</th><th>Updated</th></tr>
    {% for u in rows %}<tr><td>{{u.olt_name}}</td><td>{{u.pon_name}} / {{u.onu_id}}</td><td>{{u.name}}<br><small>{{u.serial}}</small></td><td><span class="tag {{u.status}}">{{u.status}}</span></td><td>{{u.rx_power if u.rx_power is not none else '—'}}</td><td>{{u.last_updated}}</td></tr>{% else %}<tr><td colspan="6">No ONU records.</td></tr>{% endfor %}</table></div></section>
    """,olts=olts,rows=rows)

@bp.get("/monitoring/alarms")
@auth
def alarms():
    with conn() as c: rows=c.execute("""SELECT a.*,o.name olt_name FROM alarms a LEFT JOIN olts o ON o.id=a.olt_id ORDER BY a.id DESC LIMIT 500""").fetchall()
    return page("""<h1>Alarm Center</h1><section class="card"><div class="wrap"><table><tr><th>Severity</th><th>OLT</th><th>Alarm</th><th>State</th><th>Created</th></tr>
    {% for a in rows %}<tr><td>{{a.severity}}</td><td>{{a.olt_name or 'OLT'}}</td><td>{{a.message}}</td><td>{{a.state}}</td><td>{{a.created_at}}</td></tr>{% else %}<tr><td colspan="5">No alarms.</td></tr>{% endfor %}</table></div></section>""",rows=rows)

@bp.get("/monitoring/history")
@auth
def history():
    with conn() as c: rows=c.execute("""SELECT h.*,u.pon_name,u.onu_id,u.name onu_name,o.name olt_name
      FROM signal_history h JOIN onus u ON u.id=h.onu_id JOIN olts o ON o.id=u.olt_id
      ORDER BY h.id DESC LIMIT 500""").fetchall()
    return page("""<h1>Signal History</h1><section class="card"><div class="wrap"><table><tr><th>Time</th><th>OLT</th><th>PON / ONU</th><th>Status</th><th>RX dBm</th><th>Source</th></tr>
    {% for h in rows %}<tr><td>{{h.recorded_at}}</td><td>{{h.olt_name}}</td><td>{{h.pon_name}} / {{h.onu_id}} {{h.onu_name}}</td><td>{{h.status}}</td><td>{{h.rx_power if h.rx_power is not none else '—'}}</td><td>{{h.source}}</td></tr>{% else %}<tr><td colspan="6">No signal history.</td></tr>{% endfor %}</table></div></section>""",rows=rows)

app.register_blueprint(bp)
