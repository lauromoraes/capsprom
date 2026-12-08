"""CapsProm class capsules: (A) the class capsules computed from one primary capsule, with the routing
update, (B) a convolution unit beside a capsule. Drawing functions and shapes come from
capsprom_architecture.py, which reads them from `CapsPromConfig`.

Usage: python capsprom_class_capsules.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capsprom_architecture import figure, inside, unit  # noqa: E402

figure("capsprom_class_capsules", [("A", "Class capsules of one primary capsule", inside, 172),
                                   ("B", "A convolution unit and a capsule", unit, 102)],
       "CapsProm class capsules")
