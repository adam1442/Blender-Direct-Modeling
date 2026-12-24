# SPDX-License-Identifier: GPL-3.0-or-later
"""The Direct Modeling key table, generated from the tool registry (no bpy).

The mode handles these keys inside its own modal router, so no Blender keyconfig
is ever edited and nothing remains after leaving the mode.
"""

_NUMBER_ALIASES = {"ONE": "NUMPAD_1", "TWO": "NUMPAD_2", "THREE": "NUMPAD_3", "FOUR": "NUMPAD_4"}
_KEY_LABELS = {"ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4", "DEL": "Del", "HOME": "Home",
               "PERIOD": "."}


def chord(event_type, shift=False, ctrl=False, alt=False):
    return (event_type, bool(shift), bool(ctrl), bool(alt))


def table(tools):
    """``{chord: tool}``; two tools may not share a chord."""
    result = {}
    for tool in tools:
        for hotkey in (tool.hotkey, tool.alt_hotkey):
            if not hotkey:
                continue
            key = chord(hotkey["type"], hotkey.get("shift"), hotkey.get("ctrl"), hotkey.get("alt"))
            if key in result:
                raise ValueError(f"Hotkey {key} used by {result[key].id} and {tool.id}")
            result[key] = tool
    return result


def label(hotkey):
    if not hotkey:
        return ""
    parts = [name.title() for name in ("ctrl", "alt", "shift") if hotkey.get(name)]
    parts.append(_KEY_LABELS.get(hotkey["type"], hotkey["type"].title()))
    return "+".join(parts)
