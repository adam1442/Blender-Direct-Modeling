# SPDX-License-Identifier: GPL-3.0-or-later
"""Where everything goes and what is under the mouse (no bpy, no drawing).

Coordinates are region pixels with the origin at the bottom left.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    id: str
    label: str
    icon: str = ""
    hotkey: str = ""
    enabled: bool = True
    active: bool = False
    description: str = ""


@dataclass(frozen=True)
class Widget:
    id: str
    kind: str  # bg, group, tool, mode, button, option, title, field, status, hint, tooltip, more
    x: float
    y: float
    w: float
    h: float
    label: str = ""
    icon: str = ""
    hotkey: str = ""
    enabled: bool = True
    active: bool = False
    tool: str = ""
    group: str = ""
    scroll: str = ""  # "rail" or "flyout" when the wheel scrolls it

    def contains(self, x, y):
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h


@dataclass(frozen=True)
class Layout:
    widgets: tuple
    scale: float
    rail_scroll: float = 0.0    # clamped values, to be written back
    flyout_scroll: float = 0.0

    def hit(self, x, y):
        for widget in reversed(self.widgets):
            if widget.kind != "tooltip" and widget.contains(x, y):
                return widget
        return None

    def find(self, widget_id):
        return next((w for w in self.widgets if w.id == widget_id), None)


def region_insets(area, region):
    """(left, right, top, bottom) pixels of ``region`` covered by overlapping regions."""
    left = right = top = bottom = 0
    for other in area.regions:
        if other.type not in {"HEADER", "TOOL_HEADER", "UI", "TOOLS", "ASSET_SHELF",
                              "ASSET_SHELF_HEADER"}:
            continue
        if other.width <= 1 or other.height <= 1:
            continue
        overlap_x = min(other.x + other.width, region.x + region.width) - max(other.x, region.x)
        overlap_y = min(other.y + other.height, region.y + region.height) - max(other.y, region.y)
        if overlap_x <= 0 or overlap_y <= 0:
            continue
        if other.type in {"UI", "TOOLS"}:
            if other.x + other.width / 2 < region.x + region.width / 2:
                left = max(left, other.x + other.width - region.x)
            else:
                right = max(right, region.x + region.width - other.x)
        elif other.y + other.height / 2 < region.y + region.height / 2:
            bottom = max(bottom, other.y + other.height - region.y)
        else:
            top = max(top, region.y + region.height - other.y)
    return left, right, top, bottom


NAV_WIDTH, NAV_HEIGHT = 90, 230


def in_navigation(x, y, width, height, scale, insets):
    """True over Blender's navigation gizmo in the top right corner."""
    _, right, top, _ = insets
    return x > width - right - NAV_WIDTH * scale and y > height - top - NAV_HEIGHT * scale


def _text_width(text, scale):
    return len(text) * 6.6 * scale


