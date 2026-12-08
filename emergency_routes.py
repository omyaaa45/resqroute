
from flask import Blueprint, jsonify, request, session
from config.firebase_config import initialize_firebase
from datetime import datetime, timezone
from firebase_admin import firestore
import json
import os
import threading
import re

from services.sumo_service import dispatch_ambulance, get_trip_status

emergency_bp = Blueprint(
    "emergency",
    __name__,
    url_prefix="/api/emergency"
)

PROJECT_DIR = r"D:\\ResQRoute"
SIMULATION_DIR = os.path.join(PROJECT_DIR, "simulation")
SIMULATION_RUN_DIR = os.path.join(SIMULATION_DIR, "2026-12-05-22-58-28")
ROUTE_JSON_CANDIDATES = [
    os.path.join(SIMULATION_RUN_DIR, "resqroute_routes.json"),
    os.path.join(SIMULATION_DIR, "resqroute_routes.json"),
    os.path.join(PROJECT_DIR, "resqroute_routes.json"),
    os.path.join(PROJECT_DIR, "website", "resqroute_routes.json")
]
ROUTE_JSON_PATH = next(
    (path for path in ROUTE_JSON_CANDIDATES if os.path.exists(path)),
    ROUTE_JSON_CANDIDATES[0]
)
start_trip_lock = threading.Lock()


def load_validated_route(pickup_id, hospital_id):
    if not os.path.exists(ROUTE_JSON_PATH):
        raise FileNotFoundError(
            "resqroute_routes.json not found. Copy it to " + SIMULATION_RUN_DIR
        )
    with open(ROUTE_JSON_PATH, "r", encoding="utf-8") as file:
        route_table = json.load(file)
    for route in route_table:
        if route.get("pickup_id") == pickup_id and route.get("hospital_id") == hospital_id:
            edges = route.get("edges")
            if not isinstance(edges, list) or not edges:
                raise ValueError("Selected route has no edge sequence")
            return route
    raise ValueError(f"No route found for {pickup_id} to {hospital_id}")


# SUBMIT EMERGENCY REQUEST
@emergency_bp.route("/submit", methods=["POST"])
def submit_emergency():
    try:
        username = session.get("driver_username")

        if not username:
            return jsonify({
                "success": False,
                "message": "Please login first"
            }), 401

        data = request.get_json(silent=True) or {}

        required_fields = [
            "condition",
            "urgency",
            "source",
            "destination"
        ]

        for field in required_fields:
            if not str(data.get(field, "")).strip():
                return jsonify({
                    "success": False,
                    "message": f"{field} is required"
                }), 400

        db = initialize_firebase()

        driver_ref = db.collection("drivers").document(username)
        driver_doc = driver_ref.get()

        if not driver_doc.exists:
            return jsonify({
                "success": False,
                "message": "Driver account not found"
            }), 404

        driver = driver_doc.to_dict() or {}

        # INITIALIZE TRUST SCORE FOR EXISTING DRIVERS
        initial_fields = {}

        if "trustScore" not in driver:
            initial_fields["trustScore"] = 100

        if "duplicateRequestCount" not in driver:
            initial_fields["duplicateRequestCount"] = 0

        if "fakeRequestCount" not in driver:
            initial_fields["fakeRequestCount"] = 0

        if "warningCount" not in driver:
            initial_fields["warningCount"] = 0

        if initial_fields:
            driver_ref.update(initial_fields)
            driver.update(initial_fields)

        # CHECK WHETHER THIS AMBULANCE ALREADY HAS AN ACTIVE REQUEST
        ambulance_no = driver.get("ambulance", "").strip().upper()

        existing_requests = db.collection(
            "emergency_requests"
        ).where(
            "ambulanceNo", "==", ambulance_no
        ).stream()

        duplicate_found = False

        for existing in existing_requests:
            existing_data = existing.to_dict() or {}
            current_status = str(
                existing_data.get("status", "")
            ).strip().lower()

            if not (
                current_status.startswith("completed")
                or current_status.startswith("cancelled")
                or current_status.startswith("rejected")
            ):
                duplicate_found = True
                break

        # DEDUCT 5 POINTS FOR DUPLICATE REQUEST
        if duplicate_found:

            driver_ref.update({
                "trustScore": firestore.Increment(-5),
                "duplicateRequestCount": firestore.Increment(1)
            })

            # SAVE PENALTY HISTORY
            penalty_ref = db.collection(
                "driver_penalties"
            ).document()

            penalty_ref.set({
                "username": username,
                "ambulanceNo": ambulance_no,
                "reason": "Duplicate emergency request",
                "pointsDeducted": 5,
                "action": "Automatic deduction",
                "createdAt": datetime.now(
                    timezone.utc
                ).isoformat()
            })

            return jsonify({
                "success": False,
                "message": "Duplicate request detected. 5 trust points deducted."
            }), 409

        # CHECK DRIVER ACCOUNT STATUS
        account_status = str(
            driver.get("accountStatus", "active")
        ).strip().lower()

        if account_status != "active":
            return jsonify({
                "success": False,
                "message": "Your account is not active. Please contact Traffic Hub."
            }), 403

        # CREATE NEW EMERGENCY REQUEST
        emergency_data = {
            "username": username,
            "driverName": driver.get("name", ""),
            "mobile": driver.get("mobile", ""),
            "ambulanceNo": driver.get("ambulance", ""),
            "ambulanceType": driver.get("type", ""),
            "hospital": driver.get("hospital", ""),
            "condition": str(data["condition"]).strip(),
            "urgency": str(data["urgency"]).strip(),
            "source": str(data["source"]).strip(),
            "destination": str(data["destination"]).strip(),
            "pickupId": str(data.get("pickupId", "")).strip(),
            "hospitalId": str(data.get("hospitalId", "")).strip(),
            "notes": str(data.get("notes", "")).strip(),
            "gps": data.get("gps"),
            "status": "Submitted - awaiting Traffic Hub review",
            "createdAt": datetime.now(
                timezone.utc
            ).isoformat()
        }

        request_ref = db.collection(
            "emergency_requests"
        ).document()

        request_ref.set(emergency_data)

        return jsonify({
            "success": True,
            "message": "Emergency request submitted successfully",
            "requestId": request_ref.id,
            "request": emergency_data
        }), 201

    except Exception as error:
        print("Emergency submission error:", error)

        return jsonify({
            "success": False,
            "message": "Emergency request submission failed"
        }), 500


