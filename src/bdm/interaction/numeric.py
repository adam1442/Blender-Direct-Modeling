# SPDX-License-Identifier: GPL-3.0-or-later
"""Typed numeric input for modal tools: the text buffer (no bpy)."""

import re

from ..core import expression

LENGTH_UNITS = expression.LENGTH_UNITS
_SCENE_UNITS = {
    "MICROMETERS": "um", "MILLIMETERS": "mm", "CENTIMETERS": "cm", "METERS": "m",
    "KILOMETERS": "km", "INCHES": "in", "FEET": "ft",
}


_TRAILING_MINUS = re.compile(r"^([\d.]+)-([a-z]*)$")


def default_unit(system, length_unit):
    """Unit a bare number is read in, or None when the scene uses no units."""
    if system == "NONE":
        return None
    fallback = "ft" if system == "IMPERIAL" else "m"
    return _SCENE_UNITS.get(length_unit, fallback)


class NumericInput:
    STARTERS = "0123456789.,-+("
    OPERATORS = "*/^) "
    # Letters of the units, "pi" and "sqrt". Never x, y or z: those lock axes.
    LETTERS = "umkcinftdegrapsq"

    def __init__(self):
        self.text = ""

    def __bool__(self):
        return bool(self.text)

    def clear(self):
        self.text = ""

    def backspace(self):
        self.text = self.text[:-1]

    def type(self, character):
        """Add one typed character; returns False if it cannot be part of a value."""
        if len(character or "") != 1:
            return False
        if character not in self.STARTERS and (
            not self.text or character not in self.OPERATORS + self.LETTERS
        ):
            return False
        self.text += "." if character == "," else character
        return True

    def value(self, kind, unit=None, scale_length=1.0):
        result = expression.evaluate(self.text, kind, unit, scale_length)
        if result is None:  # a "-" typed after the number flips the sign: "12-", "12-mm"
            flipped = _TRAILING_MINUS.match(self.text)
            if flipped:
                result = expression.evaluate("".join(flipped.groups()), kind, unit, scale_length)
                result = None if result is None else -result
        return result

    def number(self):
        return self.value("FACTOR")

    def length(self, unit=None, scale_length=1.0):
        return self.value("LENGTH", unit, scale_length)
