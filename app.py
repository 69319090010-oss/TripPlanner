import os
from datetime import datetime, date
import requests
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "development-key-change-before-deploy")
uri = os.getenv("DATABASE_URL", "sqlite:///tripplanner.db")
if uri.startswith("postgres://"): uri = uri.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = uri
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

class Trip(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    province = db.Column(db.String(80), default="")
    destination = db.Column(db.String(160), default="")
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    travelers = db.Column(db.Integer, nullable=False, default=1)
    budget = db.Column(db.Float, nullable=False, default=0)
    description = db.Column(db.Text, default="")
    destinations = db.relationship("Destination", cascade="all, delete-orphan", backref="trip")
    itineraries = db.relationship("Itinerary", cascade="all, delete-orphan", backref="trip")
    expenses = db.relationship("Expense", cascade="all, delete-orphan", backref="trip")

class Destination(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey("trip.id"), nullable=False)
    name = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(80), default="สถานที่ท่องเที่ยว")
    province = db.Column(db.String(80), default="")
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    entrance_fee = db.Column(db.Float, default=0)
    description = db.Column(db.Text, default="")
    map_url = db.Column(db.String(500), default="")

class Itinerary(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey("trip.id"), nullable=False)
    destination_id = db.Column(db.Integer, db.ForeignKey("destination.id"))
    travel_date = db.Column(db.Date, nullable=False)
    travel_time = db.Column(db.String(10), default="09:00")
    activity = db.Column(db.String(180), nullable=False)
    estimated_cost = db.Column(db.Float, default=0)
    notes = db.Column(db.Text, default="")
    destination = db.relationship("Destination")

class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey("trip.id"), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    expense_date = db.Column(db.Date, nullable=False, default=date.today)
    description = db.Column(db.String(240), default="")

def as_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()

def nonnegative(value, label):
    n = float(value or 0)
    if n < 0: raise ValueError(f"{label} ต้องไม่ติดลบ")
    return n

def calculate_budget(budget, days, people, transport, lodging, food, entrance, other):
    """คำนวณค่าใช้จ่ายจริงด้วย Python พร้อมตรวจสอบข้อมูลนำเข้า"""
    if days <= 0 or people <= 0: raise ValueError("จำนวนวันและผู้เดินทางต้องมากกว่า 0")
    costs = {
        "ค่าเดินทาง": transport,
        "ค่าที่พัก": lodging * max(days - 1, 0),
        "ค่าอาหาร": food * people * days,
        "ค่าเข้าชมสถานที่": entrance,
        "เครื่องดื่มและอื่น ๆ": other
    }
    total = sum(costs.values())
    pct = total / budget * 100 if budget > 0 else 0
    return {"costs": costs, "total": total, "per_person": total / people,
            "per_day": total / days, "remaining": budget-total, "percent": pct,
            "warning": "งบประมาณเกิน 100%" if pct > 100 else
                       "ใช้งบเกิน 80% แล้ว" if pct > 80 else "อยู่ในงบประมาณ"}

def geocode(query):
    r = requests.get("https://nominatim.openstreetmap.org/search",
        params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "th"},
        headers={"User-Agent": "TripPlanner educational app"}, timeout=15)
    r.raise_for_status()
    data = r.json()
    if not data: return None
    p = data[0]
    return {"name": p["display_name"], "lat": float(p["lat"]),
            "lon": float(p["lon"]), "type": p.get("type", "place")}

@app.route("/")
def dashboard():
    trips = Trip.query.order_by(Trip.start_date.desc()).all()
    total_budget = sum(t.budget for t in trips)
    spent = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).scalar()
    cats = [
    [category, float(total or 0)]
    for category, total in db.session.query(
        Expense.category,
        func.sum(Expense.amount)
    ).group_by(Expense.category).all()
]
    trip_chart = [{"name": t.name, "budget": t.budget,
                   "spent": sum(e.amount for e in t.expenses)} for t in trips]
    return render_template("dashboard.html", trips=trips, total_budget=total_budget,
        spent=spent, remaining=total_budget-spent, cats=cats, trip_chart=trip_chart,
        place_count=Destination.query.count())

@app.route("/explore")
def explore(): return render_template("explore.html")

