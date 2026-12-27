"""The saloon: table, room, props and lamplight.

Everything is built from ``poker_geom`` primitives textured by ``poker_art``,
so the room is a few hundred triangles and eight generated PNGs.

Coordinates: Z up, table top at ``z = TABLE_Z`` (1.0), table centred on the
origin, the player sits at ``-y`` and the computer opposite at ``+y``.
"""

from __future__ import annotations

import math

from panda3d.core import AmbientLight, DirectionalLight, NodePath, Texture, Vec4

import poker_art
import poker_geom as pg

TABLE_Z = 1.0
TABLE_R = 1.95
ROOM = 7.0                     # half-width of the room
WALL_H = 5.2
LAMP_Z = 3.30                  # the hanging oil lamp over the felt


def material(name: str, color: tuple, rough: float = 0.8, emit: tuple | None = None):
    """A ``Material`` for the auto-shader, or None when unsupported."""
    try:
        from panda3d.core import Material

        mat = Material(name)
        mat.set_base_color(Vec4(color[0], color[1], color[2], 1))
        mat.set_roughness(rough)
        if emit is not None:
            mat.set_emission(Vec4(emit[0], emit[1], emit[2], 1))
        return mat
    except Exception:                         # pragma: no cover - build dependent
        return None


class Saloon:
    """Builds and owns the static scenery.

    Parameters
    ----------
    base: the ShowBase instance (used for ``attachNewNode`` and textures).
    """

    def __init__(self, base):
        self.base = base
        self.root = base.render
        self.art = poker_art.ensure_assets()

        self._floor()
        self.walls, _ = self._walls()
        self.table, _ = self._table()
        self.bar, self.bottles, self.barrels, self.bench = self._props()
        self.lamp, self.glow = self._lamp()
        self.ambient, self.key = self._lights()

    # ------------------------------------------------------------------------
    def tex(self, path, clamp: bool = False) -> Texture:
        """Load one generated texture with linear filtering."""
        return poker_art.load_texture(self.base.loader, path, clamp)

    def add(self, builder: pg.Builder, name: str, texture: Texture,
            two_sided: bool = False, mat=None) -> "NodePath":
        """Freeze a builder into the scene with one texture on it."""
        node = self.root.attachNewNode(builder.node(name))
        node.set_texture(texture)
        if two_sided:
            node.set_two_sided(True)
        if mat is not None:
            node.set_material(mat)
        return node

    # -- room ---------------------------------------------------------------
    def _floor(self):
        b = pg.Builder("floor", (0.82, 0.76, 0.66, 1))
        b.slab(0, 0, -0.05, ROOM, ROOM, 0.05,
               uv_top=((0, 0), (6, 6)), uv_bottom=(0.5, 0.5), uv_side=(0.5, 0.5))
        return self.add(b, "floor", self.tex(self.art["floor"]))

    def _walls(self):
        b = pg.Builder("walls", (0.88, 0.82, 0.72, 1))
        for cx, cy, sx, sy in ((0, ROOM, ROOM, 0.06), (0, -ROOM, ROOM, 0.06),
                              (-ROOM, 0, 0.06, ROOM), (ROOM, 0, 0.06, ROOM)):
            b.slab(cx, cy, WALL_H / 2, sx, sy, WALL_H / 2)
        b.slab(0, 0, WALL_H + 0.05, ROOM, ROOM, 0.05)     # ceiling
        walls = self.add(b, "walls", self.tex(self.art["plaster"]), two_sided=True)

        b = pg.Builder("poster", (0.92, 0.88, 0.78, 1))
        b.slab(-2.3, ROOM - 0.10, 2.8, 0.9, 0.03, 0.66,
               uv_top=((0, 0), (1, 1)))
        poster = self.add(b, "poster", self.tex(self.art["poster"], clamp=True),
                          two_sided=True)
        return walls, poster

    # -- table -------------------------------------------------------------
    def _table(self):
        """Round saloon table: walnut slab on a turned pedestal."""
        b = pg.Builder("table", (0.72, 0.64, 0.56, 1))
        b.drum(0, 0, TABLE_Z - 0.05, TABLE_R, 14, 0.10, uv_cap="radial")
        b.drum(0, 0, TABLE_Z - 0.30, 0.17, 10, 0.42)        # pedestal
        b.drum(0, 0, 0.07, 0.60, 12, 0.14)                  # base
        for ang in (45, 135, 225, 315):                     # brace feet
            rad = math.radians(ang)
            b.slab(0.45 * math.cos(rad), 0.45 * math.sin(rad), 0.40, 0.05, 0.32, 0.05)
        table = self.add(b, "table", self.tex(self.art["table"]))

        b = pg.Builder("felt", (0.62, 0.7, 0.64, 1))
        b.drum(0, 0, TABLE_Z + 0.012, TABLE_R - 0.32, 26, 0.016,
               uv_cap="radial", cap_bottom=False)
        felt = self.add(b, "felt", self.tex(self.art["felt"], clamp=True))
        return table, felt

    # -- dressing ----------------------------------------------------------
    def _props(self):
        """Bar, bottles, barrels, bench."""
        wood = self.tex(self.art["table"])

        b = pg.Builder("bar", (0.68, 0.58, 0.5, 1))
        b.slab(-5.3, 1.0, 0.62, 0.55, 1.9, 0.62)
        b.slab(-5.3, 1.0, 1.30, 0.70, 2.05, 0.06)
        bar = self.add(b, "bar", wood)

        b = pg.Builder("bottles", (0.36, 0.5, 0.4, 1))
        for bx, by, h in ((-5.3, 0.2, 0.30), (-5.3, 0.75, 0.24), (-5.3, 1.5, 0.34)):
            b.drum(bx, by, 1.36 + h / 2, 0.085, 10, h)
            b.drum(bx, by, 1.36 + h + 0.07, 0.03, 8, 0.14)
        bottles = self.add(b, "bottles", self.tex(self.art["felt"], clamp=True),
                           mat=material("bottle-glass", (0.3, 0.44, 0.36), rough=0.3))

        b = pg.Builder("barrels", (0.64, 0.54, 0.42, 1))
        for bx, by in ((-4.6, -4.8), (-3.6, -5.2)):
            b.drum(bx, by, 0.46, 0.42, 12, 0.92)
        barrels = self.add(b, "barrels", wood)

        b = pg.Builder("bench", (0.6, 0.52, 0.42, 1))
        b.slab(3.3, -0.2, 0.52, 0.30, 1.4, 0.06)
        b.slab(3.3, -1.4, 0.24, 0.07, 0.07, 0.26)
        b.slab(3.3, 1.0, 0.24, 0.07, 0.07, 0.26)
        bench = self.add(b, "bench", wood)
        return bar, bottles, barrels, bench

    def _lamp(self):
        """Tin oil lamp hanging over the felt - the single warm light source."""
        b = pg.Builder("lamp", (0.72, 0.62, 0.42, 1))
        b.drum(0, 0, WALL_H - 0.02, 0.02, 6, WALL_H - LAMP_Z - 0.30)   # chain
        b.drum(0, 0, LAMP_Z + 0.26, 0.34, 12, 0.06, uv_cap=(0.5, 0.5),
               cap_bottom=False)                                          # shade
        b.drum(0, 0, LAMP_Z + 0.02, 0.05, 8, 0.22)                   # stem
        b.drum(0, 0, LAMP_Z - 0.22, 0.11, 10, 0.18)                  # font
        lamp = self.add(b, "lamp", self.tex(self.art["box"], clamp=True))

        b = pg.Builder("glow", (1, 1, 1, 1))
        b.drum(0, 0, LAMP_Z - 0.31, 0.10, 10, 0.004, uv_cap=(0.5, 0.5),
               cap_bottom=False)
        glow = self.add(b, "glow", self.tex(self.art["chip"], clamp=True),
                        mat=material("glow", (1.0, 0.88, 0.66), rough=1.0,
                                     emit=(1.0, 0.8, 0.5)))
        glow.set_light_off()
        return lamp, glow

    # -- light --------------------------------------------------------------
    def _lights(self):
        """A warm key from the lamp plus a wash so the felt stays readable."""
        amb = self.root.attachNewNode(AmbientLight("ambience"))
        amb.set_color(Vec4(0.46, 0.44, 0.42, 1))

        key = self.root.attachNewNode(DirectionalLight("lamp-key"))
        key.setPos(-1.6, 2.4, LAMP_Z + 1.2)
        key.set_color(Vec4(0.92, 0.8, 0.62, 1))

        self.root.set_light(amb)
        self.root.set_light(key)
        return amb, key
