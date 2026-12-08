
from flask import Blueprint, jsonify, request

from services.sumo_service import (
    start_simulation,
    stop_simulation,
    pause_simulation,
    resume_simulation,
    get_status,
    request_signal_phase,
    request_priority_decision
)

sumo_bp = Blueprint(
    "sumo",
    __name__,
    url_prefix="/api/sumo"
)


def local_access_only():
    return request.remote_addr in ("127.0.0.1", "::1")


@sumo_bp.route("/start", methods=["POST"])
def start():

    if not local_access_only():
        return jsonify({"error": "Admin authentication required"}), 403

    success, message = start_simulation()

    return jsonify({
        "success": success,
        "message": message
    }), 200 if success else 409


@sumo_bp.route("/stop", methods=["POST"])
def stop():

    if not local_access_only():
        return jsonify({"error": "Admin authentication required"}), 403

    success, message = stop_simulation()

    return jsonify({
        "success": success,
        "message": message
    }), 200 if success else 409


@sumo_bp.route("/pause", methods=["POST"])
def pause():

    if not local_access_only():
        return jsonify({"error": "Admin authentication required"}), 403

    success, message = pause_simulation()

    return jsonify({
        "success": success,
        "message": message
    }), 200 if success else 409


@sumo_bp.route("/resume", methods=["POST"])
def resume():

    if not local_access_only():
        return jsonify({"error": "Admin authentication required"}), 403

    success, message = resume_simulation()

    return jsonify({
        "success": success,
        "message": message
    }), 200 if success else 409


@sumo_bp.route("/status", methods=["GET"])
def status():

    return jsonify(get_status()), 200


@sumo_bp.route("/signal", methods=["POST"])
def change_signal():

    if not local_access_only():
        return jsonify({"error": "Admin authentication required"}), 403

    data = request.get_json(silent=True) or {}

    tls_id = data.get("tls_id")
    phase_index = data.get("phase_index")

    if not isinstance(tls_id, str) or not isinstance(phase_index, int) or isinstance(phase_index, bool):
        return jsonify({
            "success": False,
            "message": "Provide tls_id and integer phase_index"
        }), 400

    success, message = request_signal_phase(
        tls_id,
        phase_index
    )

    return jsonify({
        "success": success,
        "message": message
    }), 200 if success else 400


@sumo_bp.route("/priority/decision", methods=["POST"])
def priority_decision():

    if not local_access_only():
        return jsonify({"success": False, "message": "Admin authentication required"}), 403

    data = request.get_json(silent=True) or {}

    success, message = request_priority_decision(
        str(data.get("action", "")).strip().lower(),
        str(data.get("alert_id", "")).strip()
    )

    return jsonify({
        "success": success,
        "message": message
    }), 200 if success else 400
