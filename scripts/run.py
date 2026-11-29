"""Run pipeline steps: python scripts/run.py study_area network ... (or `all`)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pick import pipeline  # noqa: E402

pipeline.main(sys.argv[1:])
