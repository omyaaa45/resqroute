
from flask import Blueprint, request, jsonify, session, render_template, redirect
from werkzeug.security import check_password_hash
from config.firebase_config import initialize_firebase
from datetime import datetime, timezone

admin_bp = Blueprint("admin", __name__)


# ==========================================
# ADMIN LOGIN PAGE
# ==========================================

@admin_bp.route("/admin/login")
def admin_login_page():

    if session.get("admin_role") == "admin":
        return redirect("/admin/dashboard")

    return render_template("admin_login.html")


# ==========================================
# ADMIN LOGIN API
# ==========================================

@admin_bp.route("/api/admin/login", methods=["POST"])
def admin_login():

    try:
        data = request.get_json() or {}

        username = data.get("username", "").strip()
        password = data.get("password", "")

        if not username or not password:
            return jsonify({
                "success": False,
                "message": "Enter username and password."
            }), 400

        db = initialize_firebase()

        admin_ref = db.collection("admins").document(username)
        admin_doc = admin_ref.get()

        if not admin_doc.exists:
            return jsonify({
                "success": False,
                "message": "Invalid admin credentials."
            }), 401

        admin = admin_doc.to_dict()

        if not check_password_hash(
            admin.get("passwordHash", ""),
            password
        ):
            return jsonify({
                "success": False,
                "message": "Invalid admin credentials."
            }), 401

        if admin.get("role") != "admin" or admin.get("active") is not True:
            return jsonify({
                "success": False,
                "message": "Admin account is inactive or unauthorized."
            }), 403

        session.clear()
        session["admin_username"] = username
        session["admin_role"] = "admin"

        return jsonify({
            "success": True,
            "message": "Admin login successful."
        }), 200

    except Exception as error:

        print("Admin login error:", error)

        return jsonify({
            "success": False,
            "message": "Server error during admin login."
        }), 500


# ==========================================
# ADMIN DASHBOARD PAGE
# ==========================================

@admin_bp.route("/admin/dashboard")
def admin_dashboard():

    if session.get("admin_role") != "admin":
        return redirect("/admin/login")

    return render_template("admin_dashboard.html")


# ==========================================
# ADMIN LOGOUT
# ==========================================

@admin_bp.route("/api/admin/logout", methods=["POST"])
def admin_logout():

    if session.get("admin_role") == "admin":
        session.clear()

    return jsonify({
        "success": True,
        "message": "Admin logged out."
    })


# ==========================================
# GET ALL EMERGENCY REQUESTS
# ==========================================

@admin_bp.route("/api/admin/emergency-requests", methods=["GET"])
def get_emergency_requests():

    if session.get("admin_role") != "admin":
        return jsonify({
            "success": False,
            "message": "Unauthorized access"
        }), 401

    try:

        db = initialize_firebase()

        docs = db.collection("emergency_requests").stream()

        requests_list = []

        for doc in docs:

            data = doc.to_dict()
            data["id"] = doc.id

            requests_list.append(data)

        requests_list.sort(
            key=lambda item: item.get("createdAt", ""),
            reverse=True
        )

        return jsonify({
            "success": True,
            "requests": requests_list
        })

    except Exception as e:

        print("Get emergency requests error:", e)

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# ==========================================
# UPDATE EMERGENCY REQUEST STATUS
# APPROVE / REJECT / COMPLETE
# ==========================================

@admin_bp.route(
    "/api/admin/emergency-requests/<request_id>/status",
    methods=["POST"]
)
def update_emergency_request_status(request_id):

    if session.get("admin_role") != "admin":
        return jsonify({
            "success": False,
            "message": "Unauthorized access"
        }), 401

    try:

        data = request.get_json(silent=True) or {}

        new_status = data.get("status", "")

        if not isinstance(new_status, str):
            return jsonify({
                "success": False,
                "message": "Invalid status."
            }), 400

        new_status = new_status.strip().lower()

        status_map = {
            "approved": "Approved by Traffic Hub",
            "rejected": "Rejected by Traffic Hub",
            "completed": "Completed"
        }

        if new_status not in status_map:

            return jsonify({
                "success": False,
                "message": "Invalid status."
            }), 400

        db = initialize_firebase()

        request_ref = db.collection(
            "emergency_requests"
        ).document(request_id)

        request_doc = request_ref.get()

        if not request_doc.exists:

            return jsonify({
                "success": False,
                "message": "Emergency request not found."
            }), 404

        request_data = request_doc.to_dict()

        current_status = str(
            request_data.get("status", "")
        ).strip().lower()

        # Only pending requests can be approved or rejected
        if new_status in ["approved", "rejected"]:

            if current_status != "submitted - awaiting traffic hub review":

                return jsonify({
                    "success": False,
                    "message": "Only pending requests can be approved or rejected."
                }), 400

        # Only approved requests can be completed
        if new_status == "completed":

            if current_status != "approved by traffic hub":

                return jsonify({
                    "success": False,
                    "message": "Only approved requests can be marked completed."
                }), 400

        update_data = {
            "status": status_map[new_status],
            "updatedAt": datetime.now(timezone.utc).isoformat()
        }

        if new_status == "completed":

            update_data["completedAt"] = datetime.now(
                timezone.utc
            ).isoformat()

        request_ref.update(update_data)

        return jsonify({
            "success": True,
            "message": "Emergency request status updated successfully.",
            "status": status_map[new_status]
        }), 200

    except Exception as e:

        print("Update emergency request error:", e)

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500
