# SPDX-License-Identifier: GPL-3.0-or-later
"""Small LRU cache keyed by content hash."""

import hashlib
from collections import OrderedDict


def content_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LruCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self._items = OrderedDict()

    def __len__(self):
        return len(self._items)

    def get(self, key, factory):
        """Return the cached value, building it with ``factory`` on a miss."""
        if key in self._items:
            self._items.move_to_end(key)
            return self._items[key]
        value = factory()  # an exception leaves the cache unchanged
        self._items[key] = value
        while len(self._items) > self.capacity:
            self._items.popitem(last=False)
        return value

    def clear(self):
        self._items.clear()
