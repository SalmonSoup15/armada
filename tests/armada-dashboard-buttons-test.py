#!/usr/bin/env python3
"""Bottom-screen button remaps: the InputPlumber profile they produce."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "system_files/usr/lib/armada"))
from armada_dashboard import buttons  # noqa: E402

DEFAULT = """# comment
version: 1
kind: DeviceProfile
name: Default
mapping:
  - name: LeftTop
    source_event:
      gamepad:
        button: LeftTop
    target_events:
      - gamepad:
          button: LeftPaddle1
  - name: QuickAccess
    source_event:
      gamepad:
        button: QuickAccess
    target_events:
      - gamepad:
          button: QuickAccess
"""

# Every corner at its default needs no profile.
assert buttons.profile_yaml("ayn-thor", {}, DEFAULT) is None
assert buttons.profile_yaml("ayn-thor", {"topLeft": "Select"}, DEFAULT) is None
assert buttons.profile_yaml("unknown", {"topLeft": "Guide"}, DEFAULT) is None

text = buttons.profile_yaml("ayn-thor", {"bottomRight": "Screenshot", "topLeft": "None"}, DEFAULT)
assert "name: Armada Buttons" in text and "name: Default" not in text
# The default mapping for a remapped button goes; the others stay.
assert text.count("button: LeftPaddle1") == 1
assert "  - name: QuickAccess\n" not in text
assert "  - name: Armada QuickAccess\n" in text
remap = text.split("  - name: Armada QuickAccess\n")[1].split("  - name:")[0]
assert "button: Guide" in remap and "button: RightBumper" in remap
nothing = text.split("  - name: Armada Select\n")[1]
assert "target_events: []" in nothing

flashback = buttons.profile_yaml("ayn-thor", {"bottomRight": "Flashback"}, DEFAULT).split("  - name: Armada QuickAccess\n")[1]
assert flashback.split("    target_events:\n")[1] == "      - dbus: armada_flashback\n"
assert buttons.signals("ayn-thor", {"bottomRight": "Flashback"}) and not buttons.signals("ayn-thor", {"bottomRight": "Screenshot"})

assert buttons.validate("ayn-thor", {"bottomLeft": "QuickAccess"})["bottomLeft"] == "QuickAccess"
for bad in ({"bottomLeft": "Nope"}, {"elsewhere": "Guide"}, ["Guide"]):
    try:
        buttons.validate("ayn-thor", bad)
    except ValueError:
        continue
    raise AssertionError(bad)

print("dashboard buttons test passed")
