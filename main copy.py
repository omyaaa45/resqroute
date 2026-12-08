
import traci

# ================= CONFIGURATION =================

SUMO_BINARY = r"C:\Program Files (x86)\SUMO\bin\sumo.exe"
CONFIG_FILE = "resqroute.sumocfg"

TLS_ID = "B1"
AMBULANCE_ID = "ambulance0"
AMBULANCE_EDGE = "B2B1"

RANDOM_SEED = "42"
SIMULATION_END = 1200

DETECTION_DISTANCE = 150
GREEN_DURATION = 60

# Lane clearance settings
CLEARANCE_DISTANCE = 35
MIN_SPEED = 0.1

# ================= START SUMO =================

sumo_cmd = [
    SUMO_BINARY,
    "-c", CONFIG_FILE,
    "--seed", RANDOM_SEED,
    "--end", str(SIMULATION_END),
    "--no-warnings",
]

traci.start(sumo_cmd)

# ================= VARIABLES =================

simulation_time = 0

ambulance_departure = None
ambulance_arrival = None

emergency_detected = False
priority_active = False

junction_entry = None
junction_exit = None

ambulance_stopped_time = 0

stopped_time_by_edge = {}
edge_entry_times = {}
edge_exit_times = {}

previous_edge = None
green_extensions = 0

vehicles_requested_clearance = set()

# ================= SIMULATION LOOP =================

print("\nRESQROUTE EMERGENCY LANE CLEARANCE STARTED\n")

while traci.simulation.getMinExpectedNumber() > 0:

    traci.simulationStep()
    simulation_time = traci.simulation.getTime()

    vehicles = traci.vehicle.getIDList()

    if AMBULANCE_ID not in vehicles:
        continue

    road_id = traci.vehicle.getRoadID(AMBULANCE_ID)
    lane_id = traci.vehicle.getLaneID(AMBULANCE_ID)
    lane_position = traci.vehicle.getLanePosition(AMBULANCE_ID)
    speed = traci.vehicle.getSpeed(AMBULANCE_ID)

    # ================= DEPARTURE =================

    if ambulance_departure is None:
        ambulance_departure = simulation_time
        print(f"Ambulance entered at: {simulation_time}")

    # ================= EDGE TRACKING =================

    if road_id != previous_edge:

        if previous_edge is not None:

            edge_exit_times[previous_edge] = simulation_time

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

        print(f"\nEntered edge: {road_id} at {simulation_time:.1f} s")

    # ================= STOPPED TIME =================

    if speed < MIN_SPEED:

        ambulance_stopped_time += 1

        stopped_time_by_edge[road_id] = (
            stopped_time_by_edge.get(road_id, 0) + 1
        )

    # ================= EMERGENCY DETECTION =================

    if road_id == AMBULANCE_EDGE and not emergency_detected:

        distance = traci.vehicle.getDistance(AMBULANCE_ID)

        if distance >= 0:

            emergency_detected = True
            priority_active = True

            print("\nEMERGENCY DETECTED!")
            print(f"Time: {simulation_time}")
            print(f"Distance: {distance:.1f} m")

            current_phase = traci.trafficlight.getPhase(TLS_ID)

            if current_phase != 0:

                traci.trafficlight.setPhase(TLS_ID, 1)
                traci.trafficlight.setPhaseDuration(TLS_ID, 3)

                for _ in range(3):
                    traci.simulationStep()

            traci.trafficlight.setPhase(TLS_ID, 0)
            traci.trafficlight.setPhaseDuration(
                TLS_ID, GREEN_DURATION
            )

            print("EMERGENCY GREEN CORRIDOR ACTIVATED")

    # ================= EMERGENCY LANE CLEARANCE =================

    if priority_active and road_id == AMBULANCE_EDGE:

        ambulance_lane = traci.vehicle.getLaneID(AMBULANCE_ID)
        ambulance_position = traci.vehicle.getLanePosition(
            AMBULANCE_ID
        )

        lane_vehicle_ids = traci.lane.getLastStepVehicleIDs(
            ambulance_lane
        )

        for vehicle_id in lane_vehicle_ids:

            if vehicle_id == AMBULANCE_ID:
                continue

            if vehicle_id in vehicles_requested_clearance:
                continue

            vehicle_position = traci.vehicle.getLanePosition(
                vehicle_id
            )

            distance_ahead = (
                vehicle_position - ambulance_position
            )

            # Vehicles ahead of ambulance in clearance zone
            if 0 < distance_ahead <= CLEARANCE_DISTANCE:

                try:

                    vehicle_speed = traci.vehicle.getSpeed(
                        vehicle_id
                    )

                    if vehicle_speed < 5:

                        current_lane_index = (
                            traci.vehicle.getLaneIndex(vehicle_id)
                        )

                        lane_count = traci.edge.getLaneNumber(
                            road_id
                        )

                        # Move vehicle to adjacent lane if possible
                        if current_lane_index < lane_count - 1:

                            traci.vehicle.changeLane(
                                vehicle_id,
                                current_lane_index + 1,
                                5
                            )

                            vehicles_requested_clearance.add(
                                vehicle_id
                            )

                            print(
                                f"LANE CLEARANCE: {vehicle_id} "
                                f"moved from lane "
                                f"{current_lane_index} to "
                                f"{current_lane_index + 1}"
                            )

                except traci.exceptions.TraCIException:
                    pass

        # ================= GREEN EXTENSION =================

        if (
            traci.trafficlight.getPhase(TLS_ID) == 0
            and traci.trafficlight.getNextSwitch(TLS_ID)
            - simulation_time < 10
        ):

            traci.trafficlight.setPhaseDuration(
                TLS_ID, GREEN_DURATION
            )

            green_extensions += 1

            print(f"Green extended at {simulation_time:.0f} s")

    # ================= JUNCTION TRACKING =================

    if road_id.startswith(":"):

        if junction_entry is None:
            junction_entry = simulation_time
            print(f"Junction entry: {simulation_time}")

    elif junction_entry is not None and junction_exit is None:

        if road_id != AMBULANCE_EDGE:
            junction_exit = simulation_time
            print(f"Junction exit: {simulation_time}")

    # ================= DESTINATION =================

    if road_id == "A0A1":

        route = traci.vehicle.getRoute(AMBULANCE_ID)

        if (
            traci.vehicle.getRouteIndex(AMBULANCE_ID)
            == len(route) - 1
            and lane_position
            >= traci.lane.getLength(lane_id) - 5
        ):

            ambulance_arrival = simulation_time

            print("\nAMBULANCE REACHED DESTINATION!")
            break

