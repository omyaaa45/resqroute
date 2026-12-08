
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

SIMULATION_END_TIME = 900
STEP_DELAY = 0.5

MANUAL_PHASE_HOLD_SECONDS = 25

START_TIMEOUT = 15
COMMAND_TIMEOUT = 10

AMBULANCE_ID = "belgaum_ambulance_3j"
AMBULANCE_ALERT_DISTANCE = 150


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
        "active_trip": active_trip.copy() if active_trip is not None else None
    }

    with state_lock:
        status_snapshot = new_snapshot


# ==================================================
# PROCESS SIGNAL COMMANDS
# SUMO THREAD ONLY
# ==================================================

def _process_dispatch_command(command):
    global active_trip
    trip = command["trip"]

    if active_trip and active_trip.get("status") == "in_progress":
        raise RuntimeError("Another ambulance trip is already in progress")
    if AMBULANCE_ID in traci.vehicle.getIDList():
        raise RuntimeError(f"Ambulance {AMBULANCE_ID} already exists in SUMO")

    edges = trip["edges"]
    known_edges = set(traci.edge.getIDList())
    missing = [edge for edge in edges if edge not in known_edges]
    if missing:
        raise ValueError(f"Unknown SUMO route edges: {missing}")

    start_edge, end_edge = trip["start_edge"], trip["end_edge"]
    start_pos, end_pos = float(trip["start_offset_m"]), float(trip["end_offset_m"])
    start_len, end_len = traci.edge.getLength(start_edge), traci.edge.getLength(end_edge)
    if not 0 <= start_pos < start_len:
        raise ValueError(f"Pickup offset {start_pos} outside edge {start_edge} length {start_len}")
    if not 0 <= end_pos < end_len:
        raise ValueError(f"Destination offset {end_pos} outside edge {end_edge} length {end_len}")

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


def monitor_ambulance_trip():
    global active_trip
    if not active_trip or active_trip.get("status") != "in_progress":
        return
    if AMBULANCE_ID not in traci.vehicle.getIDList():
        return
    target_distance = active_trip.get("distance_m")
    travelled_distance = traci.vehicle.getDistance(AMBULANCE_ID)

    # Route JSON stores the generated route length. Use travelled distance
    # so same-edge routes with different offsets do not complete immediately.
    if target_distance is not None and travelled_distance >= float(target_distance):
        traci.vehicle.remove(AMBULANCE_ID)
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

    if (
        simulation_thread is not None
        and simulation_thread.is_alive()
    ):
        return False, "Simulation is already running"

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


def dispatch_ambulance(trip):
    if not simulation_ready.wait(START_TIMEOUT):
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
