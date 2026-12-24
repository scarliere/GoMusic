"""Run GoMusic from a source checkout."""

import os
import sys
from pathlib import Path

from gomusic.launcher import main


if __name__ == "__main__":
    if "--data-dir" not in sys.argv and not os.environ.get("GOMUSIC_DATA"):
        sys.argv.extend(["--data-dir", str(Path(__file__).parent / ".pilot-data")])
    main()
