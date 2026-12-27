"""The decorated GO plate in the middle of the table: where it sits, what it does.

Run: ``python test_button.py``

Needs Panda3D (it builds the whole saloon). The same house rules as
``test_flow.py`` apply: one ``ShowBase`` per process, and the pacing tasks are
removed between cases because ``taskMgr.step()`` outruns the wall clock.

The plate is real geometry standing on the felt, so it is proved two ways: its
rectangle is compared with where the middle of the table projects, and the pixels
that are really drawn there are counted. The ink is ``OnscreenText``, laid over
the plate, and its words are checked to fall inside the plate's own edges. The
click is fed to ``click_at`` as window coordinates, which is what the mouse
handler hands it.
"""

from panda3d.core import loadPrcFileData

loadPrcFileData("", "window-type offscreen\nwin-size 640 400\n")

import random
import unittest

from PIL import Image

import poker_rules as R
import poker_table
import poker_v1

SHOT_DIR = "/tmp/opencode"


class ButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = poker_v1.PokerGame(window_type="offscreen")

    @classmethod
    def tearDownClass(cls):
        cls.game.taskMgr.stop()
        cls.game.destroy()

    def setUp(self):
        for name in ("deal", "redraw", "square-up", "draw-done", "turn",
                     "next-hand"):
            self.game.taskMgr.remove(name)
        self.game.turn_pending = False
        self.game.hand_pending = False
        self.game.awaiting = None
        self.game.player.cash = R.START_CASH
        self.game.computer.cash = R.START_CASH
        self.game.draw_mode = "auto"
        self.game.new_hand()
        self.rng = random.Random(20261219)

    # -- helpers ---------------------------------------------------------
    def deal_current_hand(self) -> None:
        for seat_index in (0, 1):
            for slot in range(R.HAND_SIZE):
                card = self.game.hand.seats[seat_index].cards[slot]
                self.game.deal_card(seat_index, slot, card)
        self.run_tweens(40)

    def run_tweens(self, frames: int = 30) -> None:
        for _ in range(frames):
            self.game.table.drive()

    def flush_tasks(self, frames: int = 20) -> None:
        for _ in range(frames):
            self.game.taskMgr.step()

    def render(self, path: str):
        """A screenshot, a few rendered frames after the last thing changed."""
        for _ in range(6):
            self.game.taskMgr.step()
            self.game.table.drive()
        self.game.screenshot(path, defaultFilename=0)
        return Image.open(path).convert("RGB")

    def pixel(self, picture, ndc) -> tuple:
        """The one pixel the click math says lies under a projected point."""
        width, height = picture.size
        px = int((ndc[0] + 1) / 2 * width)
        py = int((1 - ndc[1]) / 2 * height)
        return picture.getpixel((max(0, min(width - 1, px)),
                                 max(0, min(height - 1, py))))

    def on_plate(self, ndc) -> bool:
        """Is a window point inside the button's plate, as the mouse sees it?"""
        left, right, low, high = self.game.go_bounds()
        return left <= ndc[0] <= right and low <= ndc[1] <= high

    def count(self, picture, radius: int = 10, step: int = 3, want=None) -> int:
        """Pixels inside the plate that read as ``want`` (plate ink, or plate body)."""
        centre = self.game.go_centre()
        width, height = picture.size
        px = int((centre[0] + 1) / 2 * width)
        py = int((1 - centre[1]) / 2 * height)
        found = 0
        for dx in range(-radius, radius + 1, step):
            for dy in range(-radius, radius + 1, step):
                x, y = px + dx, py + dy
                if not (0 <= x < width and 0 <= y < height):
                    continue
                if want(picture.getpixel((x, y))):
                    found += 1
        return found

    # -- where it is ----------------------------------------------------
    def test_the_plate_is_the_thing_in_the_middle_of_the_table(self):
        """Its centre is on the centre line, between the pot and your cards."""
        centre = self.game.go_centre()
        pot = self.game.ndc_of(-0.02, 0.06, poker_table.FELT_TOP + 0.020)
        cards = self.game.card_ndc(2)
        self.assertAlmostEqual(centre[0], 0.0, delta=0.01)
        self.assertGreater(pot[1], centre[1], "the plate is not below the pot")
        self.assertGreater(centre[1], cards[1], "the plate is not above your cards")
        self.assertGreater(pot[1] - centre[1], 0.02, "the plate is squeezed against the pot")
        self.assertGreater(centre[1] - cards[1], 0.02, "the plate is squeezed against the cards")

    def test_no_card_and_no_row_of_talk_shares_the_plate(self):
        """The plate is the only thing at the table middle: cards and rows clear it."""
        for seat_index in (0, 1):
            for slot in range(R.HAND_SIZE):
                cx, cy, _heading = poker_table.slot_xy(seat_index, slot)
                ndc = self.game.ndc_of(cx, cy, poker_table.CARD_Z)
                self.assertFalse(self.on_plate(ndc),
                                 f"card {seat_index}/{slot} is under the plate")
        _left, _right, low, high = self.game.go_bounds()
        for name, y in (("reply", poker_v1.REPLY_Y), ("mode", poker_v1.MODE_Y),
                        ("action", poker_v1.ACTION_Y), ("echo", poker_v1.ECHO_Y)):
            if y > high:
                self.assertGreater(y, high, f"the {name} row sits on the plate")
            else:
                self.assertLess(y, low, f"the {name} row sits on the plate")

    def test_the_plate_is_drawn_and_its_ink_is_on_top(self):
        """The plate's own colours are in the picture, and so is the label."""
        self.game.awaiting = "draw"
        self.game.draw_mode = "manual"
        self.game.show_draw_options()
        picture = self.render(f"{SHOT_DIR}/poker_button.png")
        body = lambda p: p[0] > p[1] > p[2] and p[0] < 200       # the brown plate
        ink = lambda p: min(p) > 110 and p[0] >= p[1] >= p[2]    # the button's ink
        self.assertGreater(self.count(picture, 12, 3, body), 20,
                           "the plate is not drawn at the middle of the table")
        self.assertGreater(self.count(picture, 12, 3, ink), 4,
                           "the button's ink is not on top of the plate")
        # the felt beside the plate reads green, so the two are not the same thing
        side = self.game.ndc_of(-0.50, poker_v1.GO_AT[1], poker_table.FELT_TOP)
        self.assertGreater(self.pixel(picture, side)[1], self.pixel(picture, side)[0],
                           "the plate is not distinguishable from the felt")

    def ink_pixels(self, picture, colour) -> list:
        """The pixels that read as the button's ink, and nothing else."""
        width, height = picture.size
        rgb = tuple(int(c * 255) for c in colour[:3])
        return [(x, y) for y in range(height) for x in range(width)
                if picture.getpixel((x, y)) == rgb]

    def ink_rectangle(self, node, text) -> tuple:
        """The box the font's own metrics give a strip of ink, in window coords."""
        font = node.getFont()
        lines = (self.game._wrap(text, node.getWordwrap() or 0) or text).split("\n")
        scale = node.getTextScale()[0]
        ratio = self.game.aspect2d.getScale()[0]
        width = max(sum(font.get_glyph(ord(c)).getAdvance() for c in line)
                    for line in lines) * scale * ratio
        high = max(font.get_glyph(ord(c)).getTop() for c in text if c.isalpha()) * scale
        low = (-(len(lines) - 1) * font.getLineHeight()
               + min(font.get_glyph(ord(c)).getBottom() for c in text if c.isalpha())) * scale
        cx, cy = node.getPos()[0] * ratio, node.getPos()[1]
        return (cx - width / 2, cx + width / 2, cy + low, cy + high)

    def test_the_words_written_on_it_stay_on_the_plate(self):
        """Whatever the button says, its ink is drawn inside its own edges.

        Proved twice. The font's own metrics say how wide and how tall the words
        are, so a long hint cannot overrun the plate. And the picture is read for
        the ink's colour, which is the only thing in the frame that is trusted
        here: the rest of it is not steady between renders, the lamps dither, so a
        plain difference of two frames would count pixels that are not ink.
        """
        hints = ("wait for your turn", "deal the marked cards",
                 "draw the weakest cards", "hand over",
                 "the banker is acting", "the next hand is dealing",
                 "mark a card first")
        width, height = 640, 400
        offenders = []
        for hint in hints:
            self.game.paint_go()                 # lay the ink on the plate first
            self.game.set_go_state(hint)
            picture = self.render(f"{SHOT_DIR}/poker_button_ink.png")
            left, right, low, high = self.game.go_bounds()
            plate = (int((left + 1) / 2 * width), int((1 - high) / 2 * height),
                     int((right + 1) / 2 * width), int((1 - low) / 2 * height))

            rect = self.ink_rectangle(self.game.go_state, hint)
            if not (rect[0] >= left and rect[1] <= right
                    and rect[2] >= low and rect[3] <= high):
                offenders.append(f"{hint}: the words measure wider or taller than the plate")

            written = self.ink_pixels(picture, poker_v1.GO_INK)
            if len(written) < 10:
                offenders.append(f"{hint}: nothing is written on the plate ({len(written)} px)")
            stray = [p for p in written
                     if not (plate[0] <= p[0] <= plate[2] and plate[1] <= p[1] <= plate[3])]
            if stray:
                offenders.append(f"{hint}: {len(stray)} ink pixels fall outside the plate")

        label = self.ink_rectangle(self.game.go_label, "GO")
        left, right, low, high = self.game.go_bounds()
        if not (label[0] >= left and label[1] <= right
                and label[2] >= low and label[3] <= high):
            offenders.append("GO: the label falls outside the plate")
        self.assertEqual([], offenders)

    def test_the_plate_stays_while_the_sheet_is_cleared(self):
        """Nothing takes the button off: only its words change."""
        self.game.show_actions()
        self.game.clear_sheet()
        self.assertIsNotNone(self.game.go_plate)
        self.assertIsNotNone(self.game.go_zone)
        self.assertEqual(self.game.go_zone[4], self.game.press_go)

        self.assertTrue(self.game.click_at(*self.game.go_centre()))

    # -- what it does ---------------------------------------------------
    def test_a_press_deals_the_marked_cards(self):
        """Manual draw: mark a card, press the button, the card is replaced."""
        self.deal_current_hand()
        self.game.awaiting = "draw"
        self.game.draw_mode = "manual"
        self.game.show_draw_options()
        before = dict(self.game.dealt)
        self.game.table.set_mark(3, True)
        self.assertEqual("deal the marked cards", self.game.go_state_text)
        self.assertTrue(self.game.click_at(*self.game.go_centre()))
        self.assertIsNone(self.game.awaiting, "the press did not commit the draw")
        self.assertEqual([], self.game.table.marked_slots())
        self.flush_tasks(25)
        self.assertNotEqual(self.game.dealt[(0, 3)], before[(0, 3)],
                            "no new card was dealt into the marked slot")
        for slot in range(R.HAND_SIZE):
            if slot != 3:
                self.assertEqual(self.game.dealt[(0, slot)], before[(0, slot)],
                                 f"card {slot} was redrawn although it was not marked")

    def test_a_press_with_nothing_marked_does_not_deal(self):
        self.game.awaiting = "draw"
        self.game.draw_mode = "manual"
        self.game.show_draw_options()
        before = dict(self.game.dealt)
        self.assertTrue(self.game.click_at(*self.game.go_centre()))
        self.assertEqual("mark a card first", self.game.go_state_text)
        self.assertEqual("draw", self.game.awaiting)
        self.assertEqual(before, dict(self.game.dealt))

    def test_the_auto_press_draws_the_logical_choice(self):
        """In automatic mode the button draws what the rules pick for the hand."""
        self.deal_current_hand()
        self.game.awaiting = "draw"
        self.game.draw_mode = "auto"
        self.game.show_draw_options()
        picked = R.computer_draw_count(self.game.player, self.rng)
        expected = sorted(R.draw_slots(self.game.player, picked))
        # the button counts with the game's own rng, so give it the same seed again:
        # the same hand must be counted the same way for the comparison to mean anything
        self.game.rng = random.Random(20261219)
        before = dict(self.game.dealt)
        self.assertEqual("draw the weakest cards", self.game.go_state_text)
        self.assertTrue(self.game.click_at(*self.game.go_centre()))
        self.assertIsNone(self.game.awaiting)
        self.flush_tasks(25)
        drawn = {slot for slot in range(R.HAND_SIZE)
                 if self.game.dealt[(0, slot)] != before[(0, slot)]}
        self.assertEqual(sorted(drawn), expected,
                         "the button drew a different set than the rules chose")

    def test_the_plate_says_what_pressing_it_would_do(self):
        """Between turns it says so instead of pretending to act."""
        self.game.awaiting = None
        self.game.turn_pending = False
        self.game.hand_pending = False
        self.assertEqual("wait for your turn", self.game.go_state_text)
        self.game.turn_pending = True
        self.game.paint_go()
        self.assertEqual("the banker is acting", self.game.go_state_text)
        self.game.turn_pending = False
        self.game.hand_pending = True
        self.game.paint_go()
        self.assertEqual("the next hand is dealing", self.game.go_state_text)

    def test_the_button_is_the_biggest_thing_on_the_sheet(self):
        """It is the one control that is never taken off, and its area is the widest."""
        self.game.show_actions()
        areas = [abs(x1 - x0) * abs(y1 - y0) for x0, x1, y0, y1, _c in self.game.zones]
        ratio = self.game.aspect2d.getScale()[0]
        left, right, low, high = self.game.go_bounds()
        go_area = (right - left) / ratio * (high - low)
        self.assertGreaterEqual(go_area, max(areas),
                                "a row plate is bigger than the button in the middle")

if __name__ == "__main__":
    unittest.main(verbosity=2)
