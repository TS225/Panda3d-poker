"""Cards, deck and chips on the felt - and the little animations between them.

One ``GeomNode`` per card (so every card carries its own face texture), moved
with ``setPos`` / ``setHpr``. Motion is a plain list of tweens stepped by
``poker_table.TableTop.drive``: one tween step is 1/60 s, so the moves finish
in a predictable number of frames even when ``taskMgr.step()`` outruns the
wall clock in a headless test.

Table coordinates come from :mod:`poker_props`: Z up, felt top at
``TABLE_Z + FELT_TOP``, player at ``-y``, computer at ``+y``.

Your five slots are printed on the felt too: a number plaque above each card
and a Keep / Draw plate under it (:attr:`TableTop.marks`, flipped by
:meth:`toggle_mark`). Those plates are not ``nodes``, so ``clear_cards`` leaves
them on the table and only resets the marks.
"""

from __future__ import annotations

from panda3d.core import NodePath, Texture

import poker_art
import poker_geom as pg
import poker_props
import poker_sfx

CARD_SX = 0.112                  # half width
CARD_SY = 0.156                  # half height (keeps the 256:358 card aspect)
CARD_SZ = 0.004
FELT_TOP = poker_props.TABLE_Z + 0.020
CARD_Z = FELT_TOP + CARD_SZ + 0.001
PLATE_Z = FELT_TOP + 0.0015     # paper printed flat on the felt, under the cards

#: the printed plaque above each of your cards: its slot number
NUM_S = 0.055                   # square plaque, half side in world units
NUM_OFF = 0.245                # from the card centre, toward the far edge
#: and the plate under it: what that card is going to do
STATUS_SX = 0.047
STATUS_SY = 0.020
STATUS_OFF = 0.212

DECK_AT = (1.10, 0.22)           # the pack sitting on the felt
BOX_AT = (1.42, -0.18)           # its paste box, lying open

#: five slots per seat. Every card lies flat at the same angle (heading 0):
#: squared up like a real hand, so both rows read cleanly under this camera.
PLAYER_SLOTS = [(-0.672 + 0.336 * i, -1.16, 0.0) for i in range(5)]
COMPUTER_SLOTS = [(-0.672 + 0.336 * i, 1.22, 0.0) for i in range(5)]

STACK_Z = 0.0
CHIP_R = 0.085
CHIP_H = 0.014
#: chip colours, bottom to top - clay reds, then blues, then whites
CHIP_COLORS = [(0.72, 0.24, 0.22, 1), (0.30, 0.42, 0.66, 1), (0.82, 0.8, 0.78, 1)]


def slot_xy(seat_index: int, slot: int) -> tuple[float, float, float]:
    """Where a card belongs: ``seat_index`` 0 is the player, 1 the computer."""
    return (PLAYER_SLOTS if seat_index == 0 else COMPUTER_SLOTS)[slot]


