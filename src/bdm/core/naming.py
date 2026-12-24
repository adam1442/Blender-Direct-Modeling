# SPDX-License-Identifier: GPL-3.0-or-later
"""Carry sub-shape references through an operation using kernel history.

A reference is ``(kind, id)`` with kind "face", "edge" or "vertex".

Limits (by design, see docs/DECISIONS.md):
* Only history reported by the kernel, or the very same sub-shape surviving,
  is trusted. A reference that cannot be traced is dropped, never guessed by
  geometry.
* Some builders report little history for edges and vertices (fillet trims
  neighbouring edges without always listing them), so those can be dropped.
* One face may split into several; all successors are returned.
* History spans a single operation. Nothing is persisted across sessions.
"""

from dataclasses import dataclass, field

from .topology import KINDS, Topology


@dataclass(frozen=True)
class History:
    modified: dict = field(default_factory=dict)   # {ref: (successor refs)}
    generated: dict = field(default_factory=dict)  # {ref: (new refs)}

    def remap(self, selection):
        """New references for ``selection``; untraceable ones are left out."""
        result = []
        for ref in selection:
            for successor in self.modified.get(ref, ()):
                if successor not in result:
                    result.append(successor)
        return tuple(result)


def _refs(topology, shapes):
    found = []
    for sub in shapes:
        ref = topology.find(sub)
        if ref is not None and ref not in found:
            found.append(ref)
    return tuple(found)


def build_history(maker, before, after):
    """``maker`` is a built BRepBuilderAPI_MakeShape that consumed ``before``."""
    old, new = Topology(before), Topology(after)
    modified, generated = {}, {}
    for kind in KINDS:
        for index in range(old.count(kind)):
            sub = old.get(kind, index)
            # list() copies at once: the kernel reuses its internal list.
            successors = _refs(new, list(maker.Modified(sub)))
            if not successors and not maker.IsDeleted(sub):
                successors = _refs(new, [sub])
            if successors:
                modified[(kind, index)] = successors
            created = _refs(new, list(maker.Generated(sub)))
            if created:
                generated[(kind, index)] = created
    return History(modified, generated)
