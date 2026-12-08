
import os
import sys

SUMO_HOME = r"C:\Program Files (x86)\SUMO"
os.environ["SUMO_HOME"] = SUMO_HOME
sys.path.append(os.path.join(SUMO_HOME, "tools"))

import traci

SUMO_BINARY = os.path.join(SUMO_HOME, "bin", "sumo.exe")
CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "resqroute.sumocfg"
)

AMBULANCE_ID = "ambulance0"
MAX_SIMULATION_TIME = 1000
RANDOM_SEED = "42"

print("\n======================================")
print("       RESQROUTE BASELINE TEST")
print("       Emergency Priority OFF")
print("======================================")

traci.start([
    SUMO_BINARY,
    "-c", CONFIG_FILE,
    "--start",
    "--quit-on-end",
    "--no-warnings",
    "--end", str(MAX_SIMULATION_TIME),
    "--seed", RANDOM_SEED
])

start_time = None
arrival_time = None

total_waiting_time = 0
total_queue_length = 0
measurement_steps = 0
completed_vehicles = 0

while traci.simulation.getTime() < MAX_SIMULATION_TIME:

    traci.simulationStep()
    sim_time = traci.simulation.getTime()

    vehicle_ids = traci.vehicle.getIDList()

    for vehicle_id in vehicle_ids:
        total_waiting_time += traci.vehicle.getWaitingTime(vehicle_id)

    queue_length = 0

    for lane_id in traci.trafficlight.getControlledLanes("B1"):
        queue_length += traci.lane.getLastStepHaltingNumber(lane_id)

    total_queue_length += queue_length
    measurement_steps += 1

    if AMBULANCE_ID in vehicle_ids:

        if start_time is None:
            start_time = sim_time
            print("Ambulance entered at:", start_time, "seconds")

    arrived = traci.simulation.getArrivedIDList()
    completed_vehicles += len(arrived)

    if AMBULANCE_ID in arrived:
        arrival_time = sim_time
        print("Ambulance reached destination!")
        break

traci.close()

print("\n========== BASELINE RESULTS ==========")

if start_time is not None and arrival_time is not None:
    travel_time = arrival_time - start_time
    print("Departure:", start_time, "seconds")
    print("Arrival:", arrival_time, "seconds")
    print("Travel time:", travel_time, "seconds")
else:
    print("Ambulance did not complete.")

if measurement_steps > 0:
    print("Average total vehicle waiting time:",
          round(total_waiting_time / measurement_steps, 2), "seconds")
    print("Average queue length at B1:",
          round(total_queue_length / measurement_steps, 2), "vehicles")
    print("Vehicles completed:", completed_vehicles)

print("Emergency priority: OFF")
print("Random seed:", RANDOM_SEED)
print("==================================")
