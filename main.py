
import traci
import xml.etree.ElementTree as ET

# =====================================================
# RESQROUTE CONFIGURATION
# =====================================================

SUMO_BINARY = r"C:\Program Files (x86)\SUMO\bin\sumo.exe"

CONFIG_FILE = "resqroute.sumocfg"
NETWORK_FILE = "network_tls.net.xml"

TLS_ID = "B1"
AMBULANCE_ID = "ambulance0"

AMBULANCE_EDGES = ["B2B1", "B1B0"]
DESTINATION_EDGE = "A0A1"

RANDOM_SEED = "42"
SIMULATION_END = 1200

DETECTION_DISTANCE = 150

YELLOW_DURATION = 3
ALL_RED_DURATION = 1

CLEARANCE_DISTANCE = 150
MIN_SPEED = 0.1
CLEARANCE_SPEED_LIMIT = 5
LANE_CHANGE_DURATION = 10

LOG_INTERVAL = 10

# =====================================================
# LOAD B1 CONFLICT MATRIX
# =====================================================

def load_conflict_matrix():

    root = ET.parse(NETWORK_FILE).getroot()

    junction = root.find("./junction[@id='B1']")

    if junction is None:
        raise Exception("B1 junction not found")

    requests = sorted(
        junction.findall("request"),
        key=lambda x: int(x.get("index"))
    )

    n = len(requests)

    matrix = []

    for request in requests:

        foes = request.get("foes")

        if len(foes) != n:
            raise Exception("Invalid conflict matrix")

        row = [
            int(foes[-1 - j])
            for j in range(n)
        ]

        matrix.append(row)

    if not all(
        matrix[i][j] == matrix[j][i]
        for i in range(n)
        for j in range(n)
    ):
        raise Exception("Conflict matrix is not symmetric")

    return matrix, root


# =====================================================
# IDENTIFY AMBULANCE SIGNAL INDEX
# =====================================================

def get_ambulance_signal_index(
    ambulance_lane,
    next_edge
):

    controlled_links = (
        traci.trafficlight.getControlledLinks(TLS_ID)
    )

    for signal_index, link_group in enumerate(
        controlled_links
    ):

        for connection in link_group:

            incoming_lane = connection[0]
            outgoing_lane = connection[1]

            if incoming_lane != ambulance_lane:
                continue

            outgoing_edge = traci.lane.getEdgeID(
                outgoing_lane
            )

            if outgoing_edge == next_edge:
                return signal_index

    return None


# =====================================================
# TRAFFIC SIGNAL PRIORITY CONTROLLER
# =====================================================

