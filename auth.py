import jwt, functools
from datetime import datetime, timedelta
from flask import request, jsonify
from werkzeug.security import check_password_hash
from config import SECRET_KEY, JWT_ALGORITHM, JWT_EXP_HOURS, ADMIN_USERNAME, ADMIN_PASSWORD_HASH

def jwt_encode(payload, exp_hours=JWT_EXP_HOURS):
    payload = dict(payload)
    payload["exp"] = datetime.utcnow() + timedelta(hours=exp_hours)
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)

def jwt_decode(token):
    return jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])

def token_required(f):
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth:
            return jsonify({"success": False, "error": "Missing Authorization header"}), 401
        token = auth.split()[-1]
        try:
            request.user = jwt_decode(token)
        except jwt.ExpiredSignatureError:
            return jsonify({"success": False, "error": "Token expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"success": False, "error": "Invalid token"}), 401
        return f(*args, **kwargs)
    return decorated

def login_user(username, password):
    if username != ADMIN_USERNAME:
        return None
    if not check_password_hash(ADMIN_PASSWORD_HASH, password):
        return None
    return jwt_encode({"user": username})