class TableTop:
    """Owns everything that is dealt, pushed or gathered on the felt.

    Parameters
    ----------
    base: the ShowBase instance.
    saloon: a built :class:`poker_props.Saloon` (for its textures/heights).
    """

    def __init__(self, base, saloon: poker_props.Saloon) -> None:
        self.base = base
        self.saloon = saloon
        self.art = saloon.art

        self.back = self._texture(self.art["back"], clamp=True)
        self.chip_tex = self._texture(self.art["chip"], clamp=True)
        self.faces: dict[tuple[int, int], Texture] = {}

        self.pack = self._pack()
        self._paste_box()
        self.nodes: dict[tuple[int, int], NodePath] = {}   # (seat, slot) -> card
        self.card_of: dict[tuple[int, int], object] = {}   # (seat, slot) -> the card
        self.up: dict[tuple[int, int], bool] = {}         # face up, or back showing
        self.stacks: dict[str, NodePath] = {}
        self.tweens: list[dict] = []
        self.sfx = poker_sfx.ensure_sfx()
        # Opened once here, so the first card does not wait on a file and the game
        # can say how much of its sound it really got. Panda3D answers a name it
        # cannot open with a placeholder that plays nothing and raises nothing, so
        # a table whose clips were refused looks quiet rather than broken - which is
        # what the player reported, and this line is how a release is told apart.
        self.clips: dict[str, object] = {name: poker_sfx.load_clip(self.base.loader, path)
                                         for name, path in self.sfx.items()}
        self.sfx_missing = [name for name, clip in self.clips.items() if clip is None]
        missing = ", missing " + " ".join(self.sfx_missing) if self.sfx_missing else ""
        poker_sfx.report("POKER SFX: %d of %d clips open%s, from %s, through %s"
                         % (len(self.clips) - len(self.sfx_missing), len(self.clips),
                            missing, self.sfx["slide"].parent,
                            poker_sfx.device_name(self.base)))

        # Your five slots are printed on the felt: a number above each card
        # (1..5, the quantity to draw when you play by automatic choice) and a
        # Keep / Draw plate under it, which is what a mouse click on the card
        # flips. The plates live here, not in ``nodes``, so ``clear_cards``
        # never sweeps them away - only the marks are reset.
        self.num_tex = [self._texture(self.art[f"num{n}"], clamp=True)
                        for n in range(1, 6)]
        self.plate_tex = {"keep": self._texture(self.art["status_keep"], clamp=True),
                          "draw": self._texture(self.art["status_draw"], clamp=True)}
        self.num_plates = [self._plate(f"num{slot}", x, y + NUM_OFF, NUM_S, NUM_S,
                                       self.num_tex[slot])
                           for slot, (x, y, _) in enumerate(PLAYER_SLOTS)]
        self.status_plates = [self._plate(f"status{slot}", x, y - STATUS_OFF,
                                         STATUS_SX, STATUS_SY,
                                         self.plate_tex["keep"])
                              for slot, (x, y, _) in enumerate(PLAYER_SLOTS)]
        #: one mark per slot: False keeps the card, True draws a new one
        self.marks = [False] * 5

    # ------------------------------------------------------------------ sound
    def play(self, name: str) -> None:
        """One of the generated card-handling clicks."""
        clip = self.clips.get(name)
        if clip is not None:
            clip.play()

    # ---------------------------------------------------------------- motion
    def add_tween(self, apply, dur: float, on_end=None, node=None) -> None:
        """Register ``apply(u)`` for ``u`` in 0..1 over ``dur`` seconds.

        ``node`` marks which scene node the move belongs to, so it can be
        cancelled if that node is swept away mid-flight (see ``cancel``).
        """
        self.tweens.append({"apply": apply, "dur": max(dur, 1e-3),
                            "t": 0.0, "on_end": on_end, "node": node})

    def cancel(self, node: NodePath) -> int:
        """Drop every pending move that belongs to ``node``."""
        keep = [move for move in self.tweens if move["node"] is not node]
        dropped = len(self.tweens) - len(keep)
        self.tweens[:] = keep
        return dropped

    def drive(self, task=None, step: float = 1.0 / 60.0):
        """Advance every tween by one frame. Used as a taskMgr task."""
        finished = []
        for move in self.tweens:
            move["t"] += step
            u = min(1.0, move["t"] / move["dur"])
            try:
                move["apply"](u)
            except AssertionError:            # the node was detached mid-move
                finished.append(move)
                continue
            if u >= 1.0:
                finished.append(move)
        for move in finished:
            self.tweens.remove(move)
            if move["on_end"] is not None:
                move["on_end"]()
        if task is None:
            return None
        return task.cont

    # -------------------------------------------------------------- textures
    def _texture(self, path, clamp: bool = False) -> Texture:
        return poker_art.load_texture(self.base.loader, path, clamp)

    def face_texture(self, card) -> Texture:
        """Cache one texture per rank/suit - at most 52 loaded."""
        key = (card.rank, card.suit)
        texture = self.faces.get(key)
        if texture is None:
            texture = self._texture(poker_art.card_face(card.rank, card.suit),
                                    clamp=True)
            self.faces[key] = texture
        return texture

    # ------------------------------------------------------------- the pack
    def _pack(self) -> NodePath:
        """The deck as one block: back on top, paper edge all round."""
        b = pg.Builder("pack", pg.CARD_COLOR)
        b.card(DECK_AT[0], DECK_AT[1], FELT_TOP + 0.018, CARD_SX, CARD_SY, 0.018)
        node = self.base.render.attachNewNode(b.node("pack"))
        node.set_texture(self.back)
        return node

    def _plate(self, name: str, cx: float, cy: float, sx: float, sy: float,
               texture) -> NodePath:
        """One printed plate lying flat on the felt, whole texture on top."""
        b = pg.Builder(name, pg.CARD_COLOR)
        b.slab(cx, cy, PLATE_Z, sx, sy, 0.0015, pg.CARD_COLOR,
               uv_top=((0.0, 0.0), (1.0, 1.0)),
               uv_bottom=((1.0, 0.0), (0.0, 1.0)), uv_side=(0.02, 0.02))
        node = self.base.render.attachNewNode(b.node(name))
        node.set_texture(texture)
        return node

    def _paste_box(self) -> NodePath:
        """The open carton the pack lives in, tipped beside it."""
        b = pg.Builder("box", (0.72, 0.6, 0.5, 1))
        bx, by = BOX_AT
        b.slab(bx, by, FELT_TOP + 0.003, 0.13, 0.18, 0.003)          # tray floor
        for (sx, sy, ox, oy) in ((0.13, 0.006, 0, 0.18), (0.13, 0.006, 0, -0.18),
                                 (0.006, 0.18, 0.13, 0), (0.006, 0.18, -0.13, 0)):
            b.slab(bx + ox, by + oy, FELT_TOP + 0.023, sx, sy, 0.020)
        node = self.base.render.attachNewNode(b.node("box"))
        node.set_texture(self._texture(self.art["box"], clamp=True))
        node.set_two_sided(True)
        return node

    # ---------------------------------------------------------------- cards
    def new_card(self, seat_index: int, slot: int, card) -> NodePath:
        """Build one card at the pack, face down, ready to be slid out."""
        key = (seat_index, slot)
        b = pg.Builder(f"card{seat_index}{slot}", pg.CARD_COLOR)
        b.card(0, 0, 0, CARD_SX, CARD_SY, CARD_SZ)
        node = self.base.render.attachNewNode(b.node("card"))
        node.set_texture(self.back)
        node.setPos(DECK_AT[0], DECK_AT[1], CARD_Z)
        node.setHpr(0, 0, 0)
        self.nodes[key] = node
        self.card_of[key] = card
        self.up[key] = False                        # back showing to start with
        return node

    def deal(self, seat_index: int, slot: int, card,
             face_up: bool = True) -> None:
        """Slide a card from the pack into its slot.

        ``face_up`` says whether it is turned over as it lands: each seat plays
        its own cards face up, the banker keeps his face down until the
        showdown (:meth:`reveal`).
        """
        node = self.new_card(seat_index, slot, card)
        key = (seat_index, slot)
        x, y, heading = slot_xy(*key)
        self.play("slide")
        self.add_tween(
            lambda u, n=node: n.setPos(DECK_AT[0] + (x - DECK_AT[0]) * u,
                                      DECK_AT[1] + (y - DECK_AT[1]) * u,
                                      CARD_Z + 0.06 * (1.0 - u)),
            0.34, node=node,
            on_end=lambda n=node, h=heading: n.setHpr(0, 0, h),
        )
        if face_up:
            self.add_tween(lambda u, n=node, c=card: self._show(n, c, u >= 0.5),
                           0.34, node=node)
        self.up[key] = face_up
        self.add_tween(lambda u: None, 0.40,
                       on_end=lambda: self.play("snap"))

    def _show(self, node: NodePath, card, done: bool) -> None:
        """Put the right picture on a card: its back, or its face."""
        node.set_texture(self.back if not done else self.face_texture(card))

    def reveal(self, seat_index: int, slot: int) -> None:
        """Turn a face-down card up so the player can see what it was.

        The card is pitched one full turn about its side edge and the picture
        is swapped at the halfway point, so it lands flat again at heading 0,
        right side up.
        """
        key = (seat_index, slot)
        if key not in self.nodes or self.up.get(key):
            return                                # gone, or already face up
        node = self.nodes[key]
        face = self.face_texture(self.card_of[key])
        x, y, heading = slot_xy(*key)
        self.play("slide")
        self.add_tween(
            lambda u, n=node, h=heading: (
                n.setHpr(0, 360.0 * u, h),
                n.setPos(x, y, CARD_Z + 0.07 * (1.0 - abs(1.0 - 2.0 * u))),
                n.set_texture(face if u > 0.5 else self.back)),
            0.5, node=node,
            on_end=lambda n=node, f=face: (n.setHpr(0, 0, 0), n.set_texture(f)))
        self.up[key] = True

    def reveal_all(self, seat_index: int) -> None:
        """Showdown: turn up every card that seat has still on the felt."""
        for slot in range(5):
            self.reveal(seat_index, slot)

    def discard(self, seat_index: int, slot: int) -> None:
        """Sweep a played card off the felt and destroy its node."""
        key = (seat_index, slot)
        node = self.nodes.pop(key)
        self.up.pop(key, None)
        self.card_of.pop(key, None)
        self.cancel(node)
        self.play("riffle")
        def sweep(u: float, n=node) -> None:
            n.setPos(DECK_AT[0] + (0.30 * u), DECK_AT[1] + (0.34 * u),
                     CARD_Z + 0.05 * u)
            if u >= 1.0:
                n.remove_node()
        self.add_tween(sweep, 0.36, node=node)

    def square_up(self) -> None:
        """The little tap that ends a deal: the pack settles."""
        self.play("riffle")
        self.add_tween(lambda u, n=self.pack:
                       n.setPos(DECK_AT[0], DECK_AT[1], FELT_TOP + 0.018 + 0.03 * (1 - u)),
                       0.18, node=self.pack)

    # ------------------------------------------------------------- marks
    def set_mark(self, slot: int, draw: bool) -> bool:
        """Mark one of your slots: keep that card, or throw it away."""
        if not 0 <= slot < len(self.marks):
            return False
        self.marks[slot] = bool(draw)
        self.status_plates[slot].set_texture(self.plate_tex["draw" if draw else "keep"])
        return True

    def toggle_mark(self, slot: int) -> bool:
        """Flip one mark - a click on the card, or on its plate."""
        if not 0 <= slot < len(self.marks):
            return False
        return self.set_mark(slot, not self.marks[slot])

    def marked_slots(self) -> list[int]:
        """The slots you have marked to draw, low to high."""
        return [slot for slot, draw in enumerate(self.marks) if draw]

    def reset_marks(self) -> None:
        """Every plate back to KEEP for the next hand."""
        for slot in range(len(self.marks)):
            self.set_mark(slot, False)

    # ---------------------------------------------------------------- chips
    def stack(self, key: str, cx: float, cy: float, count: int,
              radius: float = CHIP_R) -> None:
        """(Re)build one chip stack. ``count`` is chips, not cash."""
        old = self.stacks.pop(key, None)
        if old is not None:
            old.remove_node()
        count = max(0, min(count, 18))
        if count == 0:
            return
        b = pg.Builder(f"stack_{key}", CHIP_COLORS[0])
        for i in range(count):
            color = CHIP_COLORS[min(i // 5, len(CHIP_COLORS) - 1)]
            b.drum(cx, cy, STACK_Z + CHIP_H * (i + 0.5), radius, 12, CHIP_H * 0.92,
                   color=color, uv_cap="radial")
        node = self.base.render.attachNewNode(b.node("stack"))
        node.set_texture(self.chip_tex)
        self.stacks[key] = node

    def show_cash(self, seat_index: int, cash: int) -> None:
        """A seat's stack, one chip per 25 in cash (capped so it stays sane)."""
        cx, cy = (-1.42, -1.58) if seat_index == 0 else (1.42, 1.58)
        self.stack(f"cash{seat_index}", cx, cy, round(cash / 25))

    def show_pot(self, pot: int) -> None:
        """The pot in the middle of the felt."""
        self.play("chip")
        self.stack("pot", -0.02, 0.06, max(0, pot // 10))

    def sweep_pot(self) -> None:
        """Gather the pot chips for the showdown."""
        self.play("pot")
        old = self.stacks.pop("pot", None)
        if old is not None:
            old.remove_node()

    def clear_cards(self) -> None:
        """Sweep every card off the felt - the table is bare for the next hand."""
        for key, node in list(self.nodes.items()):
            self.cancel(node)
            node.remove_node()
        self.nodes.clear()
        self.card_of.clear()
        self.up.clear()
        self.reset_marks()
        self.play("riffle")

    # ----------------------------------------------------------- highlighting
    def lift_winner(self, seat_index: int) -> None:
        """Raise the winner's row a little, and let it settle back."""
        keys = [(seat_index, slot) for slot in range(5) if (seat_index, slot) in self.nodes]
        for key in keys:
            node = self.nodes[key]
            x, y, heading = slot_xy(*key)
            # x and y are bound as defaults, not closed over: a plain closure
            # would read the *last* slot in the loop when the tween runs, and
            # the whole row would slide together onto one card's spot.
            self.add_tween(lambda u, n=node, z=CARD_Z, x=x, y=y: n.setPos(
                x, y, z + 0.09 * (1.0 - abs(1.0 - 2.0 * u))), 0.6, node=node)
