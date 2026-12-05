"""Print the node ids of failed/errored test cases in a junit XML file (one per line)."""
import sys
import xml.etree.ElementTree as ET

path, suite = sys.argv[1], sys.argv[2]
for tc in ET.parse(path).getroot().iter("testcase"):
    if tc.find("failure") is None and tc.find("error") is None:
        continue
    cls, name = tc.get("classname", ""), tc.get("name", "")
    if suite == "frontend":
        print(f"{tc.get('file') or cls}::{name}")
    else:
        import os
        mod = cls.split(".")
        # pytest classname: tests.unit.x.test_mod[.Class]
        parts, path = [], None
        for i in range(len(mod), 0, -1):
            cand = "/".join(mod[:i]) + ".py"
            if os.path.exists(os.path.join(sys.argv[3] if len(sys.argv) > 3 else ".", cand)):
                path, parts = cand, mod[i:]
                break
        print("::".join([path or cls] + parts + [name]))
