
import os
import sys
import time
import threading
import queue
import re


# ==================================================
# SUMO CONFIGURATION
# ==================================================

SUMO_HOME = os.environ.get(
    "SUMO_HOME",
    r"C:\Program Files (x86)\SUMO"
)

if SUMO_HOME not in sys.path:
    sys.path.append(SUMO_HOME)

SUMO_TOOLS = os.path.join(SUMO_HOME, "tools")

if SUMO_TOOLS not in sys.path:
    sys.path.append(SUMO_TOOLS)

import traci


# ==================================================
# PROJECT PATHS
# ==================================================

PROJECT_DIR = r"D:\ResQRoute"
SIMULATION_DIR = os.path.join(PROJECT_DIR, "simulation")

CHIKODI_DIR = os.path.join(
    SIMULATION_DIR,
    "2026-12-05-22-58-28"
)

NETWORK_FILE = os.path.join(
    CHIKODI_DIR,
    "osm.net.xml.gz"
)

ROUTE_FILES = [
    os.path.join(CHIKODI_DIR, "osm.motorcycle.trips.xml"),
    os.path.join(CHIKODI_DIR, "osm.passenger.trips.xml"),
    os.path.join(CHIKODI_DIR, "osm.truck.trips.xml"),
    os.path.join(CHIKODI_DIR, "ambulance.rou.xml")
]

ROUTE_FILE = ",".join(ROUTE_FILES)

ROUTES_JSON_CANDIDATES = [
    os.path.join(CHIKODI_DIR, "resqroute_routes.json"),
    os.path.join(SIMULATION_DIR, "resqroute_routes.json"),
    os.path.join(PROJECT_DIR, "resqroute_routes.json"),
    os.path.join(PROJECT_DIR, "website", "resqroute_routes.json")
]
ROUTES_JSON = next(
    (path for path in ROUTES_JSON_CANDIDATES if os.path.exists(path)),
    ROUTES_JSON_CANDIDATES[0]
)


# ==================================================
# SIMULATION SETTINGS
# ==================================================

SIMULATION_END_TIME = 3600
STEP_DELAY = 1.0

MANUAL_PHASE_HOLD_SECONDS = 25

START_TIMEOUT = 15
COMMAND_TIMEOUT = 10

AMBULANCE_ID = "belgaum_ambulance_3j"
AMBULANCE_ALERT_DISTANCE = 150

# Signal priority: automatic green if the admin has not answered by this distance
AUTO_GREEN_DISTANCE = 100
PRIORITY_YELLOW_SECONDS = 3
PRIORITY_PASS_GRACE_SECONDS = 3
PRIORITY_MAX_HOLD_SECONDS = 90


# ==================================================
# TRAFFIC LIGHTS
# ==================================================

TRAFFIC_LIGHTS = {
    "3413300425": "JUNCTION 1",
    "cluster_12837273272_1665441596": "JUNCTION 2",
    "cluster_3413300445_6861648760": "JUNCTION 3"
}

TRAFFIC_LIGHT_PHASE_COUNTS = {
    "3413300425": 8,
    "cluster_12837273272_1665441596": 4,
    "cluster_3413300445_6861648760": 4
}


# ==================================================
# GLOBAL VARIABLES
# ==================================================

simulation_thread = None

stop_event = threading.Event()
pause_event = threading.Event()
simulation_ready = threading.Event()

command_queue = queue.Queue()

state_lock = threading.Lock()

simulation_status = "stopped"
simulation_message = "SUMO simulation stopped"

simulation_time = 0
last_error = None

manual_overrides = {}

# Ambulance alert
pending_alert = None
alert_counter = 0
active_trip = None
handled_tls = set()
priority_jobs = {}
trip_lock = threading.Lock()


# ==================================================
# CACHED STATUS SNAPSHOT
# Flask reads this snapshot.
# Only the SUMO thread accesses TraCI.
# ==================================================

status_snapshot = {
    "status": "stopped",
    "message": "SUMO simulation stopped",
    "simulation_time": 0,
    "ambulance_active": False,
    "total_vehicles": 0,
    "signals": {},
    "manual_overrides": {},
    "pending_alert": None,
    "last_error": None,
    "active_trip": None
}


# ==================================================
# AMBULANCE DETECTION
# SUMO THREAD ONLY
# ==================================================