class EmergencySignalController:

    def __init__(self, matrix, network_root):

        self.matrix = matrix
        self.n = len(matrix)

        self.stage = "NORMAL"

        self.signal_index = None
        self.conflicting_signals = []

        self.original_program = None
        self.resume_phase = None
        self.resume_duration = 42

        self.stage_start_time = 0

        self.priority_activations = 0

        # Verify the actual signal count
        links = traci.trafficlight.getControlledLinks(
            TLS_ID
        )

        if len(links) != self.n:
            raise Exception(
                f"Signal count {len(links)} "
                f"does not match matrix size {self.n}"
            )

        # B1 request indices and link indices
        # are treated as corresponding indices.
        # This mapping should be verified against
        # the internal-lane continuation mapping.

        logic = next(
            (
                x for x in network_root.findall("tlLogic")
                if x.get("id") == TLS_ID
            ),
            None
        )

        self.program_durations = {}

        if logic is not None:

            self.original_logic = logic

            for i, phase in enumerate(
                logic.findall("phase")
            ):

                self.program_durations[i] = float(
                    phase.get("duration")
                )

    def start_priority(
        self,
        signal_index,
        simulation_time
    ):

        if self.stage != "NORMAL":
            return

        if not 0 <= signal_index < self.n:
            raise Exception("Invalid ambulance signal index")

        self.signal_index = signal_index

        self.conflicting_signals = [
            j for j in range(self.n)
            if self.matrix[signal_index][j] == 1
        ]

        current_phase = traci.trafficlight.getPhase(
            TLS_ID
        )

        self.original_program = (
            traci.trafficlight.getProgram(TLS_ID)
        )

        # Resume the corresponding normal green phase
        self.resume_phase = (
            0 if current_phase in (0, 1) else 2
        )

        self.resume_duration = (
            self.program_durations.get(
                self.resume_phase, 42
            )
        )

        current_state = (
            traci.trafficlight.getRedYellowGreenState(
                TLS_ID
            )
        )

        # Convert active green signals to yellow
        yellow_state = "".join(
            "y" if char in ("G", "g", "y", "Y")
            else "r"
            for char in current_state
        )

        traci.trafficlight.setRedYellowGreenState(
            TLS_ID,
            yellow_state
        )

        self.stage = "PRIORITY_YELLOW"

        self.stage_start_time = simulation_time

        self.priority_activations += 1

        print("\n========== EMERGENCY PRIORITY ==========")

        print("Ambulance signal index:", signal_index)

        print(
            "Conflicting signal indices:",
            self.conflicting_signals
        )

        print("Original TLS program:", self.original_program)

        print("Yellow clearance started")

    def update(self, simulation_time):

        elapsed = (
            simulation_time - self.stage_start_time
        )

        # ---------------------------------------------
        # STEP 1: YELLOW CLEARANCE
        # ---------------------------------------------

        if (
            self.stage == "PRIORITY_YELLOW"
            and elapsed >= YELLOW_DURATION
        ):

            traci.trafficlight.setRedYellowGreenState(
                TLS_ID,
                "r" * self.n
            )

            self.stage = "PRIORITY_ALL_RED"

            self.stage_start_time = simulation_time

            print("All-red clearance started")

        # ---------------------------------------------
        # STEP 2: ALL RED BEFORE AMBULANCE GREEN
        # ---------------------------------------------

        elif (
            self.stage == "PRIORITY_ALL_RED"
            and elapsed >= ALL_RED_DURATION
        ):

            state = ["r"] * self.n

            state[self.signal_index] = "G"

            # Verify every conflicting signal is red
            for index in self.conflicting_signals:

                if state[index] != "r":
                    raise Exception(
                        "Conflicting signal is not red"
                    )

            traci.trafficlight.setRedYellowGreenState(
                TLS_ID,
                "".join(state)
            )

            self.stage = "AMBULANCE_GREEN"

            print(
                "\nAMBULANCE GREEN ACTIVATED:",
                self.signal_index
            )

            print("All other movements are RED")

        # ---------------------------------------------
        # STEP 3: AMBULANCE HAS PASSED THE JUNCTION
        # ---------------------------------------------

        elif (
            self.stage == "RETURN_YELLOW"
            and elapsed >= YELLOW_DURATION
        ):

            traci.trafficlight.setRedYellowGreenState(
                TLS_ID,
                "r" * self.n
            )

            self.stage = "RETURN_ALL_RED"

            self.stage_start_time = simulation_time

            print("Return all-red clearance started")

        # ---------------------------------------------
        # STEP 4: RESTORE NORMAL SIGNAL PROGRAM
        # ---------------------------------------------

        elif (
            self.stage == "RETURN_ALL_RED"
            and elapsed >= ALL_RED_DURATION
        ):

            traci.trafficlight.setProgram(
                TLS_ID,
                self.original_program
            )

            traci.trafficlight.setPhase(
                TLS_ID,
                self.resume_phase
            )

            traci.trafficlight.setPhaseDuration(
                TLS_ID,
                self.resume_duration
            )

            self.stage = "NORMAL"

            print("\nNORMAL TRAFFIC SIGNAL RESTORED")

            print(
                "Restored phase:",
                self.resume_phase
            )

            self.signal_index = None

    def ambulance_passed(self, simulation_time):

        if self.stage != "AMBULANCE_GREEN":
            return

        # Start yellow clearance for ambulance movement
        state = ["r"] * self.n

        state[self.signal_index] = "y"

        traci.trafficlight.setRedYellowGreenState(
            TLS_ID,
            "".join(state)
        )

        self.stage = "RETURN_YELLOW"

        self.stage_start_time = simulation_time

        print("\nAMBULANCE PASSED B1")

        print("Starting signal restoration")


# =====================================================
# START SUMO
# =====================================================

sumo_cmd = [
    SUMO_BINARY,
    "-c", CONFIG_FILE,
    "--seed", RANDOM_SEED,
    "--end", str(SIMULATION_END),
    "--no-warnings"
]

