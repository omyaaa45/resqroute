
import gzip
import csv
import xml.etree.ElementTree as ET

NET_FILE = (
    r"D:\ResQRoute\simulation\2026-12-05-22-58-28"
    r"\osm.net.xml.gz"
)

OUTPUT_DIR = "."

JUNCTIONS = [
    "3413300425",
    "6860479866",
    "cluster_12837273272_1665441596",
    "cluster_3413300445_6861648760"
]

with gzip.open(NET_FILE, "rb") as f:
    root = ET.parse(f).getroot()

for jid in JUNCTIONS:

    junction = root.find(f"./junction[@id='{jid}']")

    if junction is None:
        print("Junction not found:", jid)
        continue

    requests = junction.findall("request")
    requests.sort(key=lambda x: int(x.get("index")))

    indices = [int(r.get("index")) for r in requests]
    n = len(indices)

    matrix = [[0] * n for _ in range(n)]

    # SUMO bit strings: rightmost bit represents index 0.
    for request in requests:
        i = int(request.get("index"))
        foes = request.get("foes")

        for j in indices:
            if i == j:
                continue

            if foes[-1-j] == "1":
                matrix[i][j] = 1

    print("\n" + "=" * 70)
    print("JUNCTION:", jid)
    print("NUMBER OF MOVEMENTS:", n)

    print("\nCONFLICT MATRIX")
    print("Index |", " ".join(map(str, indices)))

    for i in indices:
        print(f"{i:5} |", " ".join(map(str, matrix[i])))

    # Check whether the matrix is symmetric.
    symmetric = all(
        matrix[i][j] == matrix[j][i]
        for i in indices
        for j in indices
    )

    print("\nSymmetric:", symmetric)

    # Save each junction matrix.
    filename = f"conflict_{jid.replace('/', '_')}.csv"

    with open(filename, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Index"] + indices)

        for i in indices:
            writer.writerow([i] + matrix[i])

    print("Saved:", filename)

print("\nALL CONFLICT MATRICES GENERATED")
