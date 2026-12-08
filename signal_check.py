
import os
import sys

# Configure SUMO
sumo_home = os.environ.get("SUMO_HOME")

if not sumo_home:
    sys.exit("SUMO_HOME is not set.")

sys.path.append(os.path.join(sumo_home, "tools"))

import traci

# SUMO GUI executable
sumo_binary = os.path.join(
    sumo_home,
    "bin",
    "sumo-gui.exe"
)

# Configuration file path
project_folder = os.path.dirname(
    os.path.abspath(__file__)
)

config_file = os.path.join(
    project_folder,
    "resqroute.sumocfg"
)

# Start SUMO and inspect traffic signal
try:
    traci.start([
        sumo_binary,
        "-c", config_file,
        "--delay", "100"
    ])

    signal_id = "B1"

    print("\n" + "=" * 50)
    print("       RESQROUTE SIGNAL ANALYSIS")
    print("=" * 50)

    # Get traffic signal programs
    logic_list = traci.trafficlight.getAllProgramLogics(
        signal_id
    )

    for logic in logic_list:

        print("\nProgram ID:", logic.programID)
        print("Number of phases:", len(logic.phases))

        for index, phase in enumerate(logic.phases):

            print("\nPhase:", index)
            print("Duration:", phase.duration, "seconds")
            print("Signal state:", phase.state)

    # Get controlled signal links
    print("\n" + "=" * 50)
    print("       CONTROLLED SIGNAL LINKS")
    print("=" * 50)

    links = traci.trafficlight.getControlledLinks(
        signal_id
    )

    for index, link in enumerate(links):

        print(
            "Signal index:",
            index,
            "| Link:",
            link
        )

    print("\nSignal analysis completed successfully.")

except Exception as error:

    print("\nERROR:", error)

finally:

    try:
        traci.close()
        print("SUMO connection closed.")

    except Exception:
        pass
