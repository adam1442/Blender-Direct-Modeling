# SPDX-License-Identifier: GPL-3.0-or-later
"""Typed numeric input for modal tools (no bpy)."""

# Metres per unit.
LENGTH_UNITS = {
    "um": 1e-6, "mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
    "in": 0.0254, "ft": 0.3048,
}
_SCENE_UNITS = {
    "MICROMETERS": "um", "MILLIMETERS": "mm", "CENTIMETERS": "cm", "METERS": "m",
    "KILOMETERS": "km", "INCHES": "in", "FEET": "ft",
}


def default_unit(system, length_unit):
    """Unit a bare number is read in, or None when the scene uses no units."""
    if system == "NONE":
        return None
    fallback = "ft" if system == "IMPERIAL" else "m"
    return _SCENE_UNITS.get(length_unit, fallback)


class NumericInput:
    CHARACTERS = "0123456789.-,umkcinft"

    def __init__(self):
        self.text = ""

    def __bool__(self):
        return bool(self.text)

    def clear(self):
        self.text = ""

    def backspace(self):
        self.text = self.text[:-1]

    def type(self, character):
        """Add one typed character; returns False if it is not part of a number."""
        if not character or character not in self.CHARACTERS:
            return False
        if character == ",":
            character = "."
        if character.isalpha() and not any(c.isdigit() for c in self.text):
            return False
        if character == "-":  # minus toggles the sign wherever it is typed
            self.text = self.text[1:] if self.text.startswith("-") else "-" + self.text
        else:
            self.text += character
        return True

    def _split(self):
        number = self.text.rstrip("umkcinft")
        return number, self.text[len(number):]

    def number(self):
        """The plain number, ignoring any suffix; None if incomplete."""
        try:
            return float(self._split()[0])
        except ValueError:
            return None

    def length(self, unit=None, scale_length=1.0):
        """Value in Blender units; ``unit`` applies when no suffix is typed."""
        value = self.number()
        if value is None:
            return None
        suffix = self._split()[1]
        chosen = suffix if suffix in LENGTH_UNITS else unit
        if chosen is None:
            return value
        return value * LENGTH_UNITS[chosen] / (scale_length or 1.0)
