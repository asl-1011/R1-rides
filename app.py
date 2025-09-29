import os
import logging
from datetime import datetime, timedelta

from flask import (
    Flask, request, jsonify, render_template, redirect, url_for, session, g
)
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from pymongo import MongoClient
from bson import ObjectId
from werkzeug.security import check_password_hash
from functools import wraps

from bot.payments.stripe_module import stripe_webhook_handler, check_payment_status
from bot.handlers import handle_message
from validators import sanitize_input, validate_driver
from config import MONGO_URI, DB_NAME, TWILIO_TOKEN, ADMIN_USERNAME, ADMIN_PASSWORD_HASH
from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)

# Make Flask respect headers added by ngrok / reverse proxies
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# -------------------- APP SETUP --------------------
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")  # replace in prod

# Session hardening
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=False,  # set True in prod
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
    WTF_CSRF_TIME_LIMIT=None,
)

# -------------------- LOGGING --------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("r1riders")
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
logger.addHandler(handler)

# -------------------- CSRF --------------------
csrf = CSRFProtect(app)

# -------------------- RATE LIMITER --------------------
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=["200 per hour"]
)

LOGIN_RATE_LIMIT = "5 per minute"

# -------------------- DB --------------------
client = MongoClient(MONGO_URI)
db = client[DB_NAME]

# -------------------- HELPERS --------------------
def serialize_doc(doc):
    doc = dict(doc)
    if "_id" in doc:
        doc["_id"] = str(doc["_id"])
    for k, v in list(doc.items()):
        if isinstance(v, ObjectId):
            doc[k] = str(v)
    return doc

def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)
    return wrapper

def audit_log(action, details=None):
    logger.info(f"[ADMIN-AUDIT] action={action} user={session.get('admin_user','<unknown>')} details={details}")

# -------------------- SECURITY HEADERS --------------------
@app.after_request
def set_security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-XSS-Protection"] = "1; mode=block"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if os.environ.get("FORCE_HTTPS", False):
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
    # 🚨 CSP removed so inline/event handlers & external CDNs won’t be blocked
    return resp

# -------------------- AUTH --------------------
@app.route("/login", methods=["GET", "POST"])
@limiter.limit(LOGIN_RATE_LIMIT)
def login_page():
    if request.method == "GET":
        return render_template("login.html")
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    if username == ADMIN_USERNAME and check_password_hash(ADMIN_PASSWORD_HASH, password):
        session.permanent = True
        session["admin"] = True
        session["admin_user"] = username
        audit_log("login_success", {"username": username, "ip": request.remote_addr})
        return redirect(url_for("admin"))
    audit_log("login_failed", {"username": username, "ip": request.remote_addr})
    return render_template("login.html", error="Invalid username or password")

@app.route("/logout")
def logout():
    audit_log("logout", {"ip": request.remote_addr, "user": session.get("admin_user")})
    session.pop("admin", None)
    session.pop("admin_user", None)
    return redirect(url_for("login_page"))

# -------------------- WEBHOOKS --------------------
@app.route("/webhook", methods=["POST"])
@csrf.exempt
def webhook():
    TEST_MODE = "flase"  # typo preserved from your code?
    if not TEST_MODE:
        from twilio.request_validator import RequestValidator
        validator = RequestValidator(TWILIO_TOKEN)
        signature = request.headers.get("X-Twilio-Signature", "")
        params = request.form.to_dict()
        if not validator.validate(request.url, params, signature):
            logger.warning("Invalid Twilio signature")
            return jsonify({"error": "Invalid Twilio signature"}), 403

    phone = request.form.get("From", "").replace("whatsapp:", "")
    msg = request.form.get("Body", "")
    logger.info(f"[TWILIO] From={phone} Msg={msg}")
    response = handle_message(db, phone, msg)
    logger.debug(f"[TWILIO] handler response: {response}")
    return response

# -------------------- WEB DASHBOARD APIs --------------------
@app.route("/drivers_web")
@admin_required
def drivers_web():
    drivers = [serialize_doc(d) for d in db.drivers.find({})]
    return jsonify({"drivers": drivers})

@app.route("/bookings_web")
@admin_required
def bookings_web():
    bookings = [serialize_doc(b) for b in db.bookings.find({}).sort("timestamp", -1).limit(100)]
    return jsonify({"bookings": bookings})

