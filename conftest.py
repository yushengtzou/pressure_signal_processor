# Make `common.*` (tb/common) and `psp_models` importable from every test.
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for p in (ROOT / "tb", ROOT / "models"):
    sys.path.insert(0, str(p))