matrix, network_root = load_conflict_matrix()

print("\nB1 CONFLICT MATRIX LOADED")
print("Total movements:", len(matrix))

traci.start(sumo_cmd)

controller = EmergencySignalController(
    matrix,
    network_root
)

# =====================================================
# SIMULATION VARIABLES
# =====================================================

simulation_time = 0
previous_simulation_time = 0

ambulance_departure = None
ambulance_arrival = None

emergency_detected = False

ambulance_stopped_time = 0
stopped_time_by_edge = {}

edge_entry_times = {}
edge_exit_times = {}

previous_edge = None

junction_entry = None
junction_exit = None

stop_start_time = None
current_stop_edge = None

stop_events = []

vehicles_requested_clearance = set()

last_log_time = -LOG_INTERVAL

# =====================================================
# SIMULATION LOOP
# =====================================================

print("\nRESQROUTE CONFLICT-BASED CONTROL STARTED\n")

try:

    while traci.simulation.getMinExpectedNumber() > 0:

        traci.simulationStep()

        simulation_time = traci.simulation.getTime()

        step_delta = (
            simulation_time - previous_simulation_time
        )

        previous_simulation_time = simulation_time

        vehicles = traci.vehicle.getIDList()

        # Update signal controller even when ambulance
        # is temporarily not present in vehicle list.

        controller.update(simulation_time)

        if AMBULANCE_ID not in vehicles:
            continue

        road_id = traci.vehicle.getRoadID(
            AMBULANCE_ID
        )

        lane_id = traci.vehicle.getLaneID(
            AMBULANCE_ID
        )

        lane_position = traci.vehicle.getLanePosition(
            AMBULANCE_ID
        )

        speed = traci.vehicle.getSpeed(
            AMBULANCE_ID
        )

        # =================================================
        # AMBULANCE DEPARTURE
        # =================================================

        if ambulance_departure is None:

            ambulance_departure = simulation_time

            print(
                "\nAmbulance departed at:",
                simulation_time
            )

        # =================================================
        # EDGE TRACKING
        # =================================================

        if road_id != previous_edge:

            if previous_edge is not None:

                edge_exit_times[previous_edge] = (
                    simulation_time
                )

                duration = (
                    edge_exit_times[previous_edge]
                    - edge_entry_times[previous_edge]
                )

                print(
                    f"Exited edge: {previous_edge} "
                    f"| Duration: {duration:.1f} s"
                )

            edge_entry_times[road_id] = simulation_time

            previous_edge = road_id

            print(
                f"\nEntered edge: {road_id} "
                f"at {simulation_time:.1f} s"
            )

        # =================================================
        # STOPPED TIME ANALYSIS
        # =================================================

        if speed < MIN_SPEED:

            ambulance_stopped_time += step_delta

            stopped_time_by_edge[road_id] = (
                stopped_time_by_edge.get(road_id, 0)
                + step_delta
            )

            if stop_start_time is None:

                stop_start_time = simulation_time

                current_stop_edge = road_id

                print("\nAMBULANCE STOPPED!")

                print("Road:", road_id)
                print("Lane:", lane_id)

                print(
                    "Position:",
                    f"{lane_position:.1f} m"
                )

            if (
                simulation_time - last_log_time
                >= LOG_INTERVAL
            ):

                print("\n--- AMBULANCE STATUS ---")

                print("Time:", simulation_time)
                print("Road:", road_id)
                print("Lane:", lane_id)

                print("Speed:", speed)

                print(
                    "Stopped duration:",
                    simulation_time - stop_start_time
                )

                last_log_time = simulation_time

        else:

            if stop_start_time is not None:

                stop_duration = (
                    simulation_time - stop_start_time
                )

                stop_events.append({
                    "edge": current_stop_edge,
                    "start": stop_start_time,
                    "end": simulation_time,
                    "duration": stop_duration
                })

                print("\nAMBULANCE MOVING AGAIN!")

                print(
                    "Previous stop location:",
                    current_stop_edge
                )

                print(
                    "Stop duration:",
                    stop_duration
                )

                stop_start_time = None
                current_stop_edge = None

                last_log_time = simulation_time

        # =================================================
        # EMERGENCY DETECTION
        # =================================================

        if (
            not emergency_detected
            and road_id == AMBULANCE_EDGES[0]
        ):

            lane_length = traci.lane.getLength(
                lane_id
            )

            distance_to_junction = (
                lane_length - lane_position
            )

            if distance_to_junction <= DETECTION_DISTANCE:

                route = traci.vehicle.getRoute(
                    AMBULANCE_ID
                )

                route_index = traci.vehicle.getRouteIndex(
                    AMBULANCE_ID
                )

                if route_index + 1 >= len(route):

                    raise Exception(
                        "Ambulance has no next route edge"
                    )

                next_edge = route[route_index + 1]

                signal_index = get_ambulance_signal_index(
                    lane_id,
                    next_edge
                )

                if signal_index is None:

                    raise Exception(
                        "Could not identify ambulance signal index"
                    )

                emergency_detected = True

                print("\nEMERGENCY DETECTED!")

                print("Incoming edge:", road_id)
                print("Outgoing edge:", next_edge)
                print("Ambulance lane:", lane_id)

                print(
                    "Distance to junction:",
                    distance_to_junction
                )

                controller.start_priority(
                    signal_index,
                    simulation_time
                )

        # =================================================
        # AMBULANCE PASSES B1
        # =================================================

        if (
            controller.stage == "AMBULANCE_GREEN"
            and road_id == AMBULANCE_EDGES[1]
        ):

            if junction_exit is None:

                junction_exit = simulation_time

            controller.ambulance_passed(
                simulation_time
            )

        # =================================================
        # LANE CLEARANCE
        # =================================================

        if (
            emergency_detected
            and road_id in AMBULANCE_EDGES
        ):

            ambulance_position = lane_position

           
            # =================================================
            # IMPROVED AMBULANCE LANE CLEARANCE
            # =================================================
            
            lane_count = traci.edge.getLaneNumber(road_id)
            
            # Get ambulance's current lane
            ambulance_lane_id = traci.vehicle.getLaneID(
                AMBULANCE_ID
            )
            
            ambulance_lane_index = traci.vehicle.getLaneIndex(
                AMBULANCE_ID
            )
            
            # Check only vehicles on the ambulance's lane
            try:
                lane_vehicle_ids = traci.lane.getLastStepVehicleIDs(
                    ambulance_lane_id
                )
            except traci.exceptions.TraCIException:
                lane_vehicle_ids = []
            
            for vehicle_id in lane_vehicle_ids:
            
                if vehicle_id == AMBULANCE_ID:
                    continue
            
                try:
                    vehicle_position = traci.vehicle.getLanePosition(
                        vehicle_id
                    )
            
                    vehicle_lane_index = traci.vehicle.getLaneIndex(
                        vehicle_id
                    )
            
                    # Distance ahead on the SAME lane
                    distance_ahead = (
                        vehicle_position - ambulance_position
                    )
            
                    # Only consider vehicles ahead of ambulance
                    if (
                        0 < distance_ahead <= CLEARANCE_DISTANCE
                        and vehicle_lane_index == ambulance_lane_index
                    ):
            
                        vehicle_speed = traci.vehicle.getSpeed(
                            vehicle_id
                        )
            
                        if vehicle_speed < CLEARANCE_SPEED_LIMIT:
            
                            # Try the adjacent lane
                            new_lane = vehicle_lane_index + 1
            
                            if new_lane < lane_count:
            
                                traci.vehicle.changeLane(
                                    vehicle_id,
                                    new_lane,
                                    LANE_CHANGE_DURATION
                                )
            
                                if vehicle_id not in vehicles_requested_clearance:
            
                                    vehicles_requested_clearance.add(
                                        vehicle_id
                                    )
            
                                    print(
                                        "LANE CHANGE REQUESTED:",
                                        vehicle_id,
                                        "| From lane:",
                                        vehicle_lane_index,
                                        "| To lane:",
                                        new_lane,
                                        "| Distance:",
                                        round(distance_ahead, 2)
                                    )
            
                except traci.exceptions.TraCIException:
                    continue
            
        # =================================================
        # JUNCTION TRACKING
        # =================================================

        if road_id.startswith(":"):

            if junction_entry is None:

                junction_entry = simulation_time

                print(
                    "Junction entry:",
                    simulation_time
                )

        if (
            road_id == AMBULANCE_EDGES[1]
            and junction_exit is None
        ):

            junction_exit = simulation_time

            print(
                "Junction exit:",
                simulation_time
            )

        # =================================================
        # DESTINATION DETECTION
        # =================================================

        if road_id == DESTINATION_EDGE:

            route = traci.vehicle.getRoute(
                AMBULANCE_ID
            )

            route_index = traci.vehicle.getRouteIndex(
                AMBULANCE_ID
            )

            if route_index == len(route) - 1:

                ambulance_arrival = simulation_time

                print("\nAMBULANCE REACHED DESTINATION!")

                break

