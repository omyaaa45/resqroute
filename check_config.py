
import xml.etree.ElementTree as ET

CONFIG = "resqroute.sumocfg"

root = ET.parse(CONFIG).getroot()

print("\n--- RESQROUTE NETWORK CONFIGURATION ---")

for item in root.findall(".//input/net-file"):
    print("Network file:", item.get("value"))

print("\n--- ROUTE FILES ---")

for item in root.findall(".//input/route-files"):
    print("Route files:", item.get("value"))

print("\n--- ADDITIONAL FILES ---")

for item in root.findall(".//input/additional-files"):
    print("Additional files:", item.get("value"))
