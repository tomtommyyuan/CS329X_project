"""ACL P2 analysis and gate checks, CPU only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vcd.analysis.acl_followup import main

if __name__ == "__main__":
    main("p2")