def detect_ambulance_approach():

    global pending_alert
    global alert_counter

    if AMBULANCE_ID not in traci.vehicle.getIDList():
        pending_alert = None
        return

    next_tls_list = traci.vehicle.getNextTLS(AMBULANCE_ID)

    # Keep the alert up to date. Drop it once the ambulance has passed the junction.
    if pending_alert is not None:
        current_item = None
        for item in next_tls_list:
            if item[0] == pending_alert["junction_id"]:
                current_item = item
                break
        if current_item is None:
            handled_tls.add(pending_alert["junction_id"])
            pending_alert = None
            return
        pending_alert["distance_m"] = round(current_item[2], 2)
        pending_alert["link_index"] = current_item[1]
        # Admin did not answer in time: give the green automatically.
        if current_item[2] <= AUTO_GREEN_DISTANCE:
            alert = pending_alert
            handled_tls.add(alert["junction_id"])
            pending_alert = None
            try:
                _apply_priority(alert)
                _add_driver_message(
                    alert["junction_name"] + " cleared automatically. Green signal given for the ambulance. Proceed.",
                    alert["junction_id"])
            except Exception as error:
                print("Auto green failed:", error)
                _add_driver_message(
                    alert["junction_name"] + " could not be cleared automatically. Slow down and proceed with caution.",
                    alert["junction_id"])
        return

    for tls_data in next_tls_list:

        tls_id = tls_data[0]
        link_index = tls_data[1]
        distance = tls_data[2]
        signal_state = tls_data[3]

        if tls_id in handled_tls or distance < 0:
            continue

        if distance <= AMBULANCE_ALERT_DISTANCE:

            alert_counter += 1

            pending_alert = {
                "alert_id": str(alert_counter),
                "junction_id": tls_id,
                "junction_name": TRAFFIC_LIGHTS.get(tls_id, "JUNCTION " + str(tls_id)),
                "ambulance_id": AMBULANCE_ID,
                "distance_m": round(distance, 2),
                "link_index": link_index,
                "signal_state": signal_state,
                "movement": traci.vehicle.getRoadID(AMBULANCE_ID),
                "status": "pending",
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "sim_time": traci.simulation.getTime()
            }

            break


def _priority_target_state(tls_id, link_index):
    # Green only for the road the ambulance is on. Every other direction is red.
    links = traci.trafficlight.getControlledLinks(tls_id)
    count = len(links)
    ambulance_edge = None
    if link_index < count and links[link_index]:
        ambulance_edge = traci.lane.getEdgeID(links[link_index][0][0])
    state = ""
    for index in range(count):
        green = index == link_index
        if not green and ambulance_edge and links[index]:
            green = traci.lane.getEdgeID(links[index][0][0]) == ambulance_edge
        state += "G" if green else "r"
    return state


def _apply_priority(alert):
    tls_id = alert["junction_id"]
    target = _priority_target_state(tls_id, alert["link_index"])
    current = traci.trafficlight.getRedYellowGreenState(tls_id)
    phase_number = traci.trafficlight.getPhase(tls_id)
    now = traci.simulation.getTime()
    job = priority_jobs.get(tls_id)
    program = job["program"] if job else traci.trafficlight.getProgram(tls_id)
    yellow = ""
    need_yellow = False
    for index, wanted in enumerate(target):
        old = current[index] if index < len(current) else "r"
        if wanted == "G":
            yellow += old if old in "Gg" else "r"
        elif old in "Gg":
            yellow += "y"
            need_yellow = True
        else:
            yellow += "r"
    if need_yellow:
        traci.trafficlight.setRedYellowGreenState(tls_id, yellow)
        phase = "yellow"
    else:
        traci.trafficlight.setRedYellowGreenState(tls_id, target)
        phase = "green"
    priority_jobs[tls_id] = {
        "program": program, "target": target, "phase": phase,
        "until": now + PRIORITY_YELLOW_SECONDS, "started": now, "passed_at": None
    }
    manual_overrides[tls_id] = {
        "phase": phase_number, "start_time": now, "end_time": now + PRIORITY_MAX_HOLD_SECONDS
    }


def _restore_priority(tls_id):
    job = priority_jobs.pop(tls_id, None)
    manual_overrides.pop(tls_id, None)
    if job:
        traci.trafficlight.setProgram(tls_id, job["program"])


