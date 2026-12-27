"""What Streamlit starts, here and online. The page itself is in src/study_advisor/app."""

import sys
from pathlib import Path

# Works even where the project itself is not installed as a package.
sys.path.insert(0, str(Path(__file__).parent / "src"))

from study_advisor.app import main

main.run()
