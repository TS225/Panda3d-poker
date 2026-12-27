"""Unit tests for the poker rules used by poker_v1.py - no window needed.

    p3dpy test_poker.py

Covers hand ranking, the 500-chip starting stacks, the 100-chip cap on any
single bet or raise, pot accounting (money is never created or lost), the
draw phase and the computer's policy.
"""

import random
import unittest

from poker_rules import (
    ANTE, MAX_RAISE, MAX_RAISES_PER_ROUND, START_CASH,
    CATEGORY_NAME, choose_for_computer, describe, fresh_deck, hand_rank,
    strength_of, Card, Hand, Seat,
)

RANK_ALIAS = {"A": 14, "K": 13, "Q": 12, "J": 11, "T": 10}
SUIT_ALIAS = {"S": 3, "D": 1, "H": 2, "C": 0}


def cards(spec: str) -> list[Card]:
    """'AS KH QD JC TS' -> five Card objects."""
    return [Card(RANK_ALIAS[t[0]] if t[0] in RANK_ALIAS else int(t[0]), SUIT_ALIAS[t[1]])
            for t in spec.split()]


def category(spec: str) -> str:
    return CATEGORY_NAME[hand_rank(cards(spec))[0]]


class RankingTests(unittest.TestCase):
    def test_category_order(self):
        royal = cards("AS KS QS JS TS")
        quads = cards("9S 9D 9H 9C 2S")
        boat = cards("8S 8D 8H KC KS")
        flush = cards("9S 7S 6S 5S 3S")
        wheel = cards("AS 5S 4D 3H 2C")
        trips = cards("7S 7D 7H KC QD")
        two_pair = cards("6S 6D 5H 5C KD")
        pair = cards("4S 4D 9H KC QD")
        for a, b in ((royal, quads), (quads, boat), (boat, flush), (flush, wheel),
                     (wheel, trips), (trips, two_pair), (two_pair, pair)):
            self.assertGreater(hand_rank(a), hand_rank(b), f"{a} should beat {b}")
        self.assertEqual(category("AS KS QS JS TS"), "royal flush")

    def test_flush_beats_straight_even_when_low(self):
        self.assertGreater(hand_rank(cards("5S 4S 3S 2S 6S")),
                           hand_rank(cards("9S 8D 7H 6C 5D")))

    def test_kickers_break_ties(self):
        self.assertGreater(hand_rank(cards("KS KD QH QC JD")),
                           hand_rank(cards("KS KD QH QC 9D")))

    def test_describe_wording(self):
        self.assertEqual(category("7S 7D 7H KC QD"), "three of a kind")
        self.assertEqual(describe(hand_rank(cards("8S 8D 8H KC KS"))), "full house, eights full of kings")
        self.assertEqual(describe(hand_rank(cards("AS AD AH KC KD"))), "full house, aces full of kings")
        self.assertEqual(describe(hand_rank(cards("4S 4D 9H KC QD"))), "pair of fours")
        self.assertEqual(describe(hand_rank(cards("KS KD QH QC JD"))), "two pair, kings and queens")

    def test_deck_is_complete_and_unique(self):
        deck = fresh_deck()
        self.assertEqual(len(deck), 52)
        self.assertEqual(len(set(deck)), 52)
        self.assertEqual({c.suit for c in deck}, {0, 1, 2, 3})

    def test_hand_rank_needs_five_cards(self):
        with self.assertRaises(ValueError):
            hand_rank(cards("AS KS QS JS"))

    def test_bad_card_is_rejected(self):
        with self.assertRaises(ValueError):
            Card(1, 0)
        with self.assertRaises(ValueError):
            Card(15, 0)
        with self.assertRaises(ValueError):
            Card(10, 4)