# =====================================================
# ERROR HANDLING
# =====================================================

except traci.exceptions.TraCIException as error:

    print("\nTraCI ERROR:", error)

except Exception as error:

    print("\nRESQROUTE ERROR:", error)

    raise

# =====================================================
# FINAL RESULTS
# =====================================================

finally:

    if stop_start_time is not None:

        stop_events.append({
            "edge": current_stop_edge,
            "start": stop_start_time,
            "end": simulation_time,
            "duration": simulation_time - stop_start_time
        })

    if previous_edge is not None:

        edge_exit_times[previous_edge] = simulation_time

    print("\n" + "=" * 55)

    print("       RESQROUTE SIMULATION RESULTS")

    print("=" * 55)

    if ambulance_departure is not None:

        print("Departure:", ambulance_departure)

    if ambulance_arrival is not None:

        travel_time = (
            ambulance_arrival - ambulance_departure
        )

        print("Arrival:", ambulance_arrival)

        print("Travel time:", travel_time, "seconds")

    else:

        print(
            "WARNING: Ambulance arrival not detected"
        )

    print(
        "Ambulance stopped time:",
        round(ambulance_stopped_time, 2),
        "seconds"
    )

    if (
        junction_entry is not None
        and junction_exit is not None
    ):

        print("Junction entry:", junction_entry)
        print("Junction exit:", junction_exit)

        print(
            "Junction crossing time:",
            junction_exit - junction_entry
        )

    print(
        "Emergency priority activations:",
        controller.priority_activations
    )

    print(
        "Vehicles requesting lane clearance:",
        len(vehicles_requested_clearance)
    )

    # =================================================
    # EDGE ANALYSIS
    # =================================================

    print("\n" + "=" * 55)

    print("       EDGE-WISE AMBULANCE ANALYSIS")

    print("=" * 55)

    for edge, entry_time in edge_entry_times.items():

        exit_time = edge_exit_times.get(
            edge,
            simulation_time
        )

        total_time = exit_time - entry_time

        stopped_time = stopped_time_by_edge.get(
            edge,
            0
        )

        moving_time = max(
            0,
            total_time - stopped_time
        )

        print("\nEdge:", edge)

        print("Total time:", round(total_time, 2))

        print("Stopped time:", round(stopped_time, 2))

        print("Moving time:", round(moving_time, 2))

    # =================================================
    # STOP EVENT ANALYSIS
    # =================================================

    print("\n" + "=" * 55)

    print("       AMBULANCE STOP EVENT ANALYSIS")

    print("=" * 55)

    if not stop_events:

        print("No stop events recorded.")

    else:

        for index, event in enumerate(
            stop_events,
            start=1
        ):

            print("\nStop event:", index)

            print("Road:", event["edge"])

            print("Start:", event["start"])

            print("End:", event["end"])

            print(
                "Duration:",
                event["duration"]
            )

    # =================================================
    # BOTTLENECK SUMMARY
    # =================================================

    print("\n" + "=" * 55)

    print("       BOTTLENECK SUMMARY")

    print("=" * 55)

    if stopped_time_by_edge:

        bottleneck_edge = max(
            stopped_time_by_edge,
            key=stopped_time_by_edge.get
        )

        print(
            "Major bottleneck road:",
            bottleneck_edge
        )

        print(
            "Stopped time:",
            stopped_time_by_edge[bottleneck_edge]
        )

        print("\nStopped time on each road:")

        for edge, stopped_time in sorted(
            stopped_time_by_edge.items(),
            key=lambda item: item[1],
            reverse=True
        ):

            print(edge, ":", stopped_time)

    print("\nRESQROUTE SIMULATION COMPLETED")

    traci.close()