def process_priority_jobs():
    # Yellow first, then green for the ambulance, then back to the normal timer.
    if not priority_jobs:
        return
    try:
        now = traci.simulation.getTime()
        present = AMBULANCE_ID in traci.vehicle.getIDList()
        upcoming = [item[0] for item in traci.vehicle.getNextTLS(AMBULANCE_ID)] if present else []
        for tls_id in list(priority_jobs):
            job = priority_jobs[tls_id]
            if job["phase"] == "yellow":
                if now < job["until"]:
                    continue
                traci.trafficlight.setRedYellowGreenState(tls_id, job["target"])
                job["phase"] = "green"
            passed = (not present) or (tls_id not in upcoming)
            if not passed:
                job["passed_at"] = None
            elif job["passed_at"] is None:
                job["passed_at"] = now
            waited_out = now - job["started"] > PRIORITY_MAX_HOLD_SECONDS
            cleared = job["passed_at"] is not None and now - job["passed_at"] >= PRIORITY_PASS_GRACE_SECONDS
            if cleared or waited_out:
                _restore_priority(tls_id)
    except Exception as error:
        print("Signal priority update failed:", error)


def _old_detect_ambulance_approach():

    global pending_alert
    global alert_counter

    # Do not create another alert while one is pending.
    if pending_alert is not None:
        return

    vehicle_ids = traci.vehicle.getIDList()

    if AMBULANCE_ID not in vehicle_ids:
        return

    # Get the ambulance's next traffic lights.
    next_tls_list = traci.vehicle.getNextTLS(AMBULANCE_ID)

    if not next_tls_list:
        return

    for tls_data in next_tls_list:

        tls_id = tls_data[0]
        link_index = tls_data[1]
        distance = tls_data[2]
        signal_state = tls_data[3]

        # Only monitor configured Chikodi traffic lights.
        if tls_id not in TRAFFIC_LIGHTS:
            continue

        if distance < 0:
            continue

        if distance <= AMBULANCE_ALERT_DISTANCE:

            alert_counter += 1

            pending_alert = {
                "alert_id": str(alert_counter),
                "junction_id": tls_id,
                "junction_name": TRAFFIC_LIGHTS[tls_id],
                "ambulance_id": AMBULANCE_ID,
                "distance_m": round(distance, 2),
                "link_index": link_index,
                "signal_state": signal_state,
                "status": "pending",
                "created_at": traci.simulation.getTime()
            }

            break


# ==================================================
# UPDATE STATUS SNAPSHOT
# SUMO THREAD ONLY
# ==================================================

def _driving_lane(edge_id):
    for index in range(traci.edge.getLaneNumber(edge_id)):
        allowed = traci.lane.getAllowed(f"{edge_id}_{index}")
        if not allowed or "all" in allowed or "emergency" in allowed or "passenger" in allowed:
            return index
    return 0


def build_route_geometry(edge_ids):
    points = []
    for edge_id in edge_ids:
        lane_id = f"{edge_id}_{_driving_lane(edge_id)}"
        for shape_point in traci.lane.getShape(lane_id):
            lon, lat = traci.simulation.convertGeo(shape_point[0], shape_point[1])
            point = [round(lon, 6), round(lat, 6)]
            if not points or points[-1] != point:
                points.append(point)
    return points


def edge_point(edge_id, position):
    lon, lat = traci.simulation.convert2D(edge_id, position, _driving_lane(edge_id), True)
    return {"lat": round(lat, 6), "lon": round(lon, 6)}


def build_live_trip():
    if active_trip is None:
        return None
    trip = active_trip.copy()
    trip["pending_alert"] = pending_alert.copy() if pending_alert is not None else None
    if trip.get("status") in ("in_progress", "completed") and AMBULANCE_ID in traci.vehicle.getIDList():
        try:
            x, y = traci.vehicle.getPosition(AMBULANCE_ID)
            lon, lat = traci.simulation.convertGeo(x, y)
            trip["location"] = {"lat": round(lat, 6), "lon": round(lon, 6)}
            trip["speed_mps"] = traci.vehicle.getSpeed(AMBULANCE_ID)
            trip["distance_travelled_m"] = round(traci.vehicle.getDistance(AMBULANCE_ID), 1)
        except Exception as error:
            trip["location_error"] = str(error)
    return trip


