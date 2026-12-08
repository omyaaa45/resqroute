
import traci

AMBULANCE_ID = "belgaum_ambulance_3j"

TLS_NAMES = {
    "1104507209": "JUNCTION 1",
    "2118915437": "JUNCTION 3",
    "2111901800": "JUNCTION 2"
}

detected = set()

try:
    traci.start([
        "sumo",
        "-n", "belgaum_tls_test.net.xml",
        "-r", "belgaum_three_junction.rou.xml",
        "--end", "600",
        "--no-step-log", "true"
    ])

    print("\nRESQROUTE SIGNAL PHASE DIAGNOSTIC")

    while traci.simulation.getMinExpectedNumber() > 0:

        traci.simulationStep()

        if AMBULANCE_ID not in traci.vehicle.getIDList():
            continue

        for tls_id, link_index, distance, state in (
            traci.vehicle.getNextTLS(AMBULANCE_ID)
        ):

            if tls_id in TLS_NAMES and tls_id not in detected:

                detected.add(tls_id)

                phase = traci.trafficlight.getPhase(tls_id)
                signal_state = traci.trafficlight.getRedYellowGreenState(tls_id)

                print("\n", TLS_NAMES[tls_id])
                print("TLS ID:", tls_id)
                print("Current phase:", phase)
                print("Ambulance signal index:", link_index)
                print("Signal character:", state)
                print("Complete signal state:", signal_state)
                print("Distance:", round(distance, 2), "m")

    print("\nDIAGNOSTIC COMPLETED")

finally:
    traci.close()
