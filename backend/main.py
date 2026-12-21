import os, re, time, hashlib, secrets, logging
from datetime import datetime, timedelta, timezone
import jwt, requests
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, String, Float, ForeignKey
from sqlalchemy.orm import declarative_base, declared_attr, sessionmaker

load_dotenv()
logging.basicConfig(filename="krishi.log", level=logging.INFO)
SECRET = os.environ["JWT_SECRET"]
DEVICE_KEY = os.getenv("DEVICE_KEY", "")
engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///krishi.db"))
Session = sessionmaker(engine)
Base = declarative_base()
now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String); mobile = Column(String, unique=True); email = Column(String, unique=True, nullable=True)
    pw = Column(String); village = Column(String); district = Column(String); state = Column(String); language = Column(String, default="en")

class Owned:
    id = Column(Integer, primary_key=True)
    created = Column(String, default=now)
    @declared_attr
    def user_id(cls): return Column(Integer, ForeignKey("users.id"), index=True)

class FieldRec(Owned, Base):
    __tablename__ = "fields"
    name = Column(String); farm = Column(String); area_acres = Column(Float); soil = Column(String); crop = Column(String)
    sowing = Column(String); harvest = Column(String); seed = Column(String); fertilizer = Column(String); pesticide = Column(String)
    expense = Column(Float); income = Column(Float)

class Animal(Owned, Base):
    __tablename__ = "animals"
    name = Column(String); tag = Column(String); type = Column(String); health = Column(String)
    next_vaccination = Column(String); next_feeding = Column(String); notes = Column(String)

class AnimalAlert(Owned, Base):
    __tablename__ = "animal_alerts"
    animal = Column(String); kind = Column(String); message = Column(String)

class Irrigation(Owned, Base):
    __tablename__ = "irrigation_records"
    field_name = Column(String); crop = Column(String); action = Column(String); moisture = Column(Float); source = Column(String)

Base.metadata.create_all(engine)
app = FastAPI(title="Smart Krishi API")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","), allow_methods=["*"], allow_headers=["*"])

def db():
    s = Session()
    try: yield s
    finally: s.close()

def uid(authorization: str = Header("")):
    try: return int(jwt.decode(authorization.removeprefix("Bearer "), SECRET, algorithms=["HS256"])["sub"])
    except Exception: raise HTTPException(401, "Session expired, please log in again")

def hp(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 200_000).hex()

def token(u): return jwt.encode({"sub": str(u.id), "exp": datetime.now(timezone.utc) + timedelta(days=30)}, SECRET, "HS256")
def text(b, k):
    v = b.get(k)
    if v is None: return ""
    if not isinstance(v, str): raise HTTPException(422, f"{k} must be text")
    return v.strip()[:500]

FAILS = {}  # identifier -> times of recent failed logins (resets on restart)
def pub(u): return {k: getattr(u, k) for k in ("id", "name", "mobile", "email", "village", "district", "state", "language")}

@app.post("/api/register")
def register(b: dict, s=Depends(db)):
    mobile, pw, name = str(b.get("mobile", "")), str(b.get("password", "")), text(b, "name")
    email = text(b, "email").lower() or None
    if not name: raise HTTPException(422, "Name is required")
    if not re.fullmatch(r"[6-9]\d{9}", mobile): raise HTTPException(422, "Enter a valid 10-digit mobile number")
    if len(pw) < 8: raise HTTPException(422, "Password must be at least 8 characters")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): raise HTTPException(422, "Invalid email")
    if s.query(User).filter((User.mobile == mobile) | (User.email == email if email else False)).first():
        raise HTTPException(409, "Mobile or email already registered")
    u = User(name=name, mobile=mobile, email=email, pw=hp(pw), village=text(b, "village"), district=text(b, "district"),
             state=text(b, "state"), language=b.get("language", "en") if b.get("language") in ("en", "hi", "mr") else "en")
    s.add(u); s.commit()
    return {"token": token(u), "user": pub(u)}

@app.post("/api/login")
def login(b: dict, s=Depends(db)):
    i = str(b.get("identifier", "")).strip().lower()
    recent = [t for t in FAILS.get(i, []) if time.time() - t < 900]
    if len(recent) >= 5: raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
    u = s.query(User).filter((User.mobile == i) | (User.email == i)).first()
    if not u or not secrets.compare_digest(hp(str(b.get("password", "")), u.pw.split("$")[0]), u.pw):
        FAILS[i] = recent + [time.time()]
        raise HTTPException(401, "Wrong mobile/email or password")
    FAILS.pop(i, None)
    return {"token": token(u), "user": pub(u)}

@app.get("/api/me")
def me(u=Depends(uid), s=Depends(db)): return pub(s.get(User, u))

