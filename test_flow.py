"""End-to-end smoke test of the window itself - offscreen, no real pointer.

Run: ``python test_flow.py``

Needs Panda3D (it builds the whole saloon), unlike the other test files.
Two house rules apply: only one ``ShowBase`` may exist per process, so the
game is built once for the class and every test starts it back at a fresh
hand; and timing is bypassed - the app paces itself with ``taskMgr`` delays,
but ``taskMgr.step()`` outruns the wall clock headless, so the phases are
stepped by hand here.

Clicks are fed to :meth:`PokerGame.click_at` as window coordinates, which is
exactly what the mouse handler hands it, so the picking is tested for real;
``test_the_picture_agrees_with_the_click_math`` then checks those coordinates
against the pixels that were actually drawn.
"""

from panda3d.core import loadPrcFileData

loadPrcFileData("", "window-type offscreen\nwin-size 640 400\n")

import random
import time
import unittest

from PIL import Image

import poker_rules as R
import poker_table
import poker_v1


class FlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = poker_v1.PokerGame(window_type="offscreen")

    @classmethod
    def tearDownClass(cls):
        cls.game.taskMgr.stop()
        cls.game.destroy()

    def setUp(self):
        self.flush_pending_steps()
        # A fresh hand does not pay off the last one's ante, so the test resets
        # the ledger as well: each case then starts from the same 500/500.
        self.game.player.cash = R.START_CASH
        self.game.computer.cash = R.START_CASH
        self.game.new_hand()
        self.rng = random.Random(20261205)

    # -- helpers ---------------------------------------------------------
    def flush_pending_steps(self) -> None:
        """Drop the deferred steps a previous case left in the queue."""
        for name in ("deal", "redraw", "square-up", "draw-done", "turn",
                     "next-hand"):
            self.game.taskMgr.remove(name)
        self.game.turn_pending = False
        self.game.hand_pending = False
        self.game.awaiting = None
        self.game.draw_mode = "auto"
        self.game.clear_sheet()

    def deal_current_hand(self) -> None:
        for seat_index in (0, 1):
            for slot in range(R.HAND_SIZE):
                card = self.game.hand.seats[seat_index].cards[slot]
                self.game.deal_card(seat_index, slot, card)
        self.run_tweens(40)

    def run_tweens(self, frames: int = 30) -> None:
        for _ in range(frames):
            self.game.table.drive()

    def step_once(self) -> bool:
        """One betting step, or the draw, or the award. True while a hand lives."""
        hand = self.game.hand
        if hand.phase in ("bet1", "bet2"):
            if hand.seats[hand.to_act] is self.game.player:
                actions = hand.legal_actions()
                pick = next((a for a in actions if a[0] in ("call", "check")),
                            actions[0])
                self.game.player_move(pick[0], pick[1])
            else:
                self.game.turn()
        elif hand.phase == "draw":
            self.game.turn()          # banker banter + the draw options
            self.game.do_draw(R.draw_slots(self.game.player, 2),
                              R.computer_draw_count(self.game.computer,
                                                   self.rng))
            for seat_index in (0, 1):
                for slot in range(R.HAND_SIZE):
                    card = self.game.hand.seats[seat_index].cards[slot]
                    self.game.deal_card(seat_index, slot, card)
            self.run_tweens(60)
        elif hand.phase == "done":
            self.game.turn()          # finish_hand: hand out the pot
            return False
        return True

    # -- the tests -------------------------------------------------------
    def test_a_new_hand_starts_bare_and_ante(self):
        self.assertEqual("bet1", self.game.hand.phase)
        self.assertEqual({}, self.game.table.nodes)
        self.assertEqual(1000, self.game.hand.money_total)
        self.assertEqual([], self.game.action_row)

    def test_a_fold_ends_the_hand_and_pays_the_pot(self):
        self.deal_current_hand()
        before = self.game.computer.cash
        self.game.hand.apply("fold")  # the seat to act gives up
        self.assertEqual("done", self.game.hand.phase)
        self.assertFalse(self.step_once())
        self.assertGreater(self.game.computer.cash, before)
        self.assertEqual(1000, self.game.player.cash + self.game.computer.cash)

    def test_the_chatter_panel_tracks_the_hand(self):
        self.deal_current_hand()
        self.assertIn("Banker:", self.game.bubble_text)
        self.step_once()
        self.step_once()
        self.assertIn("Banker:", self.game.bubble_text)
        self.assertTrue(self.game.hud_a.getText().startswith("Hand "))
        self.assertIn("keys 1-", self.game.hud_b.getText())

    def test_answers_are_three_numbered_lines_on_the_sheet(self):
        self.game.offer_replies("computer_raise")
        self.assertEqual(3, len(self.game.reply_row))
        self.assertEqual(3, len(self.game.reply_lines))
        self.assertEqual([], self.game.action_row)      # answers replace the bets
        self.game.choose_reply("computer_raise", 0)
        self.assertIn("You:", self.game.echo_text)
        self.assertEqual([], self.game.reply_row)

    def test_three_hands_play_straight_through(self):
        for _ in range(3):
            self.deal_current_hand()
            steps = 0
            while self.step_once():
                steps += 1
                self.assertLess(steps, 80, "a hand refused to end")
            self.assertEqual(1000, self.game.player.cash + self.game.computer.cash)
            self.assertLessEqual(self.game.hand.pot, 1, "the pot was miscounted")
            self.game.new_hand()
            self.assertEqual("bet1", self.game.hand.phase)

    def test_the_felt_is_cleared_between_hands(self):
        self.deal_current_hand()
        self.assertEqual(10, len(self.game.table.nodes))
        self.game.new_hand()
        self.assertEqual({}, self.game.table.nodes)



    def test_every_card_lies_flat_at_the_same_angle(self):
        """Squared up on the felt: no fan, so both rows read the same way."""
        for seat_index in (0, 1):
            for slot in range(R.HAND_SIZE):
                self.assertEqual(0.0, poker_table.slot_xy(seat_index, slot)[2])
        self.deal_current_hand()
        for key, node in self.game.table.nodes.items():
            hpr = tuple(round(value, 3) for value in node.getHpr())
            self.assertEqual((0.0, 0.0, 0.0), hpr, f"card {key} is tipped")

    def test_the_banker_holds_his_cards_face_down(self):
        """Your own row is turned up as it lands; the banker shows blue backs."""
        self.deal_current_hand()
        down = [self.game.table.up[(1, slot)] for slot in range(R.HAND_SIZE)]
        up = [self.game.table.up[(0, slot)] for slot in range(R.HAND_SIZE)]
        self.assertEqual([True] * R.HAND_SIZE, up)
        self.assertEqual([False] * R.HAND_SIZE, down)
        self.game.table.reveal_all(1)
        self.assertEqual([True] * R.HAND_SIZE,
                         [self.game.table.up[(1, slot)] for slot in range(R.HAND_SIZE)])

    def test_the_table_keeps_dealing_on_its_own_clock(self):
        """The hand cycle driven by taskMgr delays alone - the old crash.

        taskMgr hands a deferred callback the Task that owns it unless
        ``extraArgs`` are given, so a plain ``self.turn`` was called with an
        argument it did not want and the game froze after the deal. The pacing
        constants are shortened here so the wall clock stays cheap.
        """
        slow = (poker_v1.CARD_DELAY, poker_v1.TURN_DELAY, poker_v1.HAND_GAP)
        poker_v1.CARD_DELAY, poker_v1.TURN_DELAY, poker_v1.HAND_GAP = 0.02, 0.05, 0.08
        try:
            hands = self.game.hand_no
            frames = 0
            while self.game.hand_no < hands + 2 and frames < 4000:
                if self.game.live_options:
                    self.game.choose_option(self.game.live_options[0][0])
                self.game.taskMgr.step()
                time.sleep(1.0 / 60.0)
                frames += 1
            self.assertLess(frames, 4000, "the table stopped dealing")
            while len(self.game.table.nodes) < 10 and frames < 4600:
                self.game.taskMgr.step()
                time.sleep(1.0 / 60.0)
                frames += 1
            self.assertEqual(10, len(self.game.table.nodes),
                             "the next hand was never dealt out")
            self.assertEqual([False] * R.HAND_SIZE,
                             [self.game.table.up[(1, slot)]
                              for slot in range(R.HAND_SIZE)])
        finally:
            (poker_v1.CARD_DELAY, poker_v1.TURN_DELAY,
             poker_v1.HAND_GAP) = slow

    # -- the numbering, the plaques and the mouse ---------------------------
    def test_the_option_numbers_are_fixed(self):
        """1-5 are the raise steps, 6 is call/keep all, 7 folds - always."""
        self.deal_current_hand()
        self.game.show_actions()
        for key, action, _amount in self.game.live_options:
            if action == "raise":
                self.assertLessEqual(key, 5, "a raise sits on a passive key")
            elif action == "fold":
                self.assertEqual(poker_v1.FOLD_KEY, key, "fold moved key")
            else:
                self.assertEqual(poker_v1.PASSIVE_KEY, key, "call moved key")
        self.game.awaiting = "draw"
        self.game.show_draw_options()
        self.assertEqual([(1, "draw", 1), (2, "draw", 2), (3, "draw", 3),
                          (4, "draw", 4), (5, "draw", 5),
                          (poker_v1.PASSIVE_KEY, "draw", 0)],
                         self.game.live_options)
        self.assertIn(f"{poker_v1.PASSIVE_KEY}  Keep all",
                      [strip.getText() for strip in self.game.action_row])

    def test_your_slots_are_numbered_and_marked_on_the_felt(self):
        """A number above every card of yours, a Keep / Draw plate under it."""
        table = self.game.table
        self.assertEqual(5, len(table.num_plates))
        self.assertEqual(5, len(table.status_plates))
        self.assertEqual([False] * R.HAND_SIZE, table.marks)
        self.assertTrue(table.toggle_mark(2))
        self.assertEqual([False, False, True, False, False], table.marks)
        self.assertEqual([2], table.marked_slots())
        self.assertTrue(table.toggle_mark(2))
        self.assertEqual([False] * R.HAND_SIZE, table.marks)
        self.assertTrue(table.set_mark(9, True) is False)
        self.game.new_hand()                     # plates stay, marks do not
        self.assertEqual(5, len(table.num_plates))
        self.assertEqual([False] * R.HAND_SIZE, table.marks)

    def test_a_click_on_a_card_marks_it_and_the_keys_stay_home(self):
        """Manual draw: the pointer does the picking, the number keys do not."""
        self.deal_current_hand()
        self.game.toggle_draw_mode()             # what key 8 does
        self.assertEqual("manual", self.game.draw_mode)
        self.game.awaiting = "draw"
        self.game.show_draw_options()
        point = self.game.card_ndc(3)
        self.assertIsNotNone(point)
        self.assertTrue(self.game.click_at(*point))
        self.assertEqual([3], self.game.table.marked_slots())
        self.assertTrue(self.game.click_at(*point))    # and back again
        self.assertEqual([], self.game.table.marked_slots())
        self.game.choose_option(3)               # no quantity keys at a manual draw
        self.assertEqual("draw", self.game.awaiting)
        self.assertEqual([], self.game.table.marked_slots())

    def test_go_deals_exactly_the_marked_cards(self):
        """Commit keeps what is unmarked and replaces what is marked."""
        self.deal_current_hand()
        self.game.awaiting = "draw"
        self.game.draw_mode = "manual"
        self.game.show_draw_options()
        for slot in (0, 4):
            self.game.table.toggle_mark(slot)
        before = [self.game.hand.seats[0].cards[slot]
                  for slot in range(R.HAND_SIZE)]
        self.game.commit_marks()
        self.run_tweens(90)
        after = [self.game.hand.seats[0].cards[slot]
                 for slot in range(R.HAND_SIZE)]
        for slot in (1, 2, 3):
            self.assertEqual(before[slot], after[slot], f"slot {slot} was kept")
        self.assertEqual([], self.game.table.marked_slots())
        self.assertEqual("bet2", self.game.hand.phase)

    def test_the_picture_agrees_with_the_click_math(self):
        """Where the click math says a card or a plate is, paper is really drawn
        there - and marking a slot changes the felt exactly where that plate is,
        which is what proves the plate (and not the card above it) was sampled."""
        self.deal_current_hand()
        # Paint the whole sheet first: the talk strips are the thing that can
        # slide over the printed plates, so the plates have to be clean while
        # the bubble, the echo and an option row are all up.
        self.game.bubble.setText("Banker: " + "the cards are dealt, take a "
                                 "look at them " * 2)
        self.game.echo.setText("you raised fifty and the banker matched it, "
                               "chips sliding across the felt")
        self.game.show_actions()
        keep = self.render("/tmp/opencode/poker_flow_keep.png")
        self.game.table.set_mark(2, True)
        draw = self.render("/tmp/opencode/poker_flow_draw.png")
        for slot in range(R.HAND_SIZE):
            x, y = poker_table.slot_xy(0, slot)[:2]
            self.assertGreater(self.paper(keep, self.game.card_ndc(slot)), 10,
                               f"card {slot} is not where the click math says")
            above = self.game.ndc_of(x, y + poker_table.NUM_OFF,
                                     poker_table.PLATE_Z)
            self.assertGreater(self.paper(keep, above, 6, 3), 20,
                               f"no number plate above card {slot}")
            below = self.game.ndc_of(x, y - poker_table.STATUS_OFF,
                                     poker_table.PLATE_Z)
            self.assertGreater(self.paper(keep, below, 6, 3), 8,
                               f"no Keep plate under card {slot}")
        plate = self.game.ndc_of(poker_table.slot_xy(0, 2)[0],
                                 poker_table.slot_xy(0, 2)[1] -
                                 poker_table.STATUS_OFF, poker_table.PLATE_Z)
        self.assertNotEqual(self.patch(keep, plate), self.patch(draw, plate),
                            "the plate did not flip where the click marks it")
        self.assertEqual([2], self.game.table.marked_slots())
        self.game.table.set_mark(2, False)

    def test_the_sheets_copy_stays_inside_the_window(self):
        """Every plate the sheet paints, and its click zone, stays on the felt:
        rows and plates are measured against the window they are drawn in, so a
        six-choice row and a long sentence cannot run off a narrow one."""
        game = self.game
        self.deal_current_hand()
        limit = 1.0 / game.aspect2d.getScale()[0]     # the window edge, a2d x
        for mode in ("auto", "manual"):
            game.draw_mode = mode
            game.awaiting = "draw"
            game.show_draw_options()
            self.assertTrue(game.zones, f"{mode}: no click zones at the draw")
            for x0, x1, _y0, _y1, _command in game.zones:
                self.assertLess(x1, limit, f"{mode}: plate runs off the right")
                self.assertGreater(x0, -limit, f"{mode}: plate runs off the left")
            if mode == "manual":
                left = [zone for zone in game.zones
                        if zone[4] == game.toggle_draw_mode]
                # the drawing itself is done by the button in the middle of the
                # table, so no row plate may share its area on the felt
                self.assertTrue(left, "manual: no mode plate on the sheet")
                ratio = game.aspect2d.getScale()[0]
                button = [v / ratio if i < 2 else v
                          for i, v in enumerate(game.go_bounds())]
                for x0, x1, y0, y1, _command in game.zones:
                    self.assertFalse(x0 < button[1] and button[0] < x1 and
                                     y0 < button[3] and button[2] < y1,
                                     f"a row plate sits on the button: {x0:.2f}..{x1:.2f}")
        game.draw_mode = "auto"
        game.show_draw_options()
        _edge, scale, wrap = game.plate_fit(game.mode_text(),
                                           "Go: deal the marked cards")
        self.assertLessEqual(len(game._wrap(game.mode_text(), wrap).split("\n")),
                             2, "the draw explanation needs two lines at most")
        self.assertLess(scale, poker_v1.MODE_SCALE + 1e-9)
        for state in (game.show_actions, game.show_draw_options):
            state()
            labels = [strip.getText() for strip in game.action_row]
            scale, span = game.row_fit(labels, poker_v1.OPTION_SCALE)
            widest = max(len(label) for label in labels)
            self.assertLessEqual(
                span / 2 + poker_v1.CHAR_W * scale * widest / 2, limit,
                "an option row runs off the felt")

    def test_long_talk_wraps_at_whole_words(self):
        """A banker's line is broken by letter count, which is what the strips
        are sized by - TextNode's own wordwrap counts something else again."""
        game = self.game
        self.assertEqual("one two\nthree", game._wrap("one two three", 7))
        self.assertEqual("one two three", game._wrap("one two three", 70))
        for word in game._wrap("aaaa bbbb cccc", 4).split("\n"):
            self.assertLessEqual(len(word), 4)

    def render(self, path: str):
        """A screenshot, a few rendered frames after the last thing changed."""
        for _ in range(6):
            self.game.taskMgr.step()
            self.game.table.drive()
        self.game.screenshot(path, defaultFilename=0)
        return Image.open(path).convert("RGB")

    def paper(self, picture, ndc, radius: int = 8, step: int = 4) -> int:
        """Samples near a projected point that read as paper rather than as the
        green felt (the felt is greenest of its three channels, cream is reddest)."""
        width, height = picture.size
        px = int((ndc[0] + 1) / 2 * width)
        py = int((1 - ndc[1]) / 2 * height)
        found = 0
        for dx in range(-radius, radius + 1, step):
            for dy in range(-radius, radius + 1, step):
                x, y = px + dx, py + dy
                if not (0 <= x < width and 0 <= y < height):
                    continue
                red, green, _blue = picture.getpixel((x, y))
                if red > green + 8:
                    found += 1
        return found

    def patch(self, picture, ndc, radius: int = 5) -> tuple:
        """The little square of pixels centred on a projected point."""
        width, height = picture.size
        px = int((ndc[0] + 1) / 2 * width)
        py = int((1 - ndc[1]) / 2 * height)
        return tuple(picture.getpixel((min(max(px + dx, 0), width - 1),
                                       min(max(py + dy, 0), height - 1)))
                     for dx in range(-radius, radius + 1)
                     for dy in range(-radius, radius + 1))


if __name__ == "__main__":
    unittest.main()
