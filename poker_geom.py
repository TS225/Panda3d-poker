"""Hand-rolled geometry: boxes, drums, discs and cards from raw vertex data.

Same pattern the ski-jump sample uses (``ski_geom.py``): one
``GeomVertexData`` in ``v3n3c4t2``, one writer per column, one
``GeomTriangles`` per shape. Everything is built once at startup, then
moved around with ``setPos`` / ``setHpr`` on the ``NodePath`` wrapper.

``uv`` is per-face: a card's top face spans the whole 256 x 358 texture,
its edges sample one paper pixel, and a chip's cap maps radially so the
``chip.png`` face sits flat on it.
"""

from __future__ import annotations

import math

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    NodePath,
)

FLAT = (0.62, 0.62, 0.62, 1)       # neutral vertex tint: textures do the colouring
CARD_COLOR = (0.94, 0.91, 0.83, 1)
CHIP_COLOR = (0.98, 0.96, 0.9, 1)


def _radial(cx: float, cy: float, radius: float):
    """uv function that maps a circular cap onto a square texture."""
    def _uv(x: float, y: float) -> tuple[float, float]:
        return ((x - cx) / (2 * radius) + 0.5, (y - cy) / (2 * radius) + 0.5)
    return _uv


def _flat(uv: tuple[float, float]):
    def _uv(x: float, y: float) -> tuple[float, float]:
        return uv
    return _uv


def _norm_uv(uv) -> list[tuple[float, float]]:
    """Accept None, one uv pair, a ``(ll, ur)`` pair, or four explicit uvs."""
    if uv is None:
        return [(0.5, 0.5)] * 4
    if len(uv) == 2 and not isinstance(uv[0], tuple):
        return [tuple(uv)] * 4
    if len(uv) == 2:
        (u0, v0), (u1, v1) = uv
        return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return [tuple(pair) for pair in uv]


