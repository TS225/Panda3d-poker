"""Two-player poker at a saloon table - you against the banker.

Run it with::

    p3dgame poker            # from anywhere
    python poker_v1.py       # or straight into this folder

Five-card draw, ante ten, both seats start with 500 chips and no bet or raise
may be larger than 100 (:mod:`poker_rules` holds those rules and the hand
evaluation). The hand cycle runs for as long as you keep the window open: press
Esc (or ``q``) to leave the saloon, and the final cash is printed.

Your five cards sit in the near row turned face up; the banker's five sit further
up the felt, showing their backs until the showdown (:mod:`poker_table` also keeps
the banker's policy: he bets on what he is holding). The numbers in front of you
are fixed: 1 to 5 are the raise steps, 6 is the passive action (call, or keep all
at the draw) and 7 folds, so the same key always means the same kind of play.

At the draw you may play in one of two ways, switched with key ``8`` or one click
on the mode plate: **auto** takes a quantity from keys 1-5 (the logical choice -
the weakest cards go), **manual** lets you click each of your cards on the felt to
mark it DRAW or KEEP and then commit with the Go plate, which is better when you
want a specific card gone and are ready to risk it.

The picture is built from :mod:`poker_geom` primitives textured by
:mod:`poker_art`, the felt furniture comes from :mod:`poker_props`, cards and
chips are staged by :mod:`poker_table` - which also prints your five slot numbers
and their Keep / Draw plaques on the felt - and the banker's banter, plus the
three replies you can answer with, lives in :mod:`poker_chatter`.
"""

from __future__ import annotations

import math
import random

from panda3d.core import GeomNode, TextNode, Vec3
from direct.gui.DirectGui import OnscreenText
from direct.showbase.ShowBase import ShowBase

import poker_chatter
import poker_geom as pg
import poker_props
import poker_rules as R
import poker_table

CARD_DELAY = 0.13          # spacing between the deals
TURN_DELAY = 1.05          # pause between betting actions
HAND_GAP = 2.30            # pause before the next hand

REPLY_X = (-0.95, 0.0, 0.95)
REPLY_Y = -0.24          # row of answers to the banker's talk, under the GO button
MODE_Y = -0.33           # the draw-mode plate, under the GO button
ACTION_Y = -0.42         # row of betting / draw choices, just clear of your cards
EXIT_Y = 0.92            # the way out of the saloon, upper-left corner. It is high
                         # on purpose: the hand projects across the lower left of the
                         # felt, and a plate over a card swallows the click that would
                         # mark that card for the draw.
HUD_A_Y = 0.78           # the two ledger lines, read under the exit plate: the plate
HUD_B_Y = 0.71           # holds 0.85..0.99, so the lines stop before it
BUBBLE_Y = 0.62
ECHO_Y = 0.26            # your last choice, echoed above the answer row
BUBBLE_WRAP = 60         # letters across one strip of talk, by these fonts
ECHO_WRAP = 76
REPLY_WRAP = 32
HINT_WRAP = 72
BUBBLE_SCALE = 0.06
ECHO_SCALE = 0.055
OPTION_SCALE = 0.065     # betting row, big enough to read at a glance
DRAW_SCALE = 0.06
MODE_SCALE = 0.05
REPLY_SCALE = 0.045
PASSIVE_KEY = 6          # call / check / keep all: the safe action
FOLD_KEY = 7             # gives up the hand
MODE_KEY = 8             # switches auto draw <-> manual draw
OPTION_KEYS = tuple(str(n) for n in range(1, FOLD_KEY + 1)) + (MODE_KEY,)
OPTION_SPAN = 2.86       # width an option row may take across the felt
CHAR_W = 0.50            # how wide one character is, in aspect2d units
EDGE_PAD = 0.90          # how near the window edge a plate may reach (NDC)

# The Go button: a decorated plate lying on the felt, on the centre line in the
# middle band of the table, with the pot just behind it and your cards below it.
# It is table geometry rather than a Direct widget, because this Panda build pins
# Direct widgets to the vertical centre of the window and would not put the button
# on the table at all. The ink is laid on top of it in ``aspect2d``, which is drawn
# after the scene, so nothing the button covers can hide its own words.
GO_AT = (0.0, -0.22)           # on the centre line, between the pot and your cards
GO_HALF_X = 0.32               # half extent on the felt, in world units
GO_HALF_Y = 0.16
GO_LIFT = 0.008                # the plate stands proud of the printed paper
GO_INSET = 0.020               # the bevel band between the rim and the face
GO_CHAMFER = 0.30              # how much of each corner is cut
GO_LABEL_DY = 0.026            # where the ink sits on the plate, in window coords
GO_TEXT_DY = -0.012
GO_LABEL_SCALE = 0.046
GO_TEXT_SCALE = 0.032
GO_WRAP = 16                   # letters across the line under "GO"
GO_RIM = (0.055, 0.048, 0.038, 1)
GO_FACE = (0.165, 0.135, 0.105, 1)
GO_HILITE = (0.36, 0.29, 0.19, 1)
GO_INK = (1.0, 0.94, 0.72, 1)
GO_PRESSED = 0.70              # the plate reads darker while the press is held