def build(width, height, scale=1.0, insets=(0, 0, 0, 0), groups=(), modes=(), flyout="",
          rail_scroll=0.0, flyout_scroll=0.0, hover="", hud=None, message="", hint=""):
    """``groups`` is ``[(name, [Item, ...]), ...]``; ``hud`` has title/fields/options."""
    s = scale
    left, right, top, bottom = insets
    x0, x1 = left, width - right
    y0, y1 = bottom, height - top
    gap = 8 * s
    widgets = []
    tips = {}

    # Status bar
    status_h = 24 * s
    widgets.append(Widget("statusbar", "bg", x0, y0, max(0, x1 - x0), status_h))
    message_w = min(_text_width(message, s) + gap, (x1 - x0) * 0.55)
    if message:
        widgets.append(Widget("status", "status", x0 + gap, y0, message_w, status_h, message))
    hint_x = x0 + gap + (message_w + gap if message else 0)
    if hint and x1 - hint_x > 120 * s:
        widgets.append(Widget("hint", "hint", hint_x, y0, x1 - hint_x - gap, status_h, hint))

    # Selection mode bar
    bar_h = 34 * s
    compact = (x1 - x0) < 820 * s
    mode_w = (38 if compact else 86) * s
    extra = [("search", "Search", "search", "F", 0), ("exit", "Exit", "exit", "", 0)]
    extra_w = (38 if compact else 78) * s
    total = mode_w * len(modes) + extra_w * len(extra) + gap
    bar_x = max(x0 + gap, (x0 + x1 - total) / 2)
    bar_y = y1 - gap - bar_h
    widgets.append(Widget("modebar", "bg", bar_x - 3 * s, bar_y - 3 * s, total + 6 * s, bar_h + 6 * s))
    x = bar_x
    for item in modes:
        widgets.append(Widget(
            f"mode:{item.id}", "mode", x, bar_y, mode_w - 2 * s, bar_h,
            "" if compact else item.label, item.icon, item.hotkey, item.enabled, item.active, item.id,
        ))
        tips[f"mode:{item.id}"] = item
        x += mode_w
    x += gap
    for widget_id, label, icon, hotkey, _ in extra:
        widgets.append(Widget(widget_id, "button", x, bar_y, extra_w - 2 * s, bar_h,
                              "" if compact else label, icon, hotkey))
        tips[widget_id] = Item(widget_id, label, icon, hotkey)
        x += extra_w

    # Tool rail
    rail_w, button_h = 60 * s, 50 * s
    area_top = bar_y - gap - 3 * s
    area_bottom = y0 + status_h + gap
    visible = max(1, int((area_top - area_bottom) // button_h))
    max_first = max(0, len(groups) - visible)
    first = min(max_first, int(rail_scroll // button_h))
    shown = groups[first:first + visible]
    rail_x = x0 + gap
    if shown:
        widgets.append(Widget("rail", "bg", rail_x - 3 * s, area_top - len(shown) * button_h - 3 * s,
                              rail_w + 6 * s, len(shown) * button_h + 6 * s, scroll="rail"))
    anchor = None
    for row, (name, items) in enumerate(shown):
        y = area_top - (row + 1) * button_h
        widgets.append(Widget(f"group:{name}", "group", rail_x, y, rail_w, button_h - 2 * s,
                              name, name.lower(), active=flyout == name, group=name, scroll="rail"))
        if flyout == name:
            anchor = (y + button_h, items)
    if first > 0:
        widgets.append(Widget("more:up", "more", rail_x, area_top + 1 * s, rail_w, 8 * s, "^"))
    if first < max_first:
        widgets.append(Widget("more:down", "more", rail_x,
                              area_top - len(shown) * button_h - 10 * s, rail_w, 8 * s, "v"))

    # Flyout
    flyout_max = 0.0
    flyout_first = 0
    if anchor:
        items = anchor[1]
        row_h, head_h, fly_w = 30 * s, 24 * s, 230 * s
        rows = max(1, min(len(items), int((area_top - area_bottom - head_h) // row_h)))
        flyout_max = (len(items) - rows) * row_h
        flyout_first = int(min(flyout_scroll, flyout_max) // row_h)
        total_h = head_h + rows * row_h
        fly_top = min(area_top, max(anchor[0], area_bottom + total_h))
        fx = rail_x + rail_w + 8 * s
        widgets.append(Widget("flyout", "bg", fx - 3 * s, fly_top - total_h - 3 * s,
                              fly_w + 6 * s, total_h + 6 * s, scroll="flyout"))
        widgets.append(Widget("flyout:title", "title", fx, fly_top - head_h, fly_w, head_h,
                              flyout, scroll="flyout"))
        for row, item in enumerate(items[flyout_first:flyout_first + rows]):
            y = fly_top - head_h - (row + 1) * row_h
            widgets.append(Widget(
                f"tool:{item.id}", "tool", fx, y, fly_w, row_h - 2 * s, item.label, item.icon,
                item.hotkey, item.enabled, item.active, item.id, scroll="flyout",
            ))
            tips[f"tool:{item.id}"] = item

    # Contextual panel of the running tool
    if hud is not None:
        panel_w, line = 250 * s, 24 * s
        px = max(x0 + gap, x1 - NAV_WIDTH * s - panel_w - gap)
        option_rows = (len(hud.options) + 1) // 2
        panel_h = 28 * s + line * len(hud.fields) + 28 * s * option_rows + 36 * s
        py = area_top - panel_h
        widgets.append(Widget("panel", "bg", px - 4 * s, py - 4 * s, panel_w + 8 * s, panel_h + 8 * s))
        y = area_top - 28 * s
        widgets.append(Widget("panel:title", "title", px, y, panel_w, 28 * s, hud.title))
        for index, (label, text) in enumerate(hud.fields):
            y -= line
            widgets.append(Widget(f"field:{index}", "field", px, y, panel_w, line, label, hotkey=text))
        for index, (option_id, label, active) in enumerate(hud.options):
            column = index % 2
            if column == 0:
                y -= 28 * s
            widgets.append(Widget(f"opt:{option_id}", "option", px + column * panel_w / 2, y,
                                  panel_w / 2 - 2 * s, 26 * s, label, active=active))
        y -= 34 * s
        widgets.append(Widget("confirm", "button", px, y, panel_w / 2 - 2 * s, 28 * s,
                              "Confirm", hotkey="Enter"))
        widgets.append(Widget("cancel", "button", px + panel_w / 2, y, panel_w / 2 - 2 * s, 28 * s,
                              "Cancel", hotkey="Esc"))

    # Tooltip
    item = tips.get(hover)
    target = next((w for w in widgets if w.id == hover), None)
    if item is not None and target is not None:
        title = f"{item.label}  ({item.hotkey})" if item.hotkey else item.label
        tip_w = max(_text_width(title, s), _text_width(item.description, s)) + 16 * s
        tip_h = (40 if item.description else 24) * s
        if target.kind == "tool":
            tx, ty = target.x + target.w + 8 * s, target.y + target.h - tip_h
        else:
            tx, ty = target.x, target.y - tip_h - 6 * s
        tx = max(x0, min(tx, x1 - tip_w))
        ty = max(y0 + status_h, ty)
        widgets.append(Widget("tooltip", "tooltip", tx, ty, tip_w, tip_h, title,
                              hotkey=item.description))

    return Layout(tuple(widgets), s, first * button_h, flyout_first * 30 * s if anchor else 0.0)