class Builder:
    """Collects triangles for one GeomNode.

    Parameters
    ----------
    name: debug name for the vertex data.
    color: default vertex colour, multiplied with the texture.
    """

    def __init__(self, name: str, color: tuple = FLAT):
        fmt = GeomVertexFormat.get_v3n3c4t2()
        self._vdata = GeomVertexData(name, fmt, Geom.UH_static)
        self._vertex = GeomVertexWriter(self._vdata, "vertex")
        self._normal = GeomVertexWriter(self._vdata, "normal")
        self._color = GeomVertexWriter(self._vdata, "color")
        self._texcoord = GeomVertexWriter(self._vdata, "texcoord")
        self._tris = GeomTriangles(Geom.UH_static)
        self._count = 0
        self.color = color

    # -- lowest level ------------------------------------------------------
    def vert(self, p, n, uv, color=None):
        self._vertex.add_data3(float(p[0]), float(p[1]), float(p[2]))
        self._normal.add_data3(float(n[0]), float(n[1]), float(n[2]))
        c = color or self.color
        self._color.add_data4(float(c[0]), float(c[1]), float(c[2]), float(c[3]))
        self._texcoord.add_data2(float(uv[0]), float(uv[1]))
        index = self._count
        self._count += 1
        return index

    def tri(self, a: int, b: int, c: int) -> None:
        self._tris.add_vertices(a, b, c)

    def quad(self, p0, p1, p2, p3, n=(0.0, 0.0, 1.0), uv=None, color=None) -> None:
        """One quad, points ordered CCW as seen from ``n``.

        ``uv`` is ``None`` (one flat pixel at (0.5, 0.5)), a ``(ll, ur)``
        pair, or four uv pairs.
        """
        if uv is None:
            pairs = _norm_uv(None)
        elif isinstance(uv, tuple) and len(uv) == 2 and not isinstance(uv[0], tuple):
            pairs = [tuple(uv)] * 4
        elif len(uv) == 2:
            (u0, v0), (u1, v1) = uv
            pairs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        else:
            pairs = [tuple(pair) for pair in uv]
        pts = (p0, p1, p2, p3)
        idx = [self.vert(pts[i], n, pairs[i], color) for i in range(4)]
        self.tri(idx[0], idx[1], idx[2])
        self.tri(idx[0], idx[2], idx[3])

    # -- shapes -------------------------------------------------------------
    def slab(self, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float,
             color=None, uv_top=None, uv_bottom=None, uv_side=None) -> None:
        """Axis-aligned slab: ``sx/sy`` half-extents, ``sz`` half-thickness."""
        x0, x1 = cx - sx, cx + sx
        y0, y1 = cy - sy, cy + sy
        z0, z1 = cz - sz, cz + sz
        c = color or self.color
        self.quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
                  (0, 0, 1), uv_top, c)
        self.quad((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0),
                  (0, 0, -1), uv_bottom, c)
        self.quad((x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0),
                  (1, 0, 0), uv_side, c)
        self.quad((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1),
                  (-1, 0, 0), uv_side, c)
        self.quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1),
                  (0, 1, 0), uv_side, c)
        self.quad((x0, y0, z0), (x0, y0, z1), (x1, y0, z1), (x1, y0, z0),
                  (0, -1, 0), uv_side, c)

    def drum(self, cx: float, cy: float, cz: float, radius: float, sides: int,
             height: float, color=None, uv_cap="radial", uv_side=None,
             cap_bottom=True) -> None:
        """N-sided drum: table tops, barrels, bottles, chips.

        ``uv_cap``: ``'radial'`` maps the round cap onto a square texture,
        a tuple paints the cap one flat colour.
        """
        c = color or self.color
        z0, z1 = cz - height / 2, cz + height / 2
        ring = [(cx + radius * math.cos(2 * math.pi * i / sides),
                 cy + radius * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
        cap_top = _radial(cx, cy, radius) if uv_cap == "radial" else _flat(uv_cap)
        cap_low = _flat((0.5, 0.5))

        for i in range(sides):
            x0, y0 = ring[i]
            x1, y1 = ring[(i + 1) % sides]
            nx, ny = (x0 + x1) / 2 - cx, (y0 + y1) / 2 - cy
            self.quad((x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1),
                      (nx, ny, 0), uv_side, c)
            a = self.vert((cx, cy, z1), (0, 0, 1), cap_top(cx, cy), c)
            b = self.vert((x0, y0, z1), (0, 0, 1), cap_top(x0, y0), c)
            d = self.vert((x1, y1, z1), (0, 0, 1), cap_top(x1, y1), c)
            self.tri(a, b, d)
            if cap_bottom:
                a = self.vert((cx, cy, z0), (0, 0, -1), cap_low(cx, cy), c)
                b = self.vert((x1, y1, z0), (0, 0, -1), cap_low(x1, y1), c)
                d = self.vert((x0, y0, z0), (0, 0, -1), cap_low(x0, y0), c)
                self.tri(a, b, d)

    def card(self, cx: float, cy: float, cz: float, sx: float, sy: float,
             sz: float = 0.006, color=None) -> None:
        """A playing card lying flat: face up, whole texture on the top face.

        ``sx/sy`` are half width / half height; the face keeps the 256:358
        aspect, so the uv runs the full 0..1 on top and 1..0 underneath.
        """
        c = color or CARD_COLOR
        self.slab(cx, cy, cz, sx, sy, sz, c,
                  uv_top=((0.0, 0.0), (1.0, 1.0)),
                  uv_bottom=((1.0, 0.0), (0.0, 1.0)),
                  uv_side=(0.02, 0.02))

    # -- output -------------------------------------------------------------
    def node(self, name: str = "") -> GeomNode:
        """Freeze into a GeomNode (call once; further drawing is not shown)."""
        geom = Geom(self._vdata)
        geom.add_primitive(self._tris)
        out = GeomNode(name or "geom")
        out.add_geom(geom)
        return out

    def path(self, name: str = "") -> NodePath:
        """A NodePath wrapper, ready for set_texture / setPos / setHpr."""
        return NodePath(self.node(name))


def make_box(cx, cy, cz, sx, sy, sz, color=FLAT, uv=None) -> GeomNode:
    """Small standalone helper for one textured slab."""
    b = Builder("box", color)
    b.slab(cx, cy, cz, sx, sy, sz, color, uv, uv, uv)
    return b.node("box")