class PokerGame(ShowBase):
    """The window, the betting loop and the talk at the table."""

    def __init__(self, window_type: str = "onscreen") -> None:
        super().__init__(windowType=window_type)
        self.render.set_shader_auto()
        self.disableMouse()
        if self.camera is not None:            # no camera without a window
            self.camera.setPos(0.0, -3.30, 3.02)
            self.camera.setHpr(0.0, -32.0, 0.0)

        self.rng = random.Random()
        # Drive hands its wallet in through `START_CASH`, so the player's seat
        # holds the money they actually brought to the table - the seat's stack
        # is that amount, not the rules module's default, which was read before
        # Drive could raise it. The Banker keeps the house's own stake, so a
        # player who came with a lot still has someone to win it from.
        self.seats = [R.Seat("You", cash=R.START_CASH), R.Seat("Banker")]
        self.player, self.computer = self.seats
        # With nothing to ante the table plays for the hands instead of for
        # chips: no money moves, and the result is the tally of hands.
        self.no_bets = R.ANTE == 0 or self.player.cash < R.ANTE
        self.won = self.lost = self.tied = 0
        self.hand_no = 0
        self.hand: R.Hand | None = None
        self.dealt: dict[tuple[int, int], R.Card] = {}
        self.finished = False
        self.awaiting: str | None = None      # what the keys answer now
        self.draw_mode = "auto"               # auto = quantity, manual = click
        self.turn_pending = False             # a betting step is already queued
        self.hand_pending = False             # the next deal is already queued

        self.saloon = poker_props.Saloon(self)
        self.table = poker_table.TableTop(self, self.saloon)
        self.chatter = poker_chatter.Chatter()
        self.taskMgr.add(self.table.drive, "tweens")

        # The talk sheet over the table. OnscreenText, not DirectLabel: this
        # Panda build pins every Direct widget to the vertical centre of the
        # window (pos y is ignored), while OnscreenText goes where it is told.
        # Light ink on a near-black backing: the felt behind it is mid-green,
        # so the plate has to be solid or the text reads as mush.
        self.hud_a = self._sheet(-1.28, HUD_A_Y, "", 0.066, 0, TextNode.ALeft)
        self.hud_b = self._sheet(-1.28, HUD_B_Y, "", 0.058, 0, TextNode.ALeft)
        self.bubble = self._sheet(0.0, BUBBLE_Y, "Banker: ", BUBBLE_SCALE,
                                  BUBBLE_WRAP)
        self.echo = self._sheet(0.0, ECHO_Y, "", ECHO_SCALE, ECHO_WRAP)

        self.action_row: list = []
        self.reply_row: list = []
        self.mode_row: list = []
        self.live_options: list[tuple[int, str, int]] = []
        self.reply_lines: tuple[str, ...] = ()
        self.zones: list[tuple[float, float, float, float, object]] = []
        self.exit_row: list = []              # the way out, never taken off
        # its click area, kept through a clear_sheet
        self.exit_zone: tuple | None = None
        # the plate in the middle of the table, on the sheet all the time
        self.go_row: list = []
        self.go_zone: tuple | None = None
        self.go_plate = None
        self.go_state_text = ""
        self.go_pressed = False
        self.bubble_text = ""
        self.echo_text = ""
        self.accept("escape", self.quit_game)
        self.accept("q", self.quit_game)
        self.accept("mouse1", self.on_mouse)
        self.build_go_button()
        self.new_hand()
        self.paint_exit()

    # ---------------------------------------------------------------- talk ---
    def say(self, event: str, **fmt) -> str:
        """Put one line of banker talk on the sheet; offer answers if any."""
        text = self.chatter.line(event, **fmt)
        if text:
            self.set_bubble(f"Banker: {text}")
        self.offer_replies(event)
        return text

    def set_bubble(self, text: str) -> None:
        self.bubble_text = text
        self.bubble.setText(text)

    def set_echo(self, text: str) -> None:
        self.echo_text = text
        self.echo.setText(text)

    def reply(self, line: str) -> None:
        """Echo what you answered with, and tap the table for it."""
        self.set_echo(f"You: {line}")
        self.table.play("talk")

    def offer_replies(self, event: str) -> None:
        """Three text answers to the banker's last line, keyed 1, 2, 3."""
        self.reply_lines = self.chatter.options(event)
        self.awaiting = "reply"
        self.clear_row(self.action_row)
        self.clear_row(self.mode_row)
        self.clear_row(self.reply_row)
        self._clear_zones()
        lines = self.reply_lines[:len(REPLY_X)]
        self._row(self.reply_row, [f"{index + 1}  {line}"
                                   for index, line in enumerate(lines)],
                  [lambda number=index: self.choose_reply(event, number)
                   for index in range(len(lines))],
                  REPLY_Y, REPLY_SCALE, REPLY_WRAP, list(REPLY_X))
        self.paint_go()

    def choose_reply(self, event: str, index: int) -> None:
        """Keys 1/2/3 answer the options that are on the sheet."""
        if self.awaiting != "reply" or not 0 <= index < len(self.reply_lines):
            return
        self.awaiting = None
        self.clear_row(self.reply_row)
        self.reply(self.reply_lines[index])

    # ----------------------------------------------------------- the sheet ---
    def _sheet(self, x: float, y: float, text: str, scale: float,
               wrap: int = 0, align=TextNode.ACenter, fg=None,
               bg: bool = True) -> OnscreenText:
        """One centred strip of talk over the felt, on a dark backing.

        ``wrap`` is a count of characters: TextNode's own wordwrap counts
        font units, which is nothing like the number of letters wanted, so
        lines are broken here instead. The plate in the middle of the table is
        already solid, so its ink is laid on it without a backing.
        """
        sheet = OnscreenText(text=self._wrap(text, wrap), pos=Vec3(x, y, 0.0),
                             scale=scale, fg=fg or (1.0, 0.98, 0.92, 1), align=align,
                             parent=self.aspect2d,
                             shadow=(0.024, -0.024, 0, 1))
        if bg:
            sheet.setBg((0.04, 0.035, 0.025, 0.82))
        return sheet

    def _wrap(self, text: str, width: int) -> str:
        """Break a line of talk at word boundaries, ``width`` letters across."""
        if not width or len(text) <= width:
            return text
        lines, current = [], ""
        for word in text.split():
            if current and len(current) + 1 + len(word) > width:
                lines.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            lines.append(current)
        return "\n".join(lines)

    def _strip(self, row: list, x: float, y: float, text: str, scale: float,
               wrap: int = 0, align=TextNode.ACenter, fg=None,
               bg: bool = True) -> None:
        """Put one strip in ``row`` so ``clear_row`` can take it off again."""
        row.append(self._sheet(x, y, text, scale, wrap, align, fg, bg))

    def edge(self) -> float:
        """How far out a plate may sit, in the aspect2d units the GUI uses.

        ``aspect2d`` pins y to -1..1 and lets x follow the window, so one
        unit is not the same distance at 500 wide as at 1280. Nothing here
        hard-codes an x that was counted once: rows and plates are measured
        against this edge.
        """
        return EDGE_PAD / self.aspect2d.getScale()[0]

    def row_fit(self, texts: list[str], scale: float, wrap: int = 0) -> tuple:
        """The size and span a row of labels may actually take.

        A window is only a few characters wider at 1280 than at 640, so a
        six-choice row cannot be as fat at both: the row takes the largest
        size off a short ladder whose widest label clears its neighbours and
        whose ends stay off the edge of the felt. A character is about
        ``CHAR_W * scale`` aspect2d units wide.
        """
        count = len(texts)
        widest = max(len(text) if not wrap else min(len(text), wrap)
                     for text in texts)
        edge = self.edge()
        for size in (scale, DRAW_SCALE, 0.05, 0.045, 0.04, 0.035):
            label = CHAR_W * size * widest
            if count == 1:
                if label / 2 <= edge:
                    return size, 1.20
                continue
            for span in (OPTION_SPAN, 2.6, 2.4, 2.2, 2.0, 1.8):
                step = span / (count - 1)
                if label + 0.14 <= step and span / 2 + label / 2 <= edge:
                    return size, span
        return 0.035, 1.8

    def plate_fit(self, text: str, other: str) -> tuple:
        """Where the plates at the draw hang, and how big their letters are.

        The mode plate starts at the left edge of the safe felt and the Go
        plate ends at the right, and the long one - the explanation of the
        draw - is given a font small enough to fit two lines however narrow
        the window is. Returns the edge, the font, and one line's letters.
        """
        edge = self.edge()
        # the other plate's whole label, not its longest word: the room is the gap
        # between the two plates, so it has to be measured with the strip that is
        # actually drawn there. Measuring a single word made the room too big, and a
        # long draw explanation then ran under the Go plate and ate its clicks.
        other_box = CHAR_W * MODE_SCALE * len(other)
        room = 2 * edge - other_box - 0.30          # the gap between plates
        scale = max(min(MODE_SCALE, 2 * room / (CHAR_W * len(text))), 0.036)
        return edge, scale, max(18, int(room / (CHAR_W * scale)))

    def _row(self, row: list, texts: list[str], commands, y: float,
             scale: float, wrap: int = 0, xs=None) -> None:
        """A row of numbered strips, each with the click zone under its number."""
        count = len(texts)
        if xs is None:
            scale, span = self.row_fit(texts, scale, wrap)
            step = span / (count - 1) if count > 1 else 0.0
            xs = ([-span / 2 + index * step for index in range(count)]
                  if count > 1 else [0.0])
        span = (xs[1] - xs[0]) if count > 1 else 1.20
        for x, text, command in zip(xs, texts, commands):
            self._strip(row, x, y, text, scale, wrap)
            self.zones.append((x - span / 2, x + span / 2, y - 0.06, y + 0.06,
                               command))

    def _button(self, row: list, x: float, y: float, text: str, command,
                scale: float = MODE_SCALE, align=TextNode.ALeft,
                wrap: int = 0) -> None:
        """A named plate you can click as well as press a key for.

        The click zone is that plate's own text box, measured from its lines
        - the plates say different things, at different lengths.
        """
        self._strip(row, x, y, text, scale, wrap, align)
        lines = self._wrap(text, wrap).split("\n")
        box = CHAR_W * scale * max(len(line) for line in lines)
        reach = 0.07 + 0.11 * (len(lines) - 1)
        if align == TextNode.ALeft:
            self.zones.append((x - 0.05, x + box, y - 0.07, y + reach,
                               command))
        else:
            self.zones.append((x - box, x + 0.05, y - 0.07, y + reach,
                               command))

    # --------------------------------------------------------- the Go button ---
    def go_plate_top(self) -> float:
        """The height of the plate's face above the felt."""
        return poker_table.FELT_TOP + GO_LIFT

    def go_bounds(self) -> tuple:
        """The plate's rectangle in window coords: left, right, low, high.

        The corners are projected through the camera rather than read off a
        hard-coded box: the plate is on the table, so what it covers on screen
        is whatever the window and the lens say at the moment.
        """
        corners = [self.ndc_of(GO_AT[0] + sx, GO_AT[1] + sy, self.go_plate_top())
                   for sx in (-GO_HALF_X, GO_HALF_X) for sy in (-GO_HALF_Y, GO_HALF_Y)]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        return (min(xs), max(xs), min(ys), max(ys))

    def go_centre(self) -> tuple:
        """The middle of the button in window coords, for the click hit-test."""
        return self.ndc_of(GO_AT[0], GO_AT[1], self.go_plate_top())

    def _go_plate_geom(self) -> GeomNode:
        """The decorated plate: chamfered rim, bevel band, inner face, a thin skirt.

        Points are ordered counter-clockwise as seen from above, which is how the
        camera looks down at the felt. The far side of the bevel catches the light.
        """
        half_x, half_y = GO_HALF_X, GO_HALF_Y
        cut = GO_CHAMFER * half_y
        ring = [(-half_x + cut, -half_y), (half_x - cut, -half_y),
                (half_x, -half_y + cut), (half_x, half_y - cut),
                (half_x - cut, half_y), (-half_x + cut, half_y),
                (-half_x, half_y - cut), (-half_x, -half_y + cut)]
        inner = [((half_x - GO_INSET) * x / half_x, (half_y - GO_INSET) * y / half_y)
                 for x, y in ring]
        count = len(ring)
        b = pg.Builder("go_plate", GO_RIM)
        for i, (x0, y0) in enumerate(ring):
            x1, y1 = ring[(i + 1) % count]
            xi1, yi1 = inner[(i + 1) % count]
            xi0, yi0 = inner[i]
            color = GO_HILITE if (y0 + y1) / 2 > half_y * 0.5 else GO_RIM
            b.quad((x0, y0, 0.0), (x1, y1, 0.0), (xi1, yi1, 0.0), (xi0, yi0, 0.0),
                   (0.0, 0.0, 1.0), None, color)
            # the side of the plate, so it reads as something standing on the felt
            dx, dy = x1 - x0, y1 - y0
            length = (dx * dx + dy * dy) ** 0.5
            if length > 0.0:
                side = (dy / length, -dx / length, 0.0)
                b.quad((x0, y0, 0.0), (x1, y1, 0.0), (x1, y1, -GO_LIFT),
                       (x0, y0, -GO_LIFT), side, None, GO_RIM)
        face = [b.vert((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.5, 0.5), GO_FACE)
                for _ in range(count)]
        for i, (x0, y0) in enumerate(inner):
            x1, y1 = inner[(i + 1) % count]
            b.tri(face[i],
                  b.vert((x0, y0, 0.0), (0.0, 0.0, 1.0), (0.5, 0.5), GO_FACE),
                  b.vert((x1, y1, 0.0), (0.0, 0.0, 1.0), (0.5, 0.5), GO_FACE))
        return b.node("go_plate")

    def build_go_button(self) -> None:
        """Build the button once: the plate on the felt, its ink, its own click area.

        It is never taken off the sheet, so the plate, the ink and the area are kept
        apart from the rows, which ``clear_sheet`` rebuilds every turn.
        """
        self.go_plate = self.render.attachNewNode(self._go_plate_geom())
        self.go_plate.setPos(GO_AT[0], GO_AT[1], self.go_plate_top())
        self._strip(self.go_row, 0.0, 0.0, "GO", GO_LABEL_SCALE,
                    0, TextNode.ACenter, GO_INK, False)
        self.go_label = self.go_row[-1]
        self._strip(self.go_row, 0.0, 0.0, "", GO_TEXT_SCALE, GO_WRAP,
                    TextNode.ACenter, GO_INK, False)
        self.go_state = self.go_row[-1]
        self.go_zone = [0.0, 0.0, 0.0, 0.0, self.press_go]
        self.paint_go()

    def go_hint(self) -> str:
        """What the button does at this moment, in the words on its lower half."""
        if self.finished:
            return "hand over"
        if self.awaiting == "draw":
            if self.draw_mode == "manual":
                return "deal the marked cards"
            return "draw the weakest cards"
        if self.turn_pending:
            return "the banker is acting"
        if self.hand_pending:
            return "the next hand is dealing"
        return "wait for your turn"

    def set_go_state(self, text: str) -> None:
        self.go_state_text = text
        self.go_state.setText(text)

    def paint_go(self) -> None:
        """Say on the button what pressing it would do now, and re-lay its ink.

        The plate is part of the table, so the words are laid over it in
        ``aspect2d``, which is drawn after the scene: they can never be covered.
        The plate's place on screen is measured through the camera, so the ink and
        the click area follow the window instead of a number counted once.
        """
        ratio = self.aspect2d.getScale()[0]
        cx, cy = self.go_centre()
        self.go_label.setPos(cx / ratio, cy + GO_LABEL_DY)
        self.go_state.setPos(cx / ratio, cy + GO_TEXT_DY)
        self.go_zone[:4] = list(self.go_bounds())
        self.go_plate.setColorScale(GO_PRESSED if self.go_pressed else 1.0)
        self.go_pressed = False
        self.set_go_state(self.go_hint())

    def press_go(self) -> None:
        """The button in the middle of the table: deal, or draw what is marked."""
        self.go_pressed = True
        if self.finished:
            self.set_go_state("hand over: the pot is paid out")
            return
        if self.awaiting == "draw":
            if self.draw_mode == "manual":
                marks = self.table.marked_slots()
                if not marks:
                    self.set_go_state("mark a card first")
                    return
                self.commit_marks()
            else:
                self.awaiting = None
                self.player_draw(R.computer_draw_count(self.player, self.rng))
            self.paint_go()
            return
        self.set_go_state(self.go_hint())

    def _clear_zones(self) -> None:
        """Forget where the plates were: they are re-measured when painted."""
        del self.zones[:]
        if self.exit_zone is not None:
            # the way out is on the sheet all the time, so its area stays put
            self.zones.append(self.exit_zone)

    def paint_exit(self) -> None:
        """The plate that leaves the saloon, in the upper-left corner, always clickable.

        It used to hang low on the felt, under the option rows, and that is where the
        first card of the hand projects: `click_at` answers a plate before a card, so
        the bottom-left corner of the first card was the exit plate's area and the
        player could not mark it for the draw. Moving the plate to the top-left corner
        puts the way out above the cards, where no card ever reaches. The plate is
        still measured with the same `edge` as the rest of the GUI, so it stays inside
        the mouse range whatever the window is: the pointer only spans -1..1, and a
        hard-coded x beyond that is a plate the player can see but never click.
        """
        if self.exit_row:
            return
        self._button(self.exit_row, -self.edge(), EXIT_Y,
                     "Leave the saloon (click)", self.quit_game,
                     0.05, TextNode.ALeft)
        self.exit_zone = self.zones[-1]
        self.exit_control = self.exit_zone

    def leave(self) -> None:
        """Go back to Drive's pub menu with the ledger kept.

        Drive runs the game in its own process and puts `drive_exit` on this
        object, which saves the state and closes it. Run straight from this file
        there is no hook, so the table simply shuts.
        """
        hook = getattr(self, "drive_exit", None)
        if callable(hook):
            hook()
        else:
            self.userExit()

    def clear_row(self, row: list) -> None:
        """Take one row of options off the sheet."""
        for widget in row:
            widget.remove_node()
            widget.destroy()
        del row[:]

    def clear_sheet(self) -> None:
        """All the options and plates off the sheet at once."""
        for row in (self.action_row, self.reply_row, self.mode_row):
            self.clear_row(row)
        self._clear_zones()
        self.paint_go()          # the button is never taken off, only its words change

    def bind_keys(self, keys, command) -> None:
        """Number keys pick an option off the sheet; stale bindings go first."""
        for key in OPTION_KEYS:
            self.ignore(str(key))
        for key in keys:
            self.accept(str(key), lambda number=key: command(number))

    def action_label(self, action: str, amount: int) -> str:
        if action == "fold":
            return "Fold"
        if action == "check":
            return "Check"
        if action == "draw":
            return "Keep all" if amount == 0 else f"Draw {amount}"
        if amount == 0:
            return "Call"
        return f"{action.title()} {amount}"

    def show_actions(self) -> None:
        """Betting options for your seat: raise steps 1-5, call 6, fold 7."""
        options = self.hand.legal_actions()
        self.live_options = []
        key = 1
        for action, amount in options:
            if action == "raise":
                self.live_options.append((key, action, amount))
                key += 1
        for action, amount in options:
            if action == "fold":
                self.live_options.append((FOLD_KEY, action, amount))
            elif action != "raise":
                self.live_options.append((PASSIVE_KEY, action, amount))
        self.awaiting = "action"
        self.paint_options()

    def paint_options(self) -> None:
        """Put live_options on the sheet in key order, and bind those keys."""
        self.clear_sheet()
        keys = [key for key, _action, _amount in self.live_options]
        self._row(self.action_row,
                  [f"{key}  {self.action_label(action, amount)}"
                   for key, action, amount in self.live_options],
                  [lambda number=key: self.choose_option(number)
                   for key in keys],
                  ACTION_Y, DRAW_SCALE if len(keys) > 5 else OPTION_SCALE)
        self.bind_keys(keys, lambda number: self.choose_option(number))
        self.update_hud()

    def choose_option(self, key: int) -> None:
        """One key press plays the option that carries that number."""
        if self.awaiting not in ("action", "draw"):
            return
        for number, action, amount in self.live_options:
            if number == key:
                self.awaiting = None
                if action == "draw":
                    self.player_draw(amount)
                else:
                    self.player_move(action, amount)
                return

    def show_draw_options(self) -> None:
        """At the draw: a quantity on keys 1-6, or pick the cards yourself."""
        self.awaiting = "draw"
        self.live_options = []
        if self.draw_mode == "auto":
            self.live_options = [(key, "draw", key)
                                 for key in range(1, R.HAND_SIZE + 1)]
            self.live_options.append((PASSIVE_KEY, "draw", 0))
        self.clear_sheet()
        if self.live_options:
            self.paint_options()
        else:
            self._row(self.action_row,
                      ["manual draw: click a card to mark it DRAW, then click "
                       "the GO button in the middle of the table to deal them"],
                      [lambda: None], ACTION_Y, DRAW_SCALE, HINT_WRAP)
        mode, go = self.mode_text(), "Go: deal the marked cards"
        edge, mode_scale, mode_wrap = self.plate_fit(mode, go)
        self._button(self.mode_row, -edge, MODE_Y, mode, self.toggle_draw_mode,
                     mode_scale, TextNode.ALeft, mode_wrap)
        # the deal itself is the decorated button in the middle of the table, so this
        # row only carries the mode plate; the words of the draw are on the button
        self.paint_go()

    def mode_text(self) -> str:
        """The plate that both explains and switches the way you draw.

        The plate says what the click or key 8 does *now*, so the player knows which
        way the drawing will change before pressing it: in auto mode the plate offers
        the individual card selection, in manual mode it offers the logical choice.
        """
        if self.draw_mode == "auto":
            return ("Auto draw: click here or press '8' to switch card drawing to "
                    "manual mode to allow cards individual selection")
        return ("Manual draw: click here or press '8' to switch card drawing to "
                "automatic mode to allow cards to be drawn based most logical "
                "choice's selection")

    def toggle_draw_mode(self) -> None:
        """Switch between a keyed quantity and picking the cards by hand."""
        self.draw_mode = "manual" if self.draw_mode == "auto" else "auto"
        if self.awaiting == "draw":
            self.show_draw_options()        # re-paint for the new mode
        self.update_hud()

    def commit_marks(self) -> None:
        """The manual draw: Go deals new cards into exactly the marked slots."""
        if self.awaiting != "draw" or self.draw_mode != "manual":
            return
        self.awaiting = None
        self.player_draw_slots(self.table.marked_slots())

    # ----------------------------------------------------------- the mouse ---
    def on_mouse(self) -> None:
        """Left click: press a plate, or mark one of your cards at the draw."""
        point = self.mouse_ndc()
        if point is not None:
            self.click_at(*point)

    def mouse_ndc(self):
        """Where the pointer is, in window coords (-1..1). None without a mouse."""
        watcher = self.mouseWatcherNode
        if watcher is None or not watcher.hasMouse():
            return None
        return (watcher.getMouseX(), watcher.getMouseY())

    def click_at(self, x: float, y: float) -> bool:
        """Do the click itself from window coords: plates first, then your cards.

        The same call is used by the tests, so the hit-testing can be checked
        without a real pointer: the numbers are window coords either way.
        """
        ratio = self.aspect2d.getScale()[0]     # aspect2d x units -> window coords
        if self.go_zone is not None:
            # the button answers even between turns, so it is tried before the guard
            left, right, low, high = self.go_bounds()
            if left <= x <= right and low <= y <= high:
                self.go_zone[4]()
                return True
        if self.finished or self.awaiting is None:
            return False
        for x0, x1, y0, y1, command in self.zones:
            if ratio * x0 <= x <= ratio * x1 and y0 <= y <= y1:
                command()
                return True
        if self.awaiting == "draw" and self.draw_mode == "manual":
            slot = self.slot_under(x, y)
            if slot is not None:
                self.table.toggle_mark(slot)
                self.table.play("snap")
                return True
        return False

    def slot_under(self, x: float, y: float):
        """Which of your five cards lies under that point, if any."""
        for slot in range(R.HAND_SIZE):
            cx, cy, _heading = poker_table.slot_xy(0, slot)
            low = self.ndc_of(cx - poker_table.CARD_SX,
                              cy - poker_table.CARD_SY, poker_table.CARD_Z)
            high = self.ndc_of(cx + poker_table.CARD_SX,
                               cy + poker_table.CARD_SY, poker_table.CARD_Z)
            if low is None or high is None:
                continue
            if (min(low[0], high[0]) <= x <= max(low[0], high[0])
                    and min(low[1], high[1]) <= y <= max(low[1], high[1])):
                return slot
        return None

    def ndc_of(self, x: float, y: float, z: float):
        """One point of the scene in window coords, for the click hit-test.

        Hand-rolled on purpose: ``mouseHandler.rayFromScreen`` is only built
        for a real window, and this has to work in a headless test too. The
        camera is never rolled (see ``__init__``), so ahead/right/up come
        from heading and pitch alone.
        """
        if self.camera is None:
            return None
        px, py, pz = self.camera.getPos()
        heading, pitch, _roll = (math.radians(float(v))
                                 for v in self.camera.getHpr())
        ahead = (-math.cos(pitch) * math.sin(heading),
                 math.cos(pitch) * math.cos(heading), math.sin(pitch))
        right = (math.cos(heading), math.sin(heading), 0.0)
        up = (math.sin(pitch) * math.sin(heading),
              -math.sin(pitch) * math.cos(heading), math.cos(pitch))
        vx, vy, vz = x - px, y - py, z - pz
        depth = vx * ahead[0] + vy * ahead[1] + vz * ahead[2]
        if depth <= 1e-4:
            return None
        lens = self.cam.node().getLens()
        tan_h = math.tan(math.radians(float(lens.getHfov())) / 2)
        tan_v = math.tan(math.radians(float(lens.getVfov())) / 2)
        across = vx * right[0] + vy * right[1] + vz * right[2]
        high = vx * up[0] + vy * up[1] + vz * up[2]
        return (across / (depth * tan_h), high / (depth * tan_v))

    def card_ndc(self, slot: int):
        """Where card ``slot`` of your row sits on screen - handy for clicks."""
        cx, cy, _heading = poker_table.slot_xy(0, slot)
        return self.ndc_of(cx, cy, poker_table.CARD_Z)

    # -------------------------------------------------------- scheduling ---
    def later(self, delay: float, method, name: str, *args) -> None:
        """Run ``method(*args)`` ``delay`` seconds later, on the task manager.

        taskMgr hands a deferred callback the Task that owns it unless it is
        given ``extraArgs``, which is how ``PokerGame.turn`` used to blow up.
        The wrapper drops that argument, so every game method keeps its natural
        signature and can also be called straight from the tests.
        """
        self.taskMgr.doMethodLater(delay, lambda *_ignored: method(*args), name)

    def schedule(self, flag: str, delay: float, method, name: str,
                 *args) -> None:
        """Queue one pacing step, and never two of the same kind.

        ``flag`` remembers that the step is pending and is cleared as it runs,
        so a number key hammered twice during the pause cannot drive the betting
        twice, and one showdown cannot deal two hands.
        """
        if getattr(self, flag):
            return
        setattr(self, flag, True)

        def fire() -> None:
            setattr(self, flag, False)
            method(*args)

        self.taskMgr.doMethodLater(delay, lambda *_ignored: fire(), name)

    # --------------------------------------------------------------- dealing
    def new_hand(self) -> None:
        if self.finished:
            return
        self.hand_no += 1
        self.hand = R.Hand(self.seats, rng=self.rng, no_bets=self.no_bets)
        self.hand.start()
        self.table.clear_cards()
        self.clear_sheet()
        self.dealt.clear()
        self.update_hud()
        self.say("no_bets_start" if self.no_bets else "hand_start")
        for slot in range(R.HAND_SIZE):
            for seat_index in (0, 1):
                card = self.hand.seats[seat_index].cards[slot]
                self.dealt[(seat_index, slot)] = card
                delay = 0.25 + (slot * 2 + seat_index) * CARD_DELAY
                self.later(delay, self.deal_card, "deal", seat_index, slot, card)
        self.later(0.25 + 10 * CARD_DELAY + 0.25, self.after_deal, "square-up")

    def deal_card(self, seat_index: int, slot: int, card) -> None:
        """Deal one card. Only your own row is turned face up as it lands."""
        self.table.deal(seat_index, slot, card, face_up=seat_index == 0)

    def after_deal(self) -> None:
        self.table.square_up()
        self.table.show_cash(0, self.player.cash)
        self.table.show_cash(1, self.computer.cash)
        self.table.show_pot(self.hand.pot)
        self.turn()

    # -------------------------------------------------------------- betting
    def turn(self) -> None:
        """Decide who acts next, or end the hand."""
        if self.finished or self.hand is None:
            return
        phase = self.hand.phase
        if phase in ("bet1", "bet2"):
            if self.hand.seats[self.hand.to_act] is self.player:
                self.show_actions()
                return
            action, amount = R.choose_for_computer(self.hand, self.computer, self.rng)
            self.computer_move(action, amount)
        elif phase == "draw":
            self.say("draw")
            self.show_draw_options()
        elif phase == "done":
            self.finish_hand()

    def computer_move(self, action: str, amount: int) -> None:
        self.hand.apply(action, amount)
        self.table.play("chip")
        self.say(f"computer_{action}")
        self.table.show_pot(self.hand.pot)
        self.update_hud()
        self.schedule("turn_pending", TURN_DELAY, self.turn, "turn")

    def player_move(self, action: str, amount: int) -> None:
        self.clear_sheet()
        self.hand.apply(action, amount)
        self.table.play("chip")
        self.say(f"player_{action}")
        self.table.show_pot(self.hand.pot)
        self.update_hud()
        self.schedule("turn_pending", TURN_DELAY, self.turn, "turn")

    def player_draw(self, count: int) -> None:
        """The automatic draw: the weakest ``count`` of your cards go."""
        self.clear_sheet()
        self.do_draw(R.draw_slots(self.player, min(max(count, 0), R.HAND_SIZE)),
                     R.computer_draw_count(self.computer, self.rng))

    def player_draw_slots(self, slots) -> None:
        """The manual draw: exactly the slots you marked get new cards."""
        self.clear_sheet()
        self.do_draw(slots, R.computer_draw_count(self.computer, self.rng))

    def do_draw(self, player_slots, computer_count: int) -> None:
        """Sweep the cards that are going, then deal replacements into them."""
        drops = {0: sorted({int(slot) for slot in player_slots
                           if 0 <= int(slot) < R.HAND_SIZE}),
                 1: R.draw_slots(self.computer, computer_count)}
        self.table.reset_marks()
        for seat_index, slots in drops.items():
            for slot in slots:
                self.table.discard(seat_index, slot)
        self.hand.open_draw(drops)
        delay = 0.45
        for seat_index, slots in drops.items():
            for slot in slots:
                card = self.hand.seats[seat_index].cards[slot]
                self.dealt[(seat_index, slot)] = card
                self.later(delay, self.deal_card, "redraw", seat_index, slot, card)
                delay += CARD_DELAY
        self.later(delay + 0.25, self.after_draw, "draw-done")

    def after_draw(self) -> None:
        self.table.square_up()
        self.update_hud()
        self.turn()

    # ---------------------------------------------------------------- award
    def finish_hand(self) -> None:
        """Showdown: hand out the pot, show the winning row, decide to continue."""
        pot = self.hand.pot
        self.hand.showdown()
        self.table.sweep_pot()
        self.table.reveal_all(1)          # the banker turns his hand over
        plain = self.hand.no_bets         # nothing was at stake: count the hand
        if self.hand.winner is self.player:
            self.table.lift_winner(0)
            if plain:
                self.won += 1
                self.say("hand_wins")
            else:
                self.say("player_wins", pot=pot)
        elif self.hand.winner is self.computer:
            self.table.lift_winner(1)
            if plain:
                self.lost += 1
                self.say("hand_loses")
            else:
                self.say("computer_wins", pot=pot)
        else:
            if plain:
                self.tied += 1
                self.say("hand_ties")
            else:
                self.say("split", pot=pot)
        self.table.show_cash(0, self.player.cash)
        self.table.show_cash(1, self.computer.cash)
        self.update_hud()

        broke = self.hand.bankrupt_seat()
        if broke is not None:
            self.finished = True
            self.say("bankrupt")
            self.set_echo(f"{broke.name} cannot ante. Press Esc to leave.")
            print(f"{broke.name} cannot ante. The table closes.")
            return
        self.schedule("hand_pending", HAND_GAP, self.new_hand, "next-hand")

    # ------------------------------------------------------------------ hud
    def update_hud(self) -> None:
        hand = self.hand
        # One aspect2d unit is a different distance in every window, so the
        # ledger is put back against the felt edge each time it is repainted.
        x = -self.edge()
        self.hud_a.setPos(x, 0.95)
        self.hud_b.setPos(x, 0.85)
        if self.no_bets:
            self.hud_a.setText(
                f"Hand {self.hand_no}   no bets   won {self.won} lost {self.lost} "
                f"tied {self.tied}")
        else:
            self.hud_a.setText(
                f"Hand {self.hand_no}   You {self.player.cash}   Banker "
                f"{self.computer.cash}   pot {hand.pot if hand else 0}")
        detail = ""
        if hand is not None:
            if hand.phase == "done":
                detail = f"{hand.reason}"
            elif hand.phase in ("bet1", "bet2"):
                detail = ("your turn"
                          if hand.seats[hand.to_act] is self.player
                          else "banker to act")
            else:
                detail = "the draw"
            keys = {"action": ("6 checks - or click the option on the sheet"
                               if self.no_bets else
                               "keys 1-5 raise, 6 call, 7 fold"),
                    "draw": ("keys 1-5 draw that many, 6 keeps all, "
                             "8 switches to manual"
                             if self.draw_mode == "auto" else
                             "click your cards to mark DRAW, then click Go"),
                    "reply": "keys 1-3 answer the banker"}.get(self.awaiting)
            if keys:
                detail = f"{detail}   - {keys}"
        self.hud_b.setText(detail)

    # ----------------------------------------------------------------- exit
    def quit_game(self) -> None:
        """Leave the saloon: print the ledger and close the window.

        Via Drive this is the click on the exit plate too, so the player is back at
        the games board with the hands they won.
        """
        self.finished = True
        print("\nLeaving the saloon.")
        print(f"  hands played : {self.hand_no}")
        if self.no_bets:
            print(f"  hands won    : {self.won}  lost {self.lost}  tied {self.tied}")
        print(f"  your chips   : {self.player.cash}")
        print(f"  banker chips : {self.computer.cash}")
        if self.hand is not None and self.hand.phase != "done":
            print(f"  last hand stopped in the {self.hand.phase} phase")
        print()
        self.leave()


if __name__ == "__main__":
    import sys

    flags = sys.argv[1:]
    if "--help" in flags:
        print(__doc__)
    else:
        PokerGame(window_type="offscreen" if "--offscreen" in flags else "onscreen").run()
