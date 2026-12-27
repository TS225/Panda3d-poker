"""Play without bets: a seat with no chips still gets a full game.

Run: ``python test_no_bets.py``

Needs Panda3D (the saloon is built), so the house rule from ``test_flow.py``
applies: one ``ShowBase`` per process, the game built once for the class, and
each case resetting the ledger. Timing is bypassed - the app paces itself with
``taskMgr`` delays that outrun the wall clock headless, so the phases are
stepped by hand.

The point of the file is that a broke player is not turned away: nothing is
ante'd, the only betting action is a check, the draw is still played by
selection, and the result is the tally of hands rather than money.
"""

from panda3d.core import loadPrcFileData

loadPrcFileData("", "window-type offscreen\nwin-size 640 400\n")

import random
import unittest

import poker_chatter
import poker_rules as R
import poker_v1


class NoBetsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        R.START_CASH = 0            # Drive's cash was 0 when the game started
        R.ANTE = 0
        cls.game = poker_v1.PokerGame(window_type="offscreen")

    @classmethod
    def tearDownClass(cls):
        cls.game.taskMgr.stop()
        cls.game.destroy()

    def setUp(self):
        self.flush_pending_steps()
        self.game.player.cash = 0
        self.game.computer.cash = 0
        self.game.won = self.game.lost = self.game.tied = 0
        self.game.new_hand()
        self.rng = random.Random(20261218)

    # -- helpers ---------------------------------------------------------
    def flush_pending_steps(self) -> None:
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

    def check_round(self) -> None:
        """Both seats check, which is all there is when nothing is at stake."""
        for _ in range(4):
            if self.game.hand.phase not in ("bet1", "bet2"):
                break
            actions = self.game.hand.legal_actions()
            self.assertEqual(actions, [("check", 0)], actions)
            if self.game.hand.seats[self.game.hand.to_act] is self.game.player:
                self.game.show_actions()
                key = dict((k, a) for k, a, _amt in self.game.live_options)[6]
                self.assertEqual(key, "check")
                self.game.choose_option(6)          # the sheet, or the key
            else:
                self.game.turn()                    # the banker checks too

    def play_one_hand(self) -> None:
        """A whole hand by selection: check, pick a draw, showdown."""
        self.deal_current_hand()
        self.check_round()
        if self.game.hand.phase == "draw":
            self.game.turn()                        # banter + draw options
            self.game.do_draw(R.draw_slots(self.game.player, 2),
                              R.computer_draw_count(self.game.computer, self.rng))
            for seat_index in (0, 1):
                for slot in range(R.HAND_SIZE):
                    card = self.game.hand.seats[seat_index].cards[slot]
                    self.game.deal_card(seat_index, slot, card)
            self.run_tweens(60)
            self.check_round()
        self.game.turn()                            # finish_hand: the award
        self.assertEqual("done", self.game.hand.phase)

    # -- the tests -------------------------------------------------------
    def test_the_table_knows_it_is_playing_for_the_hands(self):
        self.assertTrue(self.game.no_bets)
        self.assertTrue(self.game.hand.no_bets)
        self.assertEqual(0, self.game.hand.pot)
        self.assertEqual(0, self.game.hand.money_total)
        self.assertEqual([], self.game.action_row)

    def test_a_broke_seat_is_not_turned_away(self):
        self.assertIsNone(self.game.hand.bankrupt_seat())
        self.play_one_hand()
        self.assertFalse(self.game.finished)
        self.assertEqual(0, self.game.player.cash)
        self.assertEqual(0, self.game.computer.cash)
        self.assertEqual(self.game.won + self.game.lost + self.game.tied, 1)

    def test_the_tally_is_the_score(self):
        for _ in range(10):
            if self.game.finished:
                break
            self.play_one_hand()
        played = self.game.won + self.game.lost + self.game.tied
        self.assertEqual(played, 10, played)
        self.assertEqual(0, self.game.hand.money_total)
        hud = self.game.hud_a.getText()
        self.assertIn("no bets", hud)
        self.assertIn("won", hud)

    def test_the_banker_talks_about_the_hands_not_the_chips(self):
        """The no-bets banks are used, so the talk never mentions a pot."""
        self.deal_current_hand()
        bank = poker_chatter.LINES["no_bets_start"]
        self.assertIn(self.game.bubble_text, ["Banker: " + line for line in bank])
        self.play_one_hand()
        event = ("hand_wins" if self.game.won else
                 "hand_loses" if self.game.lost else "hand_ties")
        self.assertIn(self.game.bubble_text,
                      ["Banker: " + line for line in poker_chatter.LINES[event]])
        self.assertNotIn("pot", self.game.bubble_text.lower())

    def test_selection_by_hand_still_works(self):
        """Manual draw: click a card to mark it, commit it, no money moves."""
        self.deal_current_hand()
        self.check_round()
        self.game.draw_mode = "manual"
        self.game.turn()                            # show_draw_options
        self.assertEqual("draw", self.game.awaiting)
        self.assertTrue(self.game.zones, "the sheet still offers clickable plates")
        x, y = self.game.card_ndc(2)
        self.assertTrue(self.game.click_at(x, y), "the click marked the card")
        self.assertEqual([2], sorted(self.game.table.marked_slots()))
        self.game.commit_marks()
        self.assertEqual(R.HAND_SIZE, len(self.game.player.cards))
        self.assertEqual(0, self.game.hand.pot)


if __name__ == "__main__":
    unittest.main()
