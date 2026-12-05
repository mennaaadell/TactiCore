"""TactiCore entry point for Python and Streamlit."""
from pathlib import Path
import runpy
import subprocess
import sys

from streamlit import runtime


def main():
    launcher = Path(__file__).resolve()
    app = launcher.parent / "dashboard" / "app.py"
    if not runtime.exists():
        command = [
            sys.executable, "-m", "streamlit", "run", str(launcher),
            "--server.address=localhost", *sys.argv[1:],
        ]
        try:
            raise SystemExit(subprocess.call(command, cwd=app.parent))
        except KeyboardInterrupt:
            raise SystemExit(130) from None

    sys.path.insert(0, str(app.parent))
    try:
        runpy.run_path(str(app), run_name="__main__")
    finally:
        sys.path.remove(str(app.parent))


if __name__ == "__main__":
    main()