@app.route("/api/geocode")
def api_geocode():
    q = request.args.get("q", "").strip()
    if len(q) < 2: return jsonify(error="กรุณาพิมพ์ชื่อสถานที่อย่างน้อย 2 ตัวอักษร"), 400
    try:
        result = geocode(q)
        return (jsonify(result), 200) if result else (jsonify(error="ไม่พบสถานที่ที่ค้นหา"), 404)
    except requests.RequestException:
        return jsonify(error="บริการค้นหาพิกัดไม่พร้อมใช้งาน กรุณาลองใหม่"), 502

@app.route("/api/nearby")
def api_nearby():
    try:
        lat, lon = float(request.args["lat"]), float(request.args["lon"])
        radius = min(30000, max(1000, int(request.args.get("radius", 10000))))
        query = f"""[out:json][timeout:25];
        (node(around:{radius},{lat},{lon})[tourism];
         way(around:{radius},{lat},{lon})[tourism];
         node(around:{radius},{lat},{lon})[amenity~"restaurant|cafe"];
         way(around:{radius},{lat},{lon})[amenity~"restaurant|cafe"];
         node(around:{radius},{lat},{lon})[natural~"beach|waterfall|peak"];
         way(around:{radius},{lat},{lon})[natural~"beach|waterfall|peak"];
         node(around:{radius},{lat},{lon})[historic];
         way(around:{radius},{lat},{lon})[historic];);
        out center tags;"""
        r = requests.post("https://overpass-api.de/api/interpreter", data=query,
                          headers={"User-Agent":"TripPlanner educational app"}, timeout=35)
        r.raise_for_status()
        places, seen = [], set()
        for el in r.json().get("elements", []):
            tags = el.get("tags", {})
            point = el.get("center", el)
            name = tags.get("name")
            if not name or "lat" not in point or "lon" not in point: continue
            key = (name, round(float(point["lat"]), 5), round(float(point["lon"]), 5))
            if key in seen: continue
            seen.add(key)
            places.append({"name":name, "category":tags.get("tourism") or tags.get("amenity") or tags.get("natural") or tags.get("historic") or "สถานที่",
                           "lat":float(point["lat"]), "lon":float(point["lon"])})
        return jsonify(places=places)
    except (KeyError, ValueError): return jsonify(error="พิกัดไม่ถูกต้อง"), 400
    except requests.RequestException: return jsonify(error="บริการสถานที่ใกล้เคียงขัดข้อง กรุณาลองใหม่"), 502

@app.route("/trips")
def trips():
    q, province = request.args.get("q","").strip(), request.args.get("province","").strip()
    query = Trip.query
    if q: query = query.filter(Trip.name.ilike(f"%{q}%"))
    if province: query = query.filter(Trip.province.ilike(f"%{province}%"))
    return render_template("trips.html", trips=query.order_by(Trip.start_date.desc()).all(), q=q, province=province)

@app.route("/trips/new", methods=["GET","POST"])
@app.route("/trips/<int:trip_id>/edit", methods=["GET","POST"])
def trip_form(trip_id=None):
    trip = Trip.query.get_or_404(trip_id) if trip_id else None
    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            start, end = as_date(request.form["start_date"]), as_date(request.form["end_date"])
            people, budget = int(request.form["travelers"]), nonnegative(request.form["budget"], "งบประมาณ")
            if not name or people <= 0 or end < start: raise ValueError("กรุณาตรวจสอบชื่อทริป จำนวนคน และช่วงวันที่")
            if trip is None: trip = Trip(); db.session.add(trip)
            trip.name, trip.province = name, request.form.get("province","")
            trip.destination, trip.start_date, trip.end_date = request.form.get("destination",""), start, end
            trip.travelers, trip.budget = people, budget
            trip.description = request.form.get("description","")
            db.session.commit()
            flash("บันทึกทริปแล้ว", "success")
            return redirect(url_for("trip_detail", trip_id=trip.id))
        except (ValueError, KeyError) as e: flash(str(e), "danger")
    return render_template("trip_form.html", trip=trip)

@app.route("/trips/<int:trip_id>")
def trip_detail(trip_id): return render_template("trip_detail.html", trip=Trip.query.get_or_404(trip_id))

@app.route("/trips/<int:trip_id>/delete", methods=["POST"])
def trip_delete(trip_id):
    t=Trip.query.get_or_404(trip_id); db.session.delete(t); db.session.commit()
    flash("ลบทริปแล้ว","success"); return redirect(url_for("trips"))