# GET LOGGED-IN DRIVER REQUESTS
@emergency_bp.route("/my-requests", methods=["GET"])
def get_my_requests():
    try:
        username = session.get("driver_username")

        if not username:
            return jsonify({
                "success": False,
                "message": "Please login first"
            }), 401

        db = initialize_firebase()

        requests_list = db.collection(
            "emergency_requests"
        ).where(
            "username", "==", username
        ).stream()

        results = []

        for item in requests_list:
            request_data = item.to_dict()
            request_data["id"] = item.id
            trip_state = get_trip_status(item.id)
            if trip_state and trip_state.get("status") == "completed":
                if request_data.get("tripStatus") != "Completed":
                    item.reference.update({
                        "tripStatus": "Completed",
                        "status": "Completed",
                        "tripCompletedAt": datetime.now(timezone.utc).isoformat()
                    })
                    request_data["tripStatus"] = "Completed"
                    request_data["status"] = "Completed"
            results.append(request_data)

        results.sort(
            key=lambda item: item.get("createdAt", ""),
            reverse=True
        )

        return jsonify({
            "success": True,
            "requests": results
        }), 200

    except Exception as error:
        print("Request retrieval error:", error)

        return jsonify({
            "success": False,
            "message": "Could not retrieve emergency requests"
        }), 500


@emergency_bp.route("/start-trip", methods=["POST"])
def start_trip():
    try:
        username = session.get("driver_username")
        if not username:
            return jsonify({"success": False, "message": "Please login first"}), 401

        data = request.get_json(silent=True) or {}
        request_id = str(data.get("request_id", "")).strip()
        if not request_id:
            return jsonify({"success": False, "message": "request_id is required"}), 400

        db = initialize_firebase()
        request_ref = db.collection("emergency_requests").document(request_id)
        request_doc = request_ref.get()
        if not request_doc.exists:
            return jsonify({"success": False, "message": "Emergency request not found"}), 404

        emergency = request_doc.to_dict() or {}
        if emergency.get("username") != username:
            return jsonify({"success": False, "message": "You are not allowed to start this request"}), 403
        if emergency.get("status") != "Approved by Traffic Hub":
            return jsonify({"success": False, "message": "Traffic Hub approval is required"}), 409
        if emergency.get("tripStatus") in ("Trip in progress", "Completed"):
            return jsonify({"success": False, "message": "This trip has already been started or completed"}), 409

        pickup_id = str(emergency.get("pickupId", "")).strip()
        hospital_id = str(emergency.get("hospitalId", "")).strip()
        if not pickup_id or not hospital_id:
            return jsonify({
                "success": False,
                "message": "This request lacks pickup/hospital IDs. Submit a new request from the updated dashboard."
            }), 400

        with start_trip_lock:
            latest = request_ref.get().to_dict() or {}
            if latest.get("tripStatus") in ("Trip in progress", "Completed"):
                return jsonify({"success": False, "message": "This trip is already started"}), 409

            route = load_validated_route(pickup_id, hospital_id)
            trip = {
                "request_id": request_id, "pickup_id": pickup_id,
                "hospital_id": hospital_id,
                "pickup_name": route.get("pickup_name", emergency.get("source", "")),
                "hospital_name": route.get("hospital_name", emergency.get("destination", "")),
                "edges": route["edges"],
                "start_edge": route.get("start_edge") or route["edges"][0],
                "end_edge": route.get("end_edge") or route["edges"][-1],
                "start_offset_m": route.get("start_offset_m", 0),
                "end_offset_m": route.get("end_offset_m", 0),
                "distance_m": route.get("distance_m")
            }
            accepted, message = dispatch_ambulance(trip)
            if not accepted:
                print("DISPATCH FAILED:", message)
                return jsonify({"success": False, "message": message}), 503

            request_ref.update({
                "tripStatus": "Trip in progress",
                "status": "Trip in progress",
                "tripStartedAt": datetime.now(timezone.utc).isoformat()
            })

        return jsonify({
            "success": True, "message": message, "requestId": request_id,
            "pickupId": pickup_id, "hospitalId": hospital_id,
            "routeDistanceM": route.get("distance_m")
        }), 200
    except Exception as error:
        print("Start trip error:", error)
        return jsonify({"success": False, "message": str(error)}), 500


# EMERGENCY API STATUS
@emergency_bp.route("/status", methods=["GET"])
def emergency_status():
    return jsonify({
        "module": "emergency_requests",
        "status": "active",
        "database": "Firebase Firestore"
    }), 200

@emergency_bp.route("/live-trip", methods=["GET"])
def live_trip():
    try:
        from services.sumo_service import get_status

        sumo_status = get_status()
        active_trip = sumo_status.get("active_trip")

        if not active_trip:
            return jsonify({
                "success": True,
                "active": False,
                "trip": None,
                "message": "No active ambulance trip"
            }), 200

        return jsonify({
            "success": True,
            "active": True,
            "trip": active_trip
        }), 200

    except Exception as e:
        return jsonify({
            "success": False,
            "message": str(e)
        }), 500