# ================= FINAL EDGE =================

if previous_edge is not None:
    edge_exit_times[previous_edge] = simulation_time

# ================= RESULTS =================

print("\n" + "=" * 50)
print("       RESQROUTE SIMULATION RESULTS")
print("=" * 50)

if ambulance_departure is not None:
    print(f"Departure: {ambulance_departure} s")

if ambulance_arrival is not None:

    travel_time = ambulance_arrival - ambulance_departure

    print(f"Arrival: {ambulance_arrival} s")
    print(f"Travel time: {travel_time:.1f} s")

print(
    f"Ambulance stopped time: "
    f"{ambulance_stopped_time} s"
)

if junction_entry is not None and junction_exit is not None:

    print(f"Junction entry: {junction_entry}")
    print(f"Junction exit: {junction_exit}")

    print(
        f"Junction crossing: "
        f"{junction_exit - junction_entry:.1f} s"
    )

print(f"Green extensions: {green_extensions}")
print(
    f"Vehicles requesting lane clearance: "
    f"{len(vehicles_requested_clearance)}"
)

# ================= EDGE ANALYSIS =================

print("\n" + "=" * 50)
print("       EDGE-WISE AMBULANCE ANALYSIS")
print("=" * 50)

for edge, entry_time in edge_entry_times.items():

    exit_time = edge_exit_times.get(
        edge, simulation_time
    )

    total_time = exit_time - entry_time

    stopped_time = stopped_time_by_edge.get(
        edge, 0
    )

    moving_time = max(
        0, total_time - stopped_time
    )

    print(f"\nEdge: {edge}")
    print(f"  Total time: {total_time:.1f} s")
    print(f"  Stopped time: {stopped_time} s")
    print(f"  Moving time: {moving_time:.1f} s")

print("\nSimulation completed.")

traci.close()