def update_status_snapshot():

    global status_snapshot

    vehicle_ids = traci.vehicle.getIDList()

    signals = {}

    for tls_id, junction_name in TRAFFIC_LIGHTS.items():

        phase = traci.trafficlight.getPhase(tls_id)

        signal_state = traci.trafficlight.getRedYellowGreenState(
            tls_id
        )

        signals[tls_id] = {
            "name": junction_name,
            "phase": phase,
            "signal_state": signal_state
        }

    ambulance_active = AMBULANCE_ID in vehicle_ids

    new_snapshot = {
        "status": simulation_status,
        "message": simulation_message,
        "simulation_time": traci.simulation.getTime(),
        "ambulance_active": ambulance_active,
        "total_vehicles": len(vehicle_ids),
        "signals": signals,
        "manual_overrides": manual_overrides.copy(),
        "pending_alert": (
            pending_alert.copy()
            if pending_alert is not None
            else None
        ),
        "last_error": last_error,
        "active_trip": build_live_trip()
    }

    with state_lock:
        status_snapshot = new_snapshot


# ==================================================
# PROCESS SIGNAL COMMANDS
# SUMO THREAD ONLY
# ==================================================

def _green_phase_for_link(tls_id, link_index):
    current_program = traci.trafficlight.getProgram(tls_id)
    logics = traci.trafficlight.getAllProgramLogics(tls_id)
    logic = next((item for item in logics if item.programID == current_program), logics[0])
    best = None
    for index, phase in enumerate(logic.phases):
        state = phase.state
        if link_index < len(state):
            if state[link_index] == "G":
                return index
            if state[link_index] == "g" and best is None:
                best = index
    if best is None:
        raise ValueError("No green phase found for the ambulance direction")
    return best


def _add_driver_message(text, junction_id=None):
    if active_trip is None:
        return
    previous = active_trip.get("driver_message") or {}
    active_trip["driver_message"] = {
        "text": text,
        "junction_id": junction_id,
        "time": time.strftime("%H:%M:%S"),
        "seq": int(previous.get("seq", 0)) + 1
    }


def _process_decision_command(command):
    global pending_alert
    alert = pending_alert
    if alert is None or str(alert["alert_id"]) != str(command["alert_id"]):
        raise ValueError("This alert is no longer pending")
    tls_id = alert["junction_id"]
    name = alert["junction_name"]
    if command["action"] == "approve":
        _apply_priority(alert)
        text = name + " is clear. Manual green signal given by Traffic Hub. Proceed."
        result = name + ": green for the ambulance, all other directions red."
    else:
        text = name + " was NOT cleared by Traffic Hub. Slow down and proceed with caution."
        result = name + ": signal priority denied."
    handled_tls.add(tls_id)
    pending_alert = None
    _add_driver_message(text, tls_id)
    return result


def _process_dispatch_command(command):
    global active_trip
    trip = command["trip"]
    handled_tls.clear()

    if active_trip and active_trip.get("status") == "in_progress":
        raise RuntimeError("Another ambulance trip is already in progress")
    for old_tls in list(priority_jobs):
        _restore_priority(old_tls)
    if AMBULANCE_ID in traci.vehicle.getIDList():
        # The ambulance from the last trip is parked at the hospital. Remove it.
        traci.vehicle.remove(AMBULANCE_ID)
        traci.simulationStep()
        if AMBULANCE_ID in traci.vehicle.getIDList():
            raise RuntimeError(f"Ambulance {AMBULANCE_ID} could not be removed from SUMO")

    edges = trip["edges"]
    known_edges = set(traci.edge.getIDList())
    missing = [edge for edge in edges if edge not in known_edges]
    if missing:
        raise ValueError(f"Unknown SUMO route edges: {missing}")

    start_edge, end_edge = trip["start_edge"], trip["end_edge"]
    start_pos, end_pos = float(trip["start_offset_m"]), float(trip["end_offset_m"])
    start_len, end_len = traci.lane.getLength(f"{start_edge}_0"), traci.lane.getLength(f"{end_edge}_0")
    # Offsets in the route file can be a little longer than the edge in the
    # current network. Keep them inside the edge instead of failing.
    start_pos = max(0.0, min(start_pos, start_len - 5.0))
    end_pos = max(0.0, min(end_pos, end_len - 0.5))

    traci.route.add(command["route_id"], edges)
    traci.vehicle.add(
        vehID=AMBULANCE_ID, routeID=command["route_id"], typeID="ambulance",
        depart="now", departLane="best", departPos=str(start_pos), departSpeed="max"
    )
    active_trip = {
        "request_id": trip["request_id"], "pickup_id": trip["pickup_id"],
        "hospital_id": trip["hospital_id"], "pickup_name": trip["pickup_name"],
        "hospital_name": trip["hospital_name"], "route_id": command["route_id"],
        "ambulance_id": AMBULANCE_ID, "distance_m": trip.get("distance_m"),
        "start_edge": start_edge, "end_edge": end_edge,
        "start_offset_m": start_pos, "end_offset_m": end_pos,
        "status": "in_progress", "started_simulation_time": traci.simulation.getTime(),
        "completed_simulation_time": None,
        "message": "Ambulance dispatched in SUMO"
    }
    try:
        active_trip["route_geometry"] = build_route_geometry(edges)
        active_trip["pickup_location"] = edge_point(start_edge, start_pos)
        active_trip["hospital_location"] = edge_point(end_edge, end_pos)
    except Exception as error:
        active_trip["geometry_error"] = str(error)