class MoneyTests(unittest.TestCase):
    def setUp(self):
        self.seats = [Seat("You"), Seat("Dealer")]
        self.hand = Hand(self.seats, rng=random.Random(7))

    def test_both_seats_start_at_500(self):
        self.assertEqual([s.cash for s in self.seats], [START_CASH, START_CASH])
        self.assertEqual(START_CASH, 500)

    def test_ante_sets_the_pot_to_20(self):
        self.hand.start()
        self.assertEqual(self.hand.pot, 2 * ANTE)
        self.assertEqual(self.hand.chips, (490, 490))
        self.assertEqual(self.hand.money_total, 2 * START_CASH)

    def test_a_raise_never_exceeds_100(self):
        self.hand.start()
        self.hand.apply("raise", MAX_RAISE)
        first = self.seats[0].bet
        self.assertEqual(first, ANTE + MAX_RAISE)
        self.hand.apply("raise", 999)                      # asked for far too much
        self.assertEqual(self.seats[1].bet - first, MAX_RAISE)

    def test_no_raise_offered_above_remaining_chips(self):
        broke = Seat("Broke", cash=15)
        hand = Hand([broke, Seat("Rich")])
        hand.start()
        amounts = [amt for act, amt in hand.legal_for(broke) if act == "raise"]
        self.assertTrue(all(amt <= MAX_RAISE for amt in amounts))
        self.assertTrue(all(amt <= broke.cash for amt in amounts))

    def test_money_is_conserved_through_a_hand(self):
        self.hand.start()
        guard = 0
        while self.hand.phase in ("bet1", "bet2"):
            action, amount = self.hand.legal_actions()[0]
            self.hand.apply(action, amount)
            guard += 1
            self.assertLess(guard, 40, "betting loop did not terminate")
            self.assertEqual(self.hand.money_total, 2 * START_CASH)
        self.hand.showdown()
        self.assertEqual(self.hand.money_total, 2 * START_CASH)
        self.assertEqual(self.hand.phase, "done")

    def test_at_most_three_raises_per_round(self):
        self.hand.start()
        for _ in range(30):
            if self.hand.phase != "bet1":
                break
            offered = [a for a, _ in self.hand.legal_actions()]
            if "raise" not in offered:
                break
            self.hand.apply("raise", MAX_RAISE)
        self.assertEqual(self.hand._raises, MAX_RAISES_PER_ROUND)

    def test_fold_awards_the_pot_to_the_other_seat(self):
        self.hand.start()
        self.hand.apply("check")
        self.hand.apply("raise", 50)
        self.hand.apply("fold")
        self.assertTrue(self.seats[0].folded)
        self.hand.showdown()
        self.assertIs(self.hand.winner, self.seats[1])
        self.assertEqual(self.seats[0].cash, 490)
        self.assertEqual(self.seats[1].cash, 440 + 70)
        self.assertEqual(self.hand.money_total, 2 * START_CASH)

    def test_showdown_uses_the_cards(self):
        self.hand.start()
        self.hand.apply("check")
        self.hand.apply("check")
        self.seats[0].cards = cards("9S 8D 7H 6C 5D")
        self.seats[1].cards = cards("2S 3D 5H 7C 9D")
        cash_before = self.seats[0].cash
        pot_before = self.hand.pot
        self.hand.showdown()
        self.assertIs(self.hand.winner, self.seats[0])
        self.assertEqual(self.hand.reason, "straight")
        self.assertEqual(self.seats[0].cash, cash_before + pot_before)
        self.assertEqual(self.hand.pot, 0)

    def test_split_pot_when_the_cards_match(self):
        self.hand.start()
        self.hand.apply("check")
        self.hand.apply("check")
        self.seats[0].cards = cards("2S 3D 5H 7C 9D")
        self.seats[1].cards = cards("2C 3H 5D 7S 9H")
        self.hand.showdown()
        self.assertEqual(self.hand.reason, "split")
        self.assertEqual(self.hand.chips, (500, 500))

    def test_bankrupt_seat_stops_the_game(self):
        self.hand.start()
        self.seats[0].cash = ANTE - 1
        self.assertIs(self.hand.bankrupt_seat(), self.seats[0])
        self.seats[0].cash = ANTE
        self.assertIsNone(self.hand.bankrupt_seat())


