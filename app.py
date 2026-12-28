import os, sqlite3, secrets
from datetime import datetime
from functools import wraps
from flask import Flask, request, redirect, session, flash, render_template_string, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from cryptography.fernet import Fernet

BASE=os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(BASE,"data"),exist_ok=True)
DB=os.environ.get("OLT_DB_PATH",os.path.join(BASE,"data","olt.db"))
app=Flask(__name__); app.secret_key=os.environ.get("SECRET_KEY") or secrets.token_hex(32)
KEY=os.environ.get("OLT_FERNET_KEY","")
VENDORS=["C-Data","Solitine","Hoso","BDPON","Other"]

def conn():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def box():
 if not KEY: raise RuntimeError("OLT_FERNET_KEY is missing. See README.")
 return Fernet(KEY.encode())
def init():
 with conn() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE,password TEXT);
  CREATE TABLE IF NOT EXISTS olts(id INTEGER PRIMARY KEY,name TEXT,brand TEXT,model TEXT,host TEXT,port INTEGER,protocol TEXT,username TEXT,password TEXT,status TEXT DEFAULT 'Not tested',last_seen TEXT DEFAULT '',error TEXT DEFAULT '');
  CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,olt TEXT,level TEXT,message TEXT,at TEXT);""")
  if not c.execute("SELECT id FROM users").fetchone():
   c.execute("INSERT INTO users(username,password) VALUES(?,?)",("admin",generate_password_hash(os.environ.get("OLT_ADMIN_PASSWORD","ChangeMe@123"))))
def log(olt,level,msg):
 with conn() as c: c.execute("INSERT INTO events(olt,level,message,at) VALUES(?,?,?,?)",(olt,level,msg,datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
init()
def auth(f):
 @wraps(f)
 def w(*a,**k):
  if not session.get("uid"): return redirect(url_for("login"))
  return f(*a,**k)
 return w

STYLE="""<style>
*{box-sizing:border-box}body{margin:0;background:#f2f5fa;color:#17243b;font:15px Arial}header{background:#101d35;color:white;padding:18px max(18px,calc((100% - 1100px)/2));display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}header a{color:#dce8ff;margin-left:16px;text-decoration:none}main{max-width:1100px;margin:28px auto;padding:0 16px}h1{font-size:26px}.muted,small{color:#738198}.card{background:white;border:1px solid #e3e9f1;border-radius:14px;padding:20px;margin:16px 0}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.stat{background:white;padding:18px;border-radius:12px;border:1px solid #e3e9f1}.stat b{font-size:28px;display:block}.btn,button{background:#245bd4;color:white;border:0;border-radius:8px;padding:10px 15px;text-decoration:none;cursor:pointer}.danger{background:#bb4650}input,select{padding:11px;border:1px solid #d7dfeb;border-radius:8px;width:100%;margin:5px 0 14px}label{font-weight:bold;font-size:13px}table{border-collapse:collapse;width:100%;min-width:700px}th,td{text-align:left;border-bottom:1px solid #e8edf3;padding:12px;font-size:13px}.wrap{overflow:auto}.tag{padding:4px 9px;border-radius:20px;background:#edf0f5}.Online{background:#e3f7ed;color:#087b52}.Offline{background:#fff0f0;color:#bd3945}.msg{padding:12px;background:#eaf1ff;border-radius:8px;margin:8px 0}.error{background:#ffeded}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.login{max-width:420px;margin:8vh auto}@media(max-width:650px){.stats,.grid{grid-template-columns:1fr}main{margin:16px auto}}
</style>"""
BASEHTML="""<!doctype html><html lang="bn"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MTB OLT Monitor</title>"""+STYLE+"""<body><header><b>MTB · Chishte OLT Monitor</b><nav><a href="/">Dashboard</a><a href="/devices">OLT Devices</a><a href="/monitoring">Monitoring</a><a href="/events">Events</a><a href="/logout">Logout</a></nav></header><main>{% with ms=get_flashed_messages(with_categories=true) %}{% for cat,m in ms %}<div class="msg {{cat}}">{{m}}</div>{% endfor %}{% endwith %}{{body|safe}}</main></body></html>"""
def page(body,**ctx): return render_template_string(BASEHTML,body=render_template_string(body,**ctx))
@app.route("/login",methods=["GET","POST"])
def login():
 if request.method=="POST":
  with conn() as c: u=c.execute("SELECT * FROM users WHERE username=?",(request.form.get("username",""),)).fetchone()
  if u and check_password_hash(u["password"],request.form.get("password","")):
   session["uid"]=u["id"]; return redirect("/")
  flash("Login failed","error")
 return page("""<section class="card login"><h1>Admin Login</h1><form method="post"><label>Username</label><input name="username" required><label>Password</label><input name="password" type="password" required><button>Login</button></form><small>Initial login: admin / ChangeMe@123</small></section>""")
@app.route("/logout")
def logout(): session.clear(); return redirect("/login")
@app.route("/")
@auth
def home():
 with conn() as c: rows=c.execute("SELECT * FROM olts ORDER BY id DESC").fetchall(); events=c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 8").fetchall()
 return page("""<h1>Network Overview</h1><p class="muted">Multi-vendor OLT status dashboard · Live data appears only after device checks.</p>
 <div class="stats"><div class="stat">Total OLT<b>{{n}}</b></div><div class="stat">Online<b style="color:#12966a">{{on}}</b></div><div class="stat">Offline<b style="color:#ce4652">{{off}}</b></div></div>
 <section class="card"><h2>OLT Inventory</h2><div class="wrap"><table><tr><th>Name</th><th>Brand</th><th>Host</th><th>Access</th><th>Status</th></tr>{% for x in rows %}<tr><td>{{x.name}}</td><td>{{x.brand}}</td><td>{{x.host}}</td><td>{{x.protocol}}:{{x.port}}</td><td><span class="tag {{x.status}}">{{x.status}}</span></td></tr>{% endfor %}</table></div><p><a class="btn" href="/devices/add">+ Add OLT</a></p></section>
 <section class="card"><h2>Recent Events</h2>{% for e in events %}<p><b>{{e.olt or 'System'}}</b> · {{e.message}} <small>{{e.at}}</small></p>{% else %}<p class="muted">No events yet.</p>{% endfor %}</section>""",rows=rows,n=len(rows),on=sum(x["status"]=="Online" for x in rows),off=sum(x["status"]=="Offline" for x in rows),events=events)
@app.route("/devices")
@auth
def devices():
 with conn() as c: rows=c.execute("SELECT * FROM olts ORDER BY id DESC").fetchall()
 return page("""<h1>OLT Devices</h1><p><a class="btn" href="/devices/add">+ Add OLT</a></p><section class="card"><div class="wrap"><table><tr><th>Name / Model</th><th>Brand</th><th>Host</th><th>Access</th><th>Status / Error</th><th>Actions</th></tr>{% for x in rows %}<tr><td>{{x.name}}<br><small>{{x.model}}</small></td><td>{{x.brand}}</td><td>{{x.host}}</td><td>{{x.protocol}}:{{x.port}}</td><td><span class="tag {{x.status}}">{{x.status}}</span><br><small>{{x.error}}</small></td><td><form style="display:inline" method="post" action="/devices/{{x.id}}/test"><button>Test</button></form> <form style="display:inline" method="post" action="/devices/{{x.id}}/delete" onsubmit="return confirm('Delete this OLT?')"><button class="danger">Delete</button></form></td></tr>{% endfor %}</table></div></section>""",rows=rows)
@app.route("/devices/add",methods=["GET","POST"])
@auth
def add():
 if request.method=="POST":
  try:
   brand=request.form["brand"]; proto=request.form["protocol"]; port=int(request.form.get("port") or (23 if proto=="TELNET" else 22))
   if brand not in VENDORS or proto not in ("SSH","TELNET") or not 1<=port<=65535: raise ValueError()
   encrypted=box().encrypt(request.form["password"].encode()).decode()
   with conn() as c: cur=c.execute("INSERT INTO olts(name,brand,model,host,port,protocol,username,password) VALUES(?,?,?,?,?,?,?,?)",(request.form["name"],brand,request.form.get("model",""),request.form["host"],port,proto,request.form["username"],encrypted)); oid=cur.lastrowid
   log(request.form["name"],"INFO","OLT device added"); flash("OLT saved successfully"); return redirect("/devices")
  except Exception as e: flash(str(e),"error")
 return page("""<h1>Add OLT</h1><section class="card"><form method="post"><div class="grid"><div><label>Display name</label><input name="name" placeholder="OLT-01" required></div><div><label>Brand</label><select name="brand">{% for b in brands %}<option>{{b}}</option>{% endfor %}</select></div><div><label>Model / Firmware</label><input name="model"></div><div><label>Management IP / Host</label><input name="host" required></div><div><label>Protocol</label><select name="protocol" id="p" onchange="document.getElementById('port').value=this.value==='TELNET'?23:22"><option>SSH</option><option>TELNET</option></select></div><div><label>Port</label><input id="port" name="port" value="22" type="number"></div><div><label>Username</label><input name="username" required></div><div><label>Password</label><input name="password" type="password" required></div></div><p class="muted">Password encrypted before storage. Keep OLT_FERNET_KEY safe.</p><button>Save OLT</button></form></section>""",brands=VENDORS)
@app.route("/devices/<int:oid>/test",methods=["POST"])
@auth
def test(oid):
 with conn() as c: x=c.execute("SELECT * FROM olts WHERE id=?",(oid,)).fetchone()
 status="Offline"; err=""
 try:
  from netmiko import ConnectHandler
  pw=box().decrypt(x["password"].encode()).decode()
  with ConnectHandler(device_type="generic_termserver",host=x["host"],port=x["port"],username=x["username"],password=pw,timeout=10,auth_timeout=10,banner_timeout=10) as ssh: prompt=ssh.find_prompt()
  status="Online"; log(x["name"],"INFO","CLI login succeeded; prompt "+prompt[:50])
 except Exception as e: err=str(e)[:220]; log(x["name"],"ERROR","Connection test failed: "+err)
 with conn() as c: c.execute("UPDATE olts SET status=?,last_seen=?,error=? WHERE id=?",(status,datetime.now().strftime("%Y-%m-%d %H:%M:%S") if status=="Online" else x["last_seen"],err,oid))
 flash("Connection successful" if status=="Online" else "Connection failed: "+err,"" if status=="Online" else "error"); return redirect("/devices")
@app.route("/devices/<int:oid>/delete",methods=["POST"])
@auth
def delete(oid):
 with conn() as c: c.execute("DELETE FROM olts WHERE id=?",(oid,))
 log(None,"WARN","OLT inventory item deleted"); return redirect("/devices")
@app.route("/events")
@auth
def events():
 with conn() as c: rows=c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 200").fetchall()
 return page("""<h1>Events</h1><section class="card">{% for e in rows %}<p><b>{{e.olt or 'System'}}</b> · {{e.level}} · {{e.message}} <small>{{e.at}}</small></p>{% else %}<p>No events</p>{% endfor %}</section>""",rows=rows)
@app.route("/health")
def health(): return {"status":"ok","app":"MTB OLT Monitor"}
import sys\nsys.modules.setdefault("app", sys.modules[__name__])\nfrom monitoring import bp as monitoring_bp\napp.register_blueprint(monitoring_bp)\n\nif __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