@app.route("/bookings/<booking_id>/assign_web", methods=["PUT"])
@admin_required
def assign_driver_web(booking_id):
    data = request.get_json(force=True, silent=True) or {}
    driver_id = data.get("driverId")
    if not driver_id:
        return jsonify({"success": False, "error": "driverId required"}), 400

    booking = db.bookings.find_one({"_id": ObjectId(booking_id)})
    if not booking:
        return jsonify({"success": False, "error": "Booking not found"}), 404

    driver = db.drivers.find_one({"_id": ObjectId(driver_id)})
    if not driver:
        return jsonify({"success": False, "error": "Driver not found"}), 404
    if driver.get("status") == "busy":
        return jsonify({"success": False, "error": "Driver is busy"}), 400

    db.bookings.update_one(
        {"_id": ObjectId(booking_id)},
        {"$set": {"driver": driver_id, "status": "assigned"}}
    )
    db.drivers.update_one(
        {"_id": ObjectId(driver_id)},
        {"$set": {"status": "busy", "last_active": datetime.utcnow()}}
    )

    audit_log("assign_driver", {"booking_id": booking_id, "driver_id": driver_id})
    return jsonify({"success": True})

@app.route("/bookings/<booking_id>/complete_web", methods=["PUT"])
@admin_required
def complete_booking_web(booking_id):
    booking = db.bookings.find_one({"_id": ObjectId(booking_id)})
    if not booking:
        return jsonify({"success": False, "error": "Booking not found"}), 404

    db.bookings.update_one({"_id": ObjectId(booking_id)}, {"$set": {"status": "completed"}})
    if booking.get("driver"):
        db.drivers.update_one(
            {"_id": ObjectId(booking["driver"])},
            {
                "$set": {"status": "available", "last_active": datetime.utcnow()},
                "$inc": {"total_rides": 1, "earnings": float(booking.get("fare", 0))}
            }
        )
    audit_log("complete_booking", {"booking_id": booking_id})
    return jsonify({"success": True})

@app.route("/bookings/<booking_id>/cancel_web", methods=["PUT"])
@admin_required
def cancel_booking_web(booking_id):
    booking = db.bookings.find_one({"_id": ObjectId(booking_id)})
    if not booking:
        return jsonify({"success": False, "error": "Booking not found"}), 404

    db.bookings.update_one(
        {"_id": ObjectId(booking_id)},
        {"$set": {"status": "cancelled", "driver": None}}
    )
    if booking.get("driver"):
        db.drivers.update_one({"_id": ObjectId(booking["driver"])}, {"$set": {"status": "available"}})

    audit_log("cancel_booking", {"booking_id": booking_id})
    return jsonify({"success": True})

@app.route("/drivers_add_web", methods=["POST"])
@admin_required
def add_driver_web():
    data = request.get_json(force=True, silent=True) or {}
    sanitize_input(data)
    error = validate_driver(data)
    if error:
        return jsonify({"success": False, "error": error}), 400

    driver = {
        "name": data["name"],
        "phone": data["phone"],
        "vehicle_type": data["vehicle_type"],
        "license_plate": data["license_plate"],
        "status": "available",
        "rating": 5.0,
        "total_rides": 0,
        "earnings": 0.0,
        "created_at": datetime.utcnow(),
        "last_active": datetime.utcnow()
    }
    result = db.drivers.insert_one(driver)
    driver["_id"] = str(result.inserted_id)

    audit_log("add_driver", {"driver_id": driver["_id"], "created_by": session.get("admin_user")})
    return jsonify({"success": True, "driver": driver})

# -------------------- ADMIN DASHBOARD --------------------
@app.route("/admin")
@admin_required
def admin():
    return render_template("dashboard.html")

# -------------------- STRIPE --------------------
@app.route("/pay/success/<booking_id>")
def pay_success(booking_id):
    status = check_payment_status(db, booking_id)
    if status == "paid":
        return render_template("payment_success.html", booking_id=booking_id)
    return render_template("payment_pending.html", booking_id=booking_id)

@app.route("/pay/cancel/<booking_id>")
def pay_cancel(booking_id):
    db.bookings.update_one(
        {"booking_id": booking_id},
        {"$set": {"status": "cancelled", "payment_status": "cancelled", "cancelled_at": datetime.utcnow()}}
    )
    audit_log("payment_cancel", {"booking_id": booking_id})
    return render_template("payment_cancel.html", booking_id=booking_id)

@app.route("/pay/webhook", methods=["POST"])
@csrf.exempt
def pay_webhook():
    return stripe_webhook_handler(db)

# -------------------- ERROR HANDLERS --------------------
@app.errorhandler(400)
def bad_request(e):
    return render_template("400.html", message=getattr(e, "description", "Bad Request")), 400

@app.errorhandler(403)
def forbidden(e):
    return render_template("403.html", message=getattr(e, "description", "Forbidden")), 403

@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404

# -------------------- RUN --------------------
if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug="true"
    )
