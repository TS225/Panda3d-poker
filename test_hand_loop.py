"""Hands played start to finish, with no Panda3D in the loop.

Run: ``python test_hand_loop.py``

The point is the bookkeeping the window shows: chips never appear or vanish,
no single bet or raise is larger than 100, betting rounds always terminate,
and the table keeps dealing until a seat cannot ante.
"""

import random
import unittest

import poker_rules as R


def bet_until_round_shows(hand: R.Hand, rng: random.Random, seats: list[R.Seat]) -> None:
    """Play betting actions until the phase leaves ``bet1``/``bet2``."""
    guard = 0
    while hand.phase in ("bet1", "bet2"):
        guard += 1
        self_assert(guard < 40, "betting round never ended")
        seat = hand.seats[hand.to_act]
        actions = hand.legal_actions()
        if seat is seats[0]:
            action, amount = pick_for_player(actions, rng)
        else:
            action, amount = R.choose_for_computer(hand, seat, rng)
        hand.apply(action, amount)
        if action == "raise":
            self_assert(amount <= R.MAX_RAISE, f"raise of {amount} is too big")
        self_assert(hand.money_total == 1000, "chips went missing mid-hand")


def self_assert(condition: bool, message: str) -> None:
    """``assertTrue`` outside a TestCase method, so the loop stays reusable."""
    assert condition, message


def pick_for_player(actions: list[tuple[str, int]], rng: random.Random) -> tuple[str, int]:
    """A plain human policy: usually call, sometimes raise, rarely fold."""
    roll = rng.random()
    raises = [a for a in actions if a[0] == "raise"]
    folds = [a for a in actions if a[0] == "fold"]
    calls = [a for a in actions if a[0] in ("call", "check")]
    if roll < 0.15 and folds:
        return folds[0]
    if roll < 0.55 and raises:
        return raises[rng.randrange(len(raises))]
    return calls[0] if calls else (raises[0] if raises else folds[0])


def play_hand(hand: R.Hand, rng: random.Random, seats: list[R.Seat]) -> None:
    """Ante, bet, draw, bet, showdown - the whole life of one deal."""
    hand.start()
    self_assert(hand.money_total == 1000, "ante lost chips")
    self_assert(all(len(s.cards) == R.HAND_SIZE for s in seats), "bad deal size")
    self_assert(len({c for s in seats for c in s.cards}) == 10, "a card was duplicated")

    bet_until_round_shows(hand, rng, seats)
    if hand.phase == "draw":
        discards = {0: R.draw_slots(seats[0], rng.choice([0, 1, 2, 3, 5])),
                    1: R.draw_slots(seats[1], R.computer_draw_count(seats[1], rng))}
        hand.open_draw(discards)
        for seat in seats:
            self_assert(len(seat.cards) == R.HAND_SIZE, "the draw changed hand size")
        bet_until_round_shows(hand, rng, seats)

    hand.showdown()
    self_assert(hand.phase == "done", "hand did not finish")
    self_assert(hand.money_total == 1000, "the pot was miscounted")


class HandLoopTests(unittest.TestCase):
    def test_two_hundred_hands_keep_the_books_straight(self):
        rng = random.Random(4242)
        seats = [R.Seat("You"), R.Seat("Banker")]
        hands = 0
        finished = False
        while hands < 200:
            hand = R.Hand(seats, rng=rng)
            play_hand(hand, rng, seats)
            hands += 1
            self.assertEqual(1000, sum(seat.cash for seat in seats),
                             f"cash drifted after hand {hands}")
            broke = hand.bankrupt_seat()
            if broke is not None:
                finished = True
                break
        self.assertGreaterEqual(hands, 10, "the table stopped far too early")
        if not finished:
            self.assertLess(min(seat.cash for seat in seats), R.START_CASH)

    def test_a_folded_hand_still_pays_the_pot_out(self):
        rng = random.Random(9)
        seats = [R.Seat("You"), R.Seat("Banker")]
        hand = R.Hand(seats, rng=rng)
        hand.start()
        hand.apply("fold")                    # the first seat gives up
        self.assertEqual("done", hand.phase)
        hand.showdown()                         # awards the pot to the other seat
        self.assertIs(seats[1], hand.winner)
        self.assertEqual(1000, sum(seat.cash for seat in seats))

    def test_the_raise_cap_holds_against_a_greedy_player(self):
        rng = random.Random(17)
        seats = [R.Seat("You", cash=1000), R.Seat("Banker", cash=1000)]
        hand = R.Hand(seats, rng=rng, ante=10)
        hand.start()
        while hand.phase in ("bet1", "bet2"):
            seat = hand.seats[hand.to_act]
            raises = [a for a in hand.legal_for(seat) if a[0] == "raise"]
            if raises:
                action, amount = max(raises)
                self.assertLessEqual(amount, R.MAX_RAISE)
                hand.apply(action, amount)
            else:
                hand.apply(hand.legal_actions()[0][0], hand.legal_actions()[0][1])
            if hand._raises > R.MAX_RAISES_PER_ROUND:
                break
        self.assertLessEqual(hand._raises, R.MAX_RAISES_PER_ROUND)


if __name__ == "__main__":
    unittest.main()