def _set_hospital_stop():
    edge = active_trip["end_edge"]
    lane = _driving_lane(edge)
    length = traci.lane.getLength(f"{edge}_{lane}")
    stop_pos = min(max(10.0, float(active_trip["end_offset_m"])), length - 1.0)
    for flags in (1, 0):
        try:
            traci.vehicle.setStop(AMBULANCE_ID, edge, pos=stop_pos, laneIndex=lane,
                                  duration=100000.0, flags=flags)
            active_trip["stop_set"] = True
            return
        except Exception as error:
            print("Hospital stop (flags", flags, ") failed:", error)


def monitor_ambulance_trip():
    global active_trip
    if not active_trip or active_trip.get("status") != "in_progress":
        return
    if AMBULANCE_ID not in traci.vehicle.getIDList():
        now = traci.simulation.getTime()
        if active_trip.get("seen"):
            active_trip["status"] = "completed"
            active_trip["completed_simulation_time"] = now
            active_trip["message"] = "Ambulance reached the hospital"
        elif now - active_trip.get("started_simulation_time", now) > 60:
            active_trip["status"] = "failed"
            active_trip["completed_simulation_time"] = now
            active_trip["message"] = "Ambulance could not be placed at the pickup point"
        return
    if not active_trip.get("seen"):
        active_trip["seen"] = True
        _set_hospital_stop()
        try:
            print("Traffic lights on route:", [(item[0], round(item[2])) for item in traci.vehicle.getNextTLS(AMBULANCE_ID)])
        except Exception:
            pass
        try:
            traci.gui.trackVehicle("View #0", AMBULANCE_ID)
            traci.gui.setZoom("View #0", 2000)
        except Exception:
            pass
    if active_trip.get("stop_set"):
        # The ambulance parks at the hospital and stays visible in SUMO.
        if traci.vehicle.isStopped(AMBULANCE_ID):
            active_trip["status"] = "completed"
            active_trip["completed_simulation_time"] = traci.simulation.getTime()
            active_trip["message"] = "Ambulance reached the hospital"
        return
    target_distance = active_trip.get("distance_m")
    travelled_distance = traci.vehicle.getDistance(AMBULANCE_ID)

    # Route JSON stores the generated route length. Use travelled distance
    # so same-edge routes with different offsets do not complete immediately.
    if target_distance is not None and travelled_distance >= float(target_distance):
        traci.vehicle.setSpeed(AMBULANCE_ID, 0)
        active_trip["status"] = "completed"
        active_trip["completed_simulation_time"] = traci.simulation.getTime()
        active_trip["message"] = "Ambulance completed the configured SUMO route distance"


def process_commands():
    global manual_overrides
    while True:
        try:
            command = command_queue.get_nowait()
        except queue.Empty:
            break
        try:
            if command.get("type") == "dispatch":
                _process_dispatch_command(command)
                command["result"] = (True, "Ambulance dispatch accepted by SUMO")
            elif command.get("type") == "decision":
                command["result"] = (True, _process_decision_command(command))
            else:
                tls_id = command["tls_id"]
                phase_index = command["phase_index"]
                if tls_id not in TRAFFIC_LIGHTS:
                    raise ValueError("Invalid traffic light ID")
                programs = traci.trafficlight.getAllProgramLogics(tls_id)
                if not programs:
                    raise ValueError("No traffic-light program found")
                phase_count = len(programs[0].phases)
                if phase_index < 0 or phase_index >= phase_count:
                    raise ValueError("Invalid traffic-light phase")
                traci.trafficlight.setPhase(tls_id, phase_index)
                traci.trafficlight.setPhaseDuration(tls_id, MANUAL_PHASE_HOLD_SECONDS)
                actual_phase = traci.trafficlight.getPhase(tls_id)
                if actual_phase != phase_index:
                    raise RuntimeError("Requested phase was not applied")
                now = traci.simulation.getTime()
                manual_overrides[tls_id] = {
                    "phase": phase_index, "start_time": now,
                    "end_time": now + MANUAL_PHASE_HOLD_SECONDS
                }
                command["result"] = (
                    True, f"{TRAFFIC_LIGHTS[tls_id]}: Phase {phase_index} applied. "
                    f"Temporary override: {MANUAL_PHASE_HOLD_SECONDS} seconds."
                )
        except Exception as error:
            command["result"] = (False, f"Command failed: {error}")
        finally:
            command["event"].set()
            command_queue.task_done()


