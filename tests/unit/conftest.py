import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def pytest_runtest_logreport(report):
    """Surface failures as GitHub annotations (readable without log access)."""
    if report.failed and os.environ.get("GITHUB_ACTIONS"):
        message = str(report.longrepr)[-1500:].replace("%", "%25")
        message = message.replace("\r", "%0D").replace("\n", "%0A")
        print(f"\n::error title={report.nodeid}::{message}")
