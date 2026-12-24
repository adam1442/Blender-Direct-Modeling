# SPDX-License-Identifier: GPL-3.0-or-later
"""Sub-element selection, independent of Blender.

Each reference remembers a stamp (hash of the body's B-rep). A reference whose
stamp no longer matches the body is ignored, because ids are only meaningful for
the exact shape they were picked on. Undoing an operation restores the old
stamp, so the old selection becomes valid again by itself.
"""

from dataclasses import dataclass

MODES = ("VERTEX", "EDGE", "FACE", "BODY")


@dataclass(frozen=True)
class Ref:
    body: str
    kind: str  # "vertex", "edge" or "face"
    index: int
    stamp: str


class Selection:
    def __init__(self):
        self.mode = "BODY"
        self._refs = []

    def set_mode(self, mode):
        if mode not in MODES:
            raise ValueError(f"Unknown selection mode: {mode}")
        if mode != self.mode:
            self.mode = mode
            self._refs.clear()

    def clear(self):
        self._refs.clear()

    def refs(self):
        return tuple(self._refs)

    def select(self, refs, extend=False):
        """Box, lasso, chain and select-all: replace, or add with ``extend``."""
        if not extend:
            self._refs = []
        for ref in refs:
            if ref not in self._refs:
                self._refs.append(ref)

    def pick(self, ref, extend=False):
        """Click behaviour: replace, or toggle with ``extend``. None is empty space."""
        if ref is None:
            if not extend:
                self._refs.clear()
        elif not extend:
            self._refs = [ref]
        elif ref in self._refs:
            self._refs.remove(ref)
        else:
            self._refs.append(ref)

    def valid(self, stamps):
        """``{body: [(kind, index), ...]}`` for refs still matching ``stamps``."""
        result = {}
        for ref in self._refs:
            if stamps.get(ref.body) == ref.stamp:
                result.setdefault(ref.body, []).append((ref.kind, ref.index))
        return result
