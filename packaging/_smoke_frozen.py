import sys
print("FROZEN", getattr(sys, "frozen", False))
print("EXE", getattr(sys, "executable", ""))
from hsai.paths import ROOT, DATA_DIR
print("ROOT", ROOT)
print("DATA_DIR", DATA_DIR)
