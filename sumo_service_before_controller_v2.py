
import os
import sys
import time
import threading
import queue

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

NETWORK_FILE = os.path.join(
    SIMULATION_DIR,
    "belgaum_tls_test.net.xml"
)

ROUTE_FILE = os.path.join(
    SIMULATION_DIR,
    "belgaum_mixed_seed44.rou.xml"
)


# ==================================================
# SIMULATION SETTINGS
# ==================================================

SIMULATION_END_TIME = 900
STEP_DELAY = 0.5
MANUAL_PHASE_HOLD_SECONDS = 25

START_TIMEOUT = 15
COMMAND_TIMEOUT = 10


# ==================================================
# TRAFFIC LIGHTS
# ==================================================

TRAFFIC_LIGHTS = {
    "1104507209": "JUNCTION 1",
    "2111901800": "JUNCTION 2",
    "2118915437": "JUNCTION 3"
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
    "last_error": None
}


def update_status_snapshot():

    global status_snapshot

    vehicle_ids = traci.vehicle.getIDList()

    signals = {}

    for tls_id, junction_name in TRAFFIC_LIGHTS.items():

        phase = traci.trafficlight.getPhase(tls_id)

        signal_state = (
            traci.trafficlight.getRedYellowGreenState(
                tls_id
            )
        )

        signals[tls_id] = {
            "name": junction_name,
            "phase": phase,
            "signal_state": signal_state
        }

    ambulance_active = (
        "belgaum_ambulance_3j" in vehicle_ids
    )

    new_snapshot = {
        "status": simulation_status,
        "message": simulation_message,
        "simulation_time": traci.simulation.getTime(),
        "ambulance_active": ambulance_active,
        "total_vehicles": len(vehicle_ids),
        "signals": signals,
        "manual_overrides": manual_overrides.copy(),
        "last_error": last_error
    }

    with state_lock:
        status_snapshot = new_snapshot


# ==================================================
# PROCESS SIGNAL COMMANDS
# SUMO THREAD ONLY
# ==================================================

def process_commands():

    global manual_overrides

    while True:

        try:
            command = command_queue.get_nowait()

        except queue.Empty:
            break

        try:

            tls_id = command["tls_id"]
            phase_index = command["phase_index"]

            if tls_id not in TRAFFIC_LIGHTS:
                raise ValueError("Invalid traffic light ID")

            programs = traci.trafficlight.getAllProgramLogics(
                tls_id
            )

            if not programs:
                raise ValueError("No traffic-light program found")

            phase_count = len(programs[0].phases)

            if phase_index < 0 or phase_index >= phase_count:
                raise ValueError("Invalid traffic-light phase")

            traci.trafficlight.setPhase(
                tls_id,
                phase_index
            )

            traci.trafficlight.setPhaseDuration(
                tls_id,
                MANUAL_PHASE_HOLD_SECONDS
            )

            actual_phase = traci.trafficlight.getPhase(
                tls_id
            )

            if actual_phase != phase_index:
                raise RuntimeError(
                    "Requested phase was not applied"
                )

            start_time = traci.simulation.getTime()

            end_time = (
                start_time + MANUAL_PHASE_HOLD_SECONDS
            )

            manual_overrides[tls_id] = {
                "phase": phase_index,
                "start_time": start_time,
                "end_time": end_time
            }

            command["result"] = (
                True,
                (
                    f"{TRAFFIC_LIGHTS[tls_id]}: "
                    f"Phase {phase_index} applied. "
                    f"Temporary override: "
                    f"{MANUAL_PHASE_HOLD_SECONDS} seconds."
                )
            )

        except Exception as error:

            command["result"] = (
                False,
                f"Signal command failed: {error}"
            )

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

    sumo_started = False

    try:

        if not os.path.exists(NETWORK_FILE):
            raise FileNotFoundError(
                f"Network file not found: {NETWORK_FILE}"
            )

        if not os.path.exists(ROUTE_FILE):
            raise FileNotFoundError(
                f"Route file not found: {ROUTE_FILE}"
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

        with state_lock:
            simulation_status = "running"
            simulation_message = "SUMO simulation is running"

        simulation_ready.set()

        # Initial status
        update_status_snapshot()

        while (
            not stop_event.is_set()
            and traci.simulation.getTime() < SIMULATION_END_TIME
        ):

            if pause_event.is_set():
                time.sleep(0.1)
                continue

            process_commands()

            traci.simulationStep()

            simulation_time = traci.simulation.getTime()

            current_time = simulation_time

            expired = [
                tls_id
                for tls_id, override in manual_overrides.items()
                if current_time >= override["end_time"]
            ]

            for tls_id in expired:
                manual_overrides.pop(tls_id, None)

            # Update cached status from SUMO thread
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

    if (
        simulation_thread is not None
        and simulation_thread.is_alive()
    ):
        return False, "Simulation is already running"

    stop_event.clear()
    pause_event.clear()
    simulation_ready.clear()

    simulation_time = 0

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
            "last_error": None
        }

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
        or phase_index > 3
    ):
        return False, "Phase index must be between 0 and 3"

    if not simulation_ready.wait(START_TIMEOUT):
        return False, "Simulation is not ready"

    with state_lock:
        current_status = simulation_status

    if current_status not in ("running", "paused"):
        return False, "Start the simulation before changing signals"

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
            "last_error": status_snapshot["last_error"]
        }
