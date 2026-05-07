import re

content = open('main.py').read()

# Find all object entries (IDs 28-105)
matches = re.findall(r'^\s+(\d+): "assets/Objects', content, re.MULTILINE)
ids = [int(m) for m in matches]
print(f"Object entries found: {len(ids)}")
print(f"IDs: {sorted(ids)}")

missing = [i for i in range(28, 106) if i not in ids]
print(f"Missing IDs: {missing if missing else 'None'}")

# Spot-check specific entries
checks = {
    54: "2_1.png",
    57: "4_1.png",
    84: "Box.png",
    99: "Tree4.png",
    100: "Stones/1.png",
    105: "Stones/6.png",
}
for tid, expected_suffix in checks.items():
    pattern = str(tid) + r': "([^"]+)"'
    m = re.search(pattern, content)
    if m:
        path = m.group(1)
        ok = path.endswith(expected_suffix)
        print(f"ID {tid}: {path}  {'OK' if ok else 'MISMATCH (expected ' + expected_suffix + ')'}")
    else:
        print(f"ID {tid}: NOT FOUND")