def crud(name, M):
    cols = {c.name: c for c in M.__table__.columns if c.name not in ("id", "user_id", "created")}
    def clean(b):
        o = {}
        for k, c in cols.items():
            if k not in b: continue
            v = b[k]
            if v in ("", None): o[k] = None
            elif isinstance(c.type, Float):
                try: o[k] = float(v)
                except (TypeError, ValueError): raise HTTPException(422, f"{k} must be a number")
                if not 0 <= o[k] <= 1e12: raise HTTPException(422, f"{k} must be zero or more")
            else: o[k] = str(v).strip()[:500]
        return o
    def need_name(o):
        if "name" in cols and not o.get("name"): raise HTTPException(422, "Name is required")
    row = lambda r: {c.name: getattr(r, c.name) for c in M.__table__.columns}
    def own(s, u, i):
        r = s.query(M).filter_by(id=i, user_id=u).first()
        if not r: raise HTTPException(404, "Not found")
        return r
    @app.get(f"/api/{name}", name=f"list_{name}")
    def ls(u=Depends(uid), s=Depends(db)): return [row(r) for r in s.query(M).filter_by(user_id=u).order_by(M.id.desc()).limit(500)]
    @app.post(f"/api/{name}", name=f"add_{name}")
    def add(b: dict, u=Depends(uid), s=Depends(db)):
        o = clean(b); need_name(o); r = M(user_id=u, **o); s.add(r); s.commit(); return row(r)
    @app.put(f"/api/{name}/{{i}}", name=f"edit_{name}")
    def up(i: int, b: dict, u=Depends(uid), s=Depends(db)):
        r = own(s, u, i)
        o = clean(b)
        if "name" in o: need_name(o)
        for k, v in o.items(): setattr(r, k, v)
        s.commit(); return row(r)
    @app.delete(f"/api/{name}/{{i}}", name=f"del_{name}")
    def rm(i: int, u=Depends(uid), s=Depends(db)):
        s.delete(own(s, u, i)); s.commit(); return {"ok": True}

for n, m in {"fields": FieldRec, "animals": Animal, "alerts": AnimalAlert, "irrigation": Irrigation}.items(): crud(n, m)

# ---- IoT: ESP32 posts soil moisture here (POST JSON {key, user_id, moisture}) ----
LAST = {}
@app.post("/api/device/reading")
def reading(b: dict):
    if not DEVICE_KEY or b.get("key") != DEVICE_KEY: raise HTTPException(401, "Bad device key")
    try: user, m = int(b["user_id"]), float(b["moisture"])
    except (KeyError, TypeError, ValueError): raise HTTPException(422, "user_id and moisture must be numbers")
    if not 0 <= m <= 100: raise HTTPException(422, "moisture must be 0 to 100")
    LAST[user] = {"moisture": m, "at": time.time()}
    return {"ok": True}

@app.get("/api/device/latest")
def latest(u=Depends(uid)):
    d = LAST.get(u)
    return {"moisture": d["moisture"], "age_s": int(time.time() - d["at"])} if d and time.time() - d["at"] < 300 else {"moisture": None}

# ---- Mandi prices: downloaded unfiltered from data.gov.in (Agmarknet), cached 30 min, filtered here ----
MANDI = {"at": 0, "rows": []}
MANDI_URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

def load_mandi(key):
    from concurrent.futures import ThreadPoolExecutor
    def page(off):
        for _ in range(2):
            try:
                r = requests.get(MANDI_URL, params={"api-key": key, "format": "json", "limit": 100, "offset": off}, timeout=(8, 25))
                r.raise_for_status()
                return r.json().get("records", [])
            except Exception as e:
                logging.error("mandi page %s failed: %s", off, type(e).__name__)
        return []
    with ThreadPoolExecutor(max_workers=8) as ex:
        parts = list(ex.map(page, range(0, 20000, 100)))
    rows = [x for p in parts for x in p]
    if not rows: raise RuntimeError("no mandi pages could be downloaded")
    return rows

@app.get("/api/mandi")
def mandi(state: str = "", district: str = "", commodity: str = "", u=Depends(uid)):
    key = os.getenv("MANDI_API_KEY")
    if not key: raise HTTPException(503, "Mandi data unavailable: MANDI_API_KEY is not configured on the server")
    if not MANDI["rows"] or time.time() - MANDI["at"] > 1800:
        try:
            MANDI.update(at=time.time(), rows=load_mandi(key))
        except Exception as e:
            logging.error("mandi load failed: %s", type(e).__name__)
            if not MANDI["rows"]: raise HTTPException(502, "Government mandi API is not responding. Try again later.")
    s, d, c = state.lower(), district.lower(), commodity.lower()
    out = [x for x in MANDI["rows"] if (not s or x.get("state", "").lower() == s) and (not d or x.get("district", "").lower() == d) and (not c or c in x.get("commodity", "").lower())]
    def price(x):
        try: return float(x.get("modal_price") or 0)
        except ValueError: return 0
    return sorted(out, key=price, reverse=True)[:200]