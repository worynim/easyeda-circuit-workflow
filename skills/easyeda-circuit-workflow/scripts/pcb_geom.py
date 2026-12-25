#!/usr/bin/env python3
"""Geometry shared by the PCB check scripts (works without EasyEDA).

Units mil, y is + upward. Layers: 1 Top, 2 Bottom, 12 Multi (through-hole).
Pad shape is the getState_Pad() value: ["RECT", w, h, corner], ["ELLIPSE", w, h], ["OVAL", w, h], ["POLYGON", ...].
Pad rotation (rot, degrees) is the pad's actual rotation (including part rotation).
"""
import math

MM = 1 / 0.0254  # 1 mm = 39.37 mil


def dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def point_seg_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.hypot(p[0] - a[0] - vx * t, p[1] - a[1] - vy * t)


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def seg_seg_dist(a, b, c, d):
    """Minimum distance between segments ab and cd (0 if they intersect)."""
    d1, d2, d3, d4 = _cross(c, d, a), _cross(c, d, b), _cross(a, b, c), _cross(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 and d2 and d3 and d4:
        return 0.0
    return min(point_seg_dist(a, c, d), point_seg_dist(b, c, d), point_seg_dist(c, a, b), point_seg_dist(d, a, b))


class Pad:
    """Shape of one pad. Circle, rotated rectangle, ellipse (approximated as a rounded bar along the long axis)."""

    def __init__(self, x, y, shape, rot=0.0, layer=1, net="", des="", num=""):
        self.x, self.y, self.layer, self.net, self.des, self.num = x, y, layer, net or "", des, num
        self.rot = float(rot or 0)
        shape = shape or []
        kind = str(shape[0]).upper() if shape else ""
        nums = [v for v in shape[1:3] if isinstance(v, (int, float))]
        w = nums[0] if nums else 20.0
        h = nums[1] if len(nums) > 1 else w
        self.w, self.h = float(w), float(h)
        if kind == "RECT":
            self.kind = "rect"
        elif kind in ("ELLIPSE", "OVAL") and abs(w - h) > 0.01:
            self.kind = "oval"
        elif kind in ("ELLIPSE", "OVAL", "CIRCLE", "ROUND"):
            self.kind = "circle"
        else:  # polygons etc.: conservatively as the circumscribed circle
            self.kind = "circle"
            self.w = self.h = max(nums) if nums else 20.0
        self.smd = layer in (1, 2)

    @classmethod
    def from_dump(cls, p):
        """Pad dict from a pcb_route_check.py dump → Pad. EasyEDA returns the width of round and oval through-hole pads in mm and
        their height in mil: a width smaller than the hole gives it away."""
        shape, hole = p.get("pad"), p.get("hole")
        hole = [v for v in (hole if isinstance(hole, (list, tuple)) else [hole]) if isinstance(v, (int, float)) and v > 0]
        if shape and shape[0] in ("ELLIPSE", "OVAL") and hole and shape[1] < min(hole):
            shape = [shape[0], shape[1] * MM, *shape[2:]]
        return cls(p["x"], p["y"], shape, p.get("rot", 0), p.get("layer", 1), p.get("net", ""),
                   p.get("des", ""), p.get("n", ""))

    def on_layer(self, layer):
        return self.layer == layer or self.layer == 12

    def local(self, pt):
        """Point into the pad frame (origin at pad center, axes with the pad rotation undone)."""
        dx, dy = pt[0] - self.x, pt[1] - self.y
        c, s = math.cos(math.radians(-self.rot)), math.sin(math.radians(-self.rot))
        return dx * c - dy * s, dx * s + dy * c

    def edge_dist(self, pt):
        """Distance from a point to the pad edge. Negative if inside."""
        lx, ly = self.local(pt)
        hw, hh = self.w / 2, self.h / 2
        if self.kind == "circle":
            return math.hypot(lx, ly) - hw
        if self.kind == "oval":
            r = min(hw, hh)
            if hw >= hh:
                return point_seg_dist((lx, ly), (-(hw - r), 0), (hw - r, 0)) - r
            return point_seg_dist((lx, ly), (0, -(hh - r)), (0, hh - r)) - r
        dx, dy = abs(lx) - hw, abs(ly) - hh
        return math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0)

    def contains(self, pt, tol=1.0):
        return self.edge_dist(pt) <= tol

    def seg_dist(self, a, b, step=2.0):
        """Minimum distance from a segment (centerline) to the pad edge."""
        n = max(1, int(dist(a, b) / step))
        return min(self.edge_dist((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) for i in range(n + 1))

    def axis_aligned(self, a, b, tol_deg=0.5):
        """Whether segment ab runs along a pad axis (0°/90° relative to the pad)."""
        ang = (math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) - self.rot) % 90
        return min(ang, 90 - ang) <= tol_deg

    def radius(self):
        return max(self.w, self.h) / 2

    def bbox(self):
        """Axis-aligned bbox accounting for rotation (for silk obstacles)."""
        if self.kind == "circle":
            r = self.w / 2
            return (self.x - r, self.y - r, self.x + r, self.y + r)
        c, s = abs(math.cos(math.radians(self.rot))), abs(math.sin(math.radians(self.rot)))
        ex, ey = (self.w * c + self.h * s) / 2, (self.w * s + self.h * c) / 2
        return (self.x - ex, self.y - ey, self.x + ex, self.y + ey)


def octilinear(a, b, tol_deg=0.5):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return True
    ang = math.degrees(math.atan2(dy, dx)) % 45
    return min(ang, 45 - ang) <= tol_deg


def corner_angle(corner, p, q):
    """Inner angle (degrees) between the two lines from corner toward p and toward q. 180 means a straight line."""
    ux, uy = p[0] - corner[0], p[1] - corner[1]
    vx, vy = q[0] - corner[0], q[1] - corner[1]
    nu, nv = math.hypot(ux, uy) or 1, math.hypot(vx, vy) or 1
    return math.degrees(math.acos(max(-1.0, min(1.0, (ux * vx + uy * vy) / (nu * nv)))))