# ==================================================
# SUMO SIMULATION THREAD
# ==================================================

def draw_hospital_buildings():
    # A red building with a white cross at each hospital stop point.
    import json
    try:
        data = json.load(open(ROUTES_JSON, encoding="utf-8"))
        records = data if isinstance(data, list) else data.get("routes", [])
    except Exception as error:
        print("Hospital buildings skipped:", error)
        return
    hospitals = {}
    for record in records:
        hospital_id = record.get("hospital_id")
        if hospital_id and hospital_id not in hospitals:
            hospitals[hospital_id] = record
    for hospital_id, record in hospitals.items():
        try:
            edge = record["end_edge"]
            lane = _driving_lane(edge)
            length = traci.lane.getLength(f"{edge}_{lane}")
            pos = min(max(10.0, float(record["end_offset_m"])), length - 1.0)
            x1, y1 = traci.simulation.convert2D(edge, max(pos - 3.0, 0.0), lane, False)
            x2, y2 = traci.simulation.convert2D(edge, min(pos + 3.0, length), lane, False)
            dx, dy = x2 - x1, y2 - y1
            norm = (dx * dx + dy * dy) ** 0.5 or 1.0
            ux, uy = dx / norm, dy / norm
            px, py = -uy, ux
            cx = (x1 + x2) / 2 + px * 22.0
            cy = (y1 + y2) / 2 + py * 22.0

            def corner(a, b):
                return (cx + ux * a + px * b, cy + uy * a + py * b)

            building = [corner(-15, -15), corner(15, -15), corner(15, 15), corner(-15, 15)]
            bar_h = [corner(-9, -2.5), corner(9, -2.5), corner(9, 2.5), corner(-9, 2.5)]
            bar_v = [corner(-2.5, -9), corner(2.5, -9), corner(2.5, 9), corner(-2.5, 9)]
            traci.polygon.add("hospital_" + hospital_id, building, (200, 30, 30, 255), True, "hospital", 10)
            traci.polygon.add("hospital_" + hospital_id + "_h", bar_h, (255, 255, 255, 255), True, "hospital", 11)
            traci.polygon.add("hospital_" + hospital_id + "_v", bar_v, (255, 255, 255, 255), True, "hospital", 11)
        except Exception as error:
            print("Hospital building", hospital_id, "failed:", error)


