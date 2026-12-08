import os
import sumolib

root = r"D:\ResQRoute"

wanted = {
    "3413300425",
    "6860479866",
    "cluster_12837273272_1665441596",
    "cluster_3413300445_6861648760"
}

for folder, dirs, files in os.walk(root):
    dirs[:] = [d for d in dirs if d not in ["__pycache__"]]

    for filename in files:
        if filename.endswith(".net.xml"):
            path = os.path.join(folder, filename)

            try:
                net = sumolib.net.readNet(path)
                found = wanted.intersection(
                    n.getID() for n in net.getNodes()
                )

                if found:
                    print("\nMATCHING NETWORK:", path)
                    print("FOUND JUNCTIONS:", sorted(found))

            except Exception as e:
                print("Could not read:", path, e)
