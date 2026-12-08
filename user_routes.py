
from flask import Blueprint, jsonify

user_bp = Blueprint("user", __name__, url_prefix="/api/user")


@user_bp.route("/status", methods=["GET"])
def user_status():
    return jsonify({
        "module": "user",
        "status": "under_development",
        "project": "ResQRoute"
    }), 200