def run_simulation():

    global simulation_status
    global simulation_message
    global simulation_time
    global last_error
    global manual_overrides
    global status_snapshot
    global pending_alert
    global alert_counter

    sumo_started = False

    try:

        if not os.path.exists(NETWORK_FILE):
            raise FileNotFoundError(
                f"Network file not found: {NETWORK_FILE}"
            )

        for route_file in ROUTE_FILES:

            if not os.path.exists(route_file):
                raise FileNotFoundError(
                    f"Route file not found: {route_file}"
                )

        sumo_command = [
            "sumo-gui",
            "-n", NETWORK_FILE,
            "-r", ROUTE_FILE,
            "--start",
            "--no-step-log", "true",
            "--no-warnings", "true",
            "--time-to-teleport", "-1"
        ]

        traci.start(sumo_command)

        sumo_started = True

        priority_jobs.clear()
        try:
            draw_hospital_buildings()
        except Exception as error:
            print("Hospital buildings failed:", error)

        simulation_time = 0
        last_error = None
        manual_overrides = {}

        pending_alert = None
        alert_counter = 0

        with state_lock:

            simulation_status = "running"
            simulation_message = "SUMO simulation is running"

        simulation_ready.set()

        update_status_snapshot()

        # Main simulation loop

        while (
            not stop_event.is_set()
            and traci.simulation.getTime() < SIMULATION_END_TIME
        ):

            if pause_event.is_set():
                time.sleep(0.1)
                continue

            process_commands()

            traci.simulationStep()
            monitor_ambulance_trip()

            # Detect ambulance approaching next traffic light.
            detect_ambulance_approach()
            process_priority_jobs()

            simulation_time = traci.simulation.getTime()

            current_time = simulation_time

            # Remove expired manual overrides.

            expired = [
                tls_id
                for tls_id, override in manual_overrides.items()
                if current_time >= override["end_time"]
            ]

            for tls_id in expired:
                manual_overrides.pop(tls_id, None)

            update_status_snapshot()

            time.sleep(STEP_DELAY)

        with state_lock:

            simulation_status = "stopped"
            simulation_message = "SUMO simulation stopped"

    except Exception as error:

        last_error = str(error)

        with state_lock:

            simulation_status = "error"
            simulation_message = f"SUMO error: {error}"

    finally:

        simulation_ready.clear()

        # Notify pending commands.

        while True:

            try:
                command = command_queue.get_nowait()

            except queue.Empty:
                break

            command["result"] = (
                False,
                "Simulation is no longer running"
            )

            command["event"].set()
            command_queue.task_done()

        # Close SUMO.

        if sumo_started:

            try:
                traci.close()

            except Exception:
                pass

        with state_lock:

            if simulation_status != "error":

                simulation_status = "stopped"
                simulation_message = "SUMO simulation stopped"

            status_snapshot["status"] = simulation_status
            status_snapshot["message"] = simulation_message
            status_snapshot["simulation_time"] = simulation_time
            status_snapshot["last_error"] = last_error


# ==================================================
# START SIMULATION
# ==================================================

def start_simulation():

    global simulation_thread
    global simulation_status
    global simulation_message
    global simulation_time
    global status_snapshot
    global pending_alert
    global alert_counter
    global active_trip

    if (
        simulation_thread is not None
        and simulation_thread.is_alive()
    ):
        return False, "Simulation is already running"

    if active_trip and active_trip.get("status") == "in_progress":
        active_trip["status"] = "interrupted"
        active_trip["message"] = "SUMO restarted before the trip finished"

    stop_event.clear()
    pause_event.clear()
    simulation_ready.clear()

    simulation_time = 0
    pending_alert = None
    alert_counter = 0

    with state_lock:

        simulation_status = "starting"
        simulation_message = "SUMO simulation starting"

        status_snapshot = {
            "status": "starting",
            "message": "SUMO simulation starting",
            "simulation_time": 0,
            "ambulance_active": False,
            "total_vehicles": 0,
            "signals": {},
            "manual_overrides": {},
            "pending_alert": None,
            "last_error": None,
            "active_trip": active_trip.copy() if active_trip is not None else None
        }

    # Clear old commands.

    while True:

        try:
            command_queue.get_nowait()
            command_queue.task_done()

        except queue.Empty:
            break

    simulation_thread = threading.Thread(
        target=run_simulation,
        daemon=True
    )

    simulation_thread.start()

    return True, "SUMO simulation starting"


# ==================================================
# STOP SIMULATION
# ==================================================

def stop_simulation():

    if (
        simulation_thread is None
        or not simulation_thread.is_alive()
    ):
        return False, "Simulation is not running"

    stop_event.set()
    pause_event.clear()

    simulation_thread.join(timeout=10)

    if simulation_thread.is_alive():
        return False, "Simulation is still stopping"

    return True, "SUMO simulation stopped"


# ==================================================
# PAUSE SIMULATION
# ==================================================

def pause_simulation():

    global simulation_status
    global simulation_message

    if not simulation_ready.is_set():
        return False, "Simulation is not running"

    pause_event.set()

    with state_lock:

        simulation_status = "paused"
        simulation_message = "SUMO simulation paused"

        status_snapshot["status"] = "paused"
        status_snapshot["message"] = simulation_message

    return True, "SUMO simulation paused"


# ==================================================
# RESUME SIMULATION
# ==================================================

def resume_simulation():

    global simulation_status
    global simulation_message

    if not simulation_ready.is_set():
        return False, "Simulation is not running"

    pause_event.clear()

    with state_lock:

        simulation_status = "running"
        simulation_message = "SUMO simulation is running"

        status_snapshot["status"] = "running"
        status_snapshot["message"] = simulation_message

    return True, "SUMO simulation resumed"


