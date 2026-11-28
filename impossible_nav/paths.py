"""Where the CCSDS DTN Reference Scenarios live.

Order: first non-flag command-line argument, then $CCSDS_DATA, then
../esa/ccsds-dtn-reference-scenarios next to the project folder.
Get the data with:
  git clone https://github.com/esa/ccsds-dtn-reference-scenarios ../esa/ccsds-dtn-reference-scenarios
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT.parent / "esa" / "ccsds-dtn-reference-scenarios"


def ccsds_data(argv=(), required=True) -> Path | None:
    args = [a for a in argv if not a.startswith("--")]
    p = Path(args[0]) if args else Path(os.environ.get("CCSDS_DATA", DEFAULT))
    if not (p / "lunar-communication" / "v1.0").exists():
        if required:
            raise SystemExit(f"CCSDS reference scenarios not found at {p}. Pass the path, set CCSDS_DATA, "
                             "or clone https://github.com/esa/ccsds-dtn-reference-scenarios to " f"{DEFAULT}")
        return None
    return p