@app.route("/trips/<int:trip_id>/destinations/add", methods=["POST"])
def destination_add(trip_id):
    t=Trip.query.get_or_404(trip_id)
    try:
        name=request.form["name"].strip(); lat=float(request.form["latitude"]); lon=float(request.form["longitude"])
        if not name or not -90<=lat<=90 or not -180<=lon<=180: raise ValueError("ชื่อหรือพิกัดไม่ถูกต้อง")
        if Destination.query.filter_by(trip_id=t.id,name=name).first(): flash("มีสถานที่นี้ในทริปแล้ว","warning")
        else:
            db.session.add(Destination(trip_id=t.id,name=name,category=request.form.get("category","สถานที่ท่องเที่ยว"),
                province=request.form.get("province",t.province),latitude=lat,longitude=lon,
                map_url=f"https://www.google.com/maps?q={lat},{lon}"))
            db.session.commit(); flash("เพิ่มสถานที่แล้ว","success")
    except (ValueError,KeyError) as e: flash(str(e),"danger")
    return redirect(url_for("trip_detail",trip_id=t.id))

@app.route("/destinations/<int:item_id>/delete",methods=["POST"])
def destination_delete(item_id):
    d=Destination.query.get_or_404(item_id); tid=d.trip_id
    db.session.delete(d); db.session.commit(); return redirect(url_for("trip_detail",trip_id=tid))

@app.route("/trips/<int:trip_id>/itinerary/add",methods=["POST"])
def itinerary_add(trip_id):
    t=Trip.query.get_or_404(trip_id)
    try:
        cost=nonnegative(request.form.get("estimated_cost"),"ค่าใช้จ่าย")
        db.session.add(Itinerary(trip_id=t.id,destination_id=int(request.form["destination_id"]) if request.form.get("destination_id") else None,
            travel_date=as_date(request.form["travel_date"]),travel_time=request.form.get("travel_time","09:00"),
            activity=request.form["activity"].strip(),estimated_cost=cost,notes=request.form.get("notes","")))
        db.session.commit(); flash("เพิ่มกำหนดการแล้ว","success")
    except (ValueError,KeyError) as e: flash(str(e),"danger")
    return redirect(url_for("trip_detail",trip_id=t.id))

@app.route("/itinerary/<int:item_id>/delete",methods=["POST"])
def itinerary_delete(item_id):
    i=Itinerary.query.get_or_404(item_id); tid=i.trip_id
    db.session.delete(i); db.session.commit(); return redirect(url_for("trip_detail",trip_id=tid))

@app.route("/trips/<int:trip_id>/expenses/add",methods=["POST"])
def expense_add(trip_id):
    t=Trip.query.get_or_404(trip_id)
    try:
        db.session.add(Expense(trip_id=t.id,category=request.form["category"],
            amount=nonnegative(request.form["amount"],"จำนวนเงิน"),expense_date=as_date(request.form["expense_date"]),
            description=request.form.get("description","")))
        db.session.commit(); flash("บันทึกค่าใช้จ่ายแล้ว","success")
    except (ValueError,KeyError) as e: flash(str(e),"danger")
    return redirect(url_for("trip_detail",trip_id=t.id))

@app.route("/trips/<int:trip_id>/budget",methods=["GET","POST"])
def budget(trip_id):
    t=Trip.query.get_or_404(trip_id); result=None
    if request.method=="POST":
        try:
            days=(t.end_date-t.start_date).days+1
            result=calculate_budget(t.budget,days,t.travelers,
                nonnegative(request.form.get("transport"),"ค่าเดินทาง"),
                nonnegative(request.form.get("lodging"),"ค่าที่พัก"),
                nonnegative(request.form.get("food"),"ค่าอาหาร"),
                nonnegative(request.form.get("entrance"),"ค่าเข้าชม"),
                nonnegative(request.form.get("other"),"ค่าใช้จ่ายอื่น"))
        except ValueError as e: flash(str(e),"danger")
    return render_template("budget.html",trip=t,result=result)

@app.route("/reports")
def reports():
    cats=db.session.query(Expense.category,func.sum(Expense.amount)).group_by(Expense.category).all()
    daily=db.session.query(Expense.expense_date,func.sum(Expense.amount)).group_by(Expense.expense_date).order_by(Expense.expense_date).all()
    return render_template("reports.html",trips=Trip.query.all(),cats=cats,daily=daily)

with app.app_context(): db.create_all()
if __name__=="__main__": app.run(host="127.0.0.1",port=int(os.getenv("PORT",5000)),debug=os.getenv("FLASK_DEBUG")=="1")