# ==================================================
# MANUAL SIGNAL CONTROL
# ==================================================

def request_signal_phase(tls_id, phase_index):

    if tls_id not in TRAFFIC_LIGHTS:
        return False, "Invalid traffic light ID"

    if (
        not isinstance(phase_index, int)
        or isinstance(phase_index, bool)
        or phase_index < 0
        or phase_index >= TRAFFIC_LIGHT_PHASE_COUNTS[tls_id]
    ):
        return False, (
            f"Invalid phase for {TRAFFIC_LIGHTS[tls_id]}. "
            f"Allowed phases: 0 to "
            f"{TRAFFIC_LIGHT_PHASE_COUNTS[tls_id] - 1}"
        )

    if not simulation_ready.wait(START_TIMEOUT):
        return False, "Simulation is not ready"

    with state_lock:
        current_status = simulation_status

    if current_status not in ("running", "paused"):
        return False, (
            "Start the simulation before changing signals"
        )

    command = {
        "tls_id": tls_id,
        "phase_index": phase_index,
        "event": threading.Event(),
        "result": None
    }

    command_queue.put(command)

    if not command["event"].wait(COMMAND_TIMEOUT):
        return False, "Signal command timed out"

    return command["result"]


def request_priority_decision(action, alert_id):
    if action not in ("approve", "deny"):
        return False, "Action must be approve or deny"
    if not simulation_ready.is_set():
        return False, "Simulation is not running"
    command = {
        "type": "decision", "action": action, "alert_id": alert_id,
        "event": threading.Event(), "result": None
    }
    command_queue.put(command)
    if not command["event"].wait(COMMAND_TIMEOUT):
        return False, "Decision command timed out"
    return command["result"]


def dispatch_ambulance(trip):
    # Open SUMO automatically when the driver presses Start Trip.
    if simulation_thread is None or not simulation_thread.is_alive():
        started, start_message = start_simulation()
        if not started:
            return False, start_message
        waited = 0.0
        while waited < 90 and not simulation_ready.is_set():
            if not simulation_thread.is_alive():
                return False, f"SUMO failed to start: {last_error}"
            time.sleep(0.5)
            waited += 0.5
        if not simulation_ready.is_set():
            return False, "SUMO did not start within 90 seconds"
    elif not simulation_ready.wait(START_TIMEOUT):
        return False, "SUMO simulation is not ready"
    with state_lock:
        current_status = simulation_status
    if current_status != "running":
        return False, "SUMO must be running and not paused before starting a trip"
    with trip_lock:
        if active_trip and active_trip.get("status") == "in_progress":
            return False, "Another ambulance trip is already in progress"

    safe_id = re.sub(r"[^A-Za-z0-9_]", "_", trip["request_id"])[:32]
    command = {
        "type": "dispatch", "trip": trip, "route_id": f"resqroute_{safe_id}",
        "event": threading.Event(), "result": None
    }
    command_queue.put(command)
    if not command["event"].wait(COMMAND_TIMEOUT):
        return False, "SUMO dispatch command timed out"
    return command["result"]


def get_trip_status(request_id=None):
    with state_lock:
        trip = status_snapshot.get("active_trip")
        if trip is None and active_trip is not None:
            trip = active_trip.copy()
        if not trip or (request_id and trip.get("request_id") != request_id):
            return None
        return trip.copy()


# ==================================================
# GET SIMULATION STATUS
# Flask reads cached snapshot only.
# No direct TraCI calls here.
# ==================================================

def get_status():

    with state_lock:

        return {
            "status": status_snapshot["status"],
            "message": status_snapshot["message"],
            "simulation_time": status_snapshot["simulation_time"],
            "ambulance_active": status_snapshot["ambulance_active"],
            "total_vehicles": status_snapshot["total_vehicles"],

            "signals": {
                key: value.copy()
                for key, value in status_snapshot["signals"].items()
            },

            "manual_overrides": {
                key: value.copy()
                for key, value in status_snapshot["manual_overrides"].items()
            },

            "pending_alert": (
                status_snapshot["pending_alert"].copy()
                if status_snapshot["pending_alert"] is not None
                else None
            ),

            "last_error": status_snapshot["last_error"],
            "active_trip": (status_snapshot.get("active_trip") or {}).copy() if status_snapshot.get("active_trip") else None
        }
