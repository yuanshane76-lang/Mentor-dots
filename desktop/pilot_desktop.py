"""Explicit candidate launcher. Each launch obtains a new empty profile."""
import os
from pathlib import Path
import tempfile

from desktop import Desktop


def main():
    if not (source := os.environ.get("MENTOR_OMB_SOURCE")):
        raise SystemExit("请用 scripts/check-openmausbot.ps1 -Mode Preview 打开候选版。")
    # Use no imported provider configuration or existing profile. The user can
    # configure either provider in this window using the existing settings.
    with tempfile.TemporaryDirectory(prefix="Mentor-pilot-profile-") as profile:
        desktop = Desktop(Path(profile), pilot_source=Path(source))
        try:
            desktop.launch()
        finally:
            desktop._bots.close()


if __name__ == "__main__":
    main()