class DrawTests(unittest.TestCase):
    def test_draw_replaces_only_the_named_slots(self):
        seats = [Seat("You"), Seat("Dealer")]
        hand = Hand(seats, rng=random.Random(3))
        hand.start()
        before = set(seats[0].cards)
        hand.open_draw({0: [0, 1]})
        self.assertEqual(len(seats[0].cards), 5)
        self.assertEqual(len(before & set(seats[0].cards)), 3, "three cards should be kept")
        self.assertEqual(len(set(seats[0].cards) | set(seats[1].cards)), 10, "no duplicate card")

    def draw_round_one(self, seats, hand):
        hand.start()
        hand.apply("check")
        hand.apply("check")
        return seats, hand

    def test_round_one_ends_in_the_draw_phase(self):
        seats = [Seat("You"), Seat("Dealer")]
        hand = Hand(seats, rng=random.Random(3))
        self.draw_round_one(seats, hand)
        self.assertEqual(hand.phase, "draw")

    def test_draw_opens_the_second_betting_round(self):
        seats = [Seat("You"), Seat("Dealer")]
        hand = Hand(seats, rng=random.Random(3))
        self.draw_round_one(seats, hand)
        hand.open_draw({0: [4], 1: []})
        self.assertEqual(hand.phase, "bet2")
        self.assertTrue(hand.legal_actions())
        hand.apply("call", 0)
        hand.apply("call", 0)
        self.assertEqual(hand.phase, "done")


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.seats = [Seat("You"), Seat("Dealer")]
        self.hand = Hand(self.seats, rng=random.Random(11))
        self.hand.start()
        self.computer = self.seats[1]

    def test_strong_hand_raises_when_it_can(self):
        self.computer.cards = cards("AS KS QS JS TS")
        self.hand.to_act = 1
        action, amount = choose_for_computer(self.hand, self.computer, random.Random(4))
        self.assertEqual(action, "raise")
        self.assertLessEqual(amount, MAX_RAISE)

    def test_rubbish_folds_to_a_big_raise_most_of_the_time(self):
        folds = 0
        for seed in range(20):
            seats = [Seat("You"), Seat("Dealer")]
            hand = Hand(seats, rng=random.Random(seed))
            hand.start()
            hand.apply("raise", MAX_RAISE)
            seats[1].cards = cards("2S 5D 9H JC QD")
            action, _amount = choose_for_computer(hand, seats[1], random.Random(seed))
            if action == "fold":
                folds += 1
            self.assertIn(action, ("fold", "call", "raise"))
        self.assertGreaterEqual(folds, 12)

    def test_policy_only_ever_picks_a_legal_action(self):
        for seed in range(60):
            seats = [Seat("You"), Seat("Dealer")]
            hand = Hand(seats, rng=random.Random(seed))
            hand.start()
            hand.apply("raise", 50)
            pick = choose_for_computer(hand, seats[1], random.Random(seed * 7))
            self.assertIn(pick, hand.legal_for(seats[1]), f"seed {seed}")

    def test_strength_survives_every_kind_of_hand(self):
        """hand_rank returns a lone rank for quads and boats, tuples elsewhere.

        Feeding that straight to len() stopped the banker from betting on a
        full house, so every category is scored here.
        """
        seat = Seat("probe")
        for spec in ("AS KS QS JS TS", "9S 9D 9H 9C 2S", "8S 8D 8H KC KS",
                     "9S 7S 6S 5S 3S", "AS 5S 4D 3H 2C", "7S 7D 7H KC QD",
                     "6S 6D 5H 5C KD", "4S 4D 9H KC QD", "2S 5D 9H JC QD"):
            seat.cards = cards(spec)
            value = strength_of(seat)
            self.assertTrue(0.0 <= value <= 1.0, f"{spec} scored {value}")

    def test_strength_is_ordered_by_hand_quality(self):
        seat = Seat("probe")
        seat.cards = cards("2S 5D 9H JC QD")
        weak = strength_of(seat)
        seat.cards = cards("AS KS QS JS TS")
        strong = strength_of(seat)
        self.assertLess(weak, strong)
        self.assertTrue(0.0 <= weak < strong <= 1.0)
        self.assertEqual(strength_of(Seat("empty")), 0.0)


if __name__ == "__main__":
    unittest.main()
