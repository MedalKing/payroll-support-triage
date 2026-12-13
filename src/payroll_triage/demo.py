"""Start both local services. Exit if either child stops."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def main():
    def stop(*_):
        raise SystemExit

    signal.signal(signal.SIGTERM, stop)
    host = os.environ.get("DEMO_HOST", "127.0.0.1")
    commands = [
        ["uvicorn", "payroll_triage.api:app", "--host", "127.0.0.1"],
        [
            "streamlit",
            "run",
            str(Path(__file__).with_name("page.py")),
            "--browser.gatherUsageStats=false",
            "--server.headless=true",
            f"--server.address={host}",
            "--server.port=8501",
        ],
    ]
    children = []
    try:
        for command in commands:
            children.append(subprocess.Popen([sys.executable, "-m", *command]))
        while all(child.poll() is None for child in children):
            time.sleep(0.25)
        raise SystemExit("A demo service exited. Check ports 8000 and 8501.")
    finally:
        for child in children:
            child.terminate()
        for child in children:
            child.wait(timeout=10)


if __name__ == "__main__":
    main()
