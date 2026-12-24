# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluate typed values such as ``2*3+10mm``, ``1in/2`` or ``90/4`` (no bpy, no eval).

Every partial result carries a dimension (0 = plain number, 1 = length or
angle), so ``2*10mm`` is 20 mm while ``10mm+5`` adds five *default* units.
"""

import math
import re

# Metres per unit.
LENGTH_UNITS = {
    "um": 1e-6, "mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
    "in": 0.0254, "ft": 0.3048,
}
ANGLE_UNITS = {"deg": math.pi / 180.0, "rad": 1.0}
FUNCTIONS = {"sqrt": math.sqrt}
CONSTANTS = {"pi": math.pi}

_TOKEN = re.compile(r"\s*(?:(\d+\.?\d*|\.\d+)|([a-z]+)|([-+*/^()]))")


class _Invalid(Exception):
    pass


def _tokens(text):
    text = text.strip().lower().replace(",", ".")
    position, result = 0, []
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            raise _Invalid
        number, word, symbol = match.groups()
        if number:
            result.append(("num", float(number)))
        elif word:
            result.append(("word", word))
        else:
            result.append(("op", symbol))
        position = match.end()
    return result


class _Parser:
    def __init__(self, tokens, units, default):
        self.tokens, self.units, self.default = tokens, units, default
        self.position, self.depth = 0, 0

    def peek(self):
        return self.tokens[self.position] if self.position < len(self.tokens) else (None, None)

    def take(self):
        token = self.peek()
        self.position += 1
        return token

    def expression(self):
        value, dim = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            sign = 1.0 if self.take()[1] == "+" else -1.0
            other, other_dim = self.term()
            if dim != other_dim:  # a bare number beside a dimension uses the default unit
                if {dim, other_dim} != {0, 1}:
                    raise _Invalid
                if dim == 0:
                    value, dim = value * self.default, 1
                else:
                    other *= self.default
            value += sign * other
        return value, dim

    def term(self):
        value, dim = self.unary()
        while self.peek() in (("op", "*"), ("op", "/")):
            operator = self.take()[1]
            other, other_dim = self.unary()
            if operator == "*":
                value, dim = value * other, dim + other_dim
            else:
                value, dim = value / other, dim - other_dim
        return value, dim

    def unary(self):
        self.depth += 1
        if self.depth > 40:
            raise _Invalid
        if self.peek() == ("op", "-"):
            self.take()
            value, dim = self.unary()
            result = -value, dim
        elif self.peek() == ("op", "+"):
            self.take()
            result = self.unary()
        else:
            result = self.power()
        self.depth -= 1
        return result

    def power(self):
        value, dim = self.atom()
        if self.peek() == ("op", "^"):
            self.take()
            exponent, exponent_dim = self.unary()
            if dim or exponent_dim or abs(exponent) > 64:
                raise _Invalid
            value = value ** exponent
        return value, dim

    def atom(self):
        kind, item = self.take()
        if kind == "num":
            value, dim = item, 0
        elif kind == "word" and item in CONSTANTS:
            value, dim = CONSTANTS[item], 0
        elif kind == "word" and item in FUNCTIONS:
            if self.take() != ("op", "("):
                raise _Invalid
            inner, dim = self.expression()
            if self.take() != ("op", ")") or dim:
                raise _Invalid
            value = FUNCTIONS[item](inner)
        elif (kind, item) == ("op", "("):
            value, dim = self.expression()
            if self.take() != ("op", ")"):
                raise _Invalid
        else:
            raise _Invalid
        kind, word = self.peek()
        if kind == "word" and word in self.units:
            self.take()
            value, dim = value * self.units[word], dim + 1
        return value, dim


def evaluate(text, kind="FACTOR", default_unit=None, scale_length=1.0):
    """Blender units (LENGTH), radians (ANGLE) or a number; None if not valid."""
    scale = scale_length or 1.0
    if kind == "LENGTH":
        units = LENGTH_UNITS
        default = LENGTH_UNITS[default_unit] if default_unit else scale
    elif kind == "ANGLE":
        units, default = ANGLE_UNITS, ANGLE_UNITS["deg"]
    else:
        units, default = {}, 1.0
    try:
        parser = _Parser(_tokens(text), units, default)
        value, dim = parser.expression()
        if parser.position != len(parser.tokens) or dim not in (0, 1):
            return None
        if dim == 0:
            value *= default
        if kind == "LENGTH":
            value /= scale
        value = float(value)
    except (_Invalid, ArithmeticError, ValueError, TypeError):
        return None
    return value if math.isfinite(value) else None
