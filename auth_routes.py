
from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
from config.firebase_config import initialize_firebase

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


# DRIVER REGISTRATION
@auth_bp.route("/register", methods=["POST"])
def register_driver():
    try:
        data = request.get_json(silent=True) or {}

        required_fields = [
            "name", "mobile", "ambulance",
            "type", "hospital", "username", "password"
        ]

        for field in required_fields:
            if not str(data.get(field, "")).strip():
                return jsonify({
                    "success": False,
                    "message": f"{field} is required"
                }), 400

        username = data["username"].strip().lower()
        password = data["password"]

        if len(password) < 6:
            return jsonify({
                "success": False,
                "message": "Password must contain at least 6 characters"
            }), 400

        db = initialize_firebase()
        driver_ref = db.collection("drivers").document(username)

        if driver_ref.get().exists:
            return jsonify({
                "success": False,
                "message": "Username already exists"
            }), 409

        driver_data = {
            "name": data["name"].strip(),
            "mobile": data["mobile"].strip(),
            "ambulance": data["ambulance"].strip(),
            "type": data["type"].strip(),
            "hospital": data["hospital"].strip(),
            "username": username,
            "password_hash": generate_password_hash(password),
            "role": "driver",
            "created_at": __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).isoformat()
        }

        driver_ref.set(driver_data)

        return jsonify({
            "success": True,
            "message": "Driver registered successfully"
        }), 201

    except Exception as error:
        print("Registration error:", error)
        return jsonify({
            "success": False,
            "message": "Registration failed. Check server logs."
        }), 500


# DRIVER LOGIN
@auth_bp.route("/login", methods=["POST"])
def login_driver():
    try:
        data = request.get_json(silent=True) or {}

        username = str(data.get("username", "")).strip().lower()
        password = data.get("password", "")

        if not username or not password:
            return jsonify({
                "success": False,
                "message": "Username and password are required"
            }), 400

        db = initialize_firebase()
        driver_ref = db.collection("drivers").document(username)
        driver_doc = driver_ref.get()

        if not driver_doc.exists:
            return jsonify({
                "success": False,
                "message": "Invalid username or password"
            }), 401

        driver = driver_doc.to_dict()

        if not check_password_hash(
            driver.get("password_hash", ""), password
        ):
            return jsonify({
                "success": False,
                "message": "Invalid username or password"
            }), 401

        session["driver_username"] = username

        return jsonify({
            "success": True,
            "message": "Login successful",
            "driver": {
                "name": driver.get("name"),
                "mobile": driver.get("mobile"),
                "ambulance": driver.get("ambulance"),
                "type": driver.get("type"),
                "hospital": driver.get("hospital"),
                "username": username
            }
        }), 200

    except Exception as error:
        print("Login error:", error)
        return jsonify({
            "success": False,
            "message": "Login failed. Check server logs."
        }), 500


# DRIVER LOGOUT
@auth_bp.route("/logout", methods=["POST"])
def logout_driver():
    session.pop("driver_username", None)

    return jsonify({
        "success": True,
        "message": "Logged out successfully"
    }), 200


# AUTHENTICATION STATUS
@auth_bp.route("/status", methods=["GET"])
def auth_status():
    return jsonify({
        "module": "authentication",
        "status": "active",
        "provider": "Firebase Firestore"
    }), 200
