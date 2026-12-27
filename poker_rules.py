"""Five-card-draw poker rules for two seats - pure Python, no Panda3D.

Everything the table needs to know about cards, hands, chips and betting lives
here so it can be unit-tested headless (see test_poker.py):

    Card            a rank/suit pair, sortable and printable
    hand_rank()     comparable strength tuple for five cards
    Hand            one deal: ante, betting round, draw, betting round, showdown
    choose_for_computer()  simple opponent policy

Money rules (as requested): both seats start with 500 chips and a single bet
or raise may never be larger than MAX_RAISE (100).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

RANK_NAMES = {14: "A", 13: "K", 12: "Q", 11: "J"}
SUIT_NAMES = {0: "C", 1: "D", 2: "H", 3: "S"}      # clubs diamonds hearts spades
SUIT_LABEL = {0: "clubs", 1: "diamonds", 2: "hearts", 3: "spades"}

START_CASH = 500
ANTE = 10
MAX_RAISE = 100
HAND_SIZE = 5
MAX_RAISES_PER_ROUND = 3          # keeps the betting round from ping-ponging forever

# Hand categories, strongest first (returned as the first element of hand_rank)
ROYAL, STRAIGHT_FLUSH, QUADS, FULL_HOUSE = 9, 8, 7, 6
FLUSH, STRAIGHT, TRIPS, TWO_PAIR, PAIR, HIGH = 5, 4, 3, 2, 1, 0
CATEGORY_NAME = {
    ROYAL: "royal flush", STRAIGHT_FLUSH: "straight flush", QUADS: "four of a kind",
    FULL_HOUSE: "full house", FLUSH: "flush", STRAIGHT: "straight",
    TRIPS: "three of a kind", TWO_PAIR: "two pair", PAIR: "one pair", HIGH: "high card",
}


class Card:
    """One playing card. Rank 2..14 (14 = ace), suit 0..3."""

    __slots__ = ("rank", "suit")

    def __init__(self, rank: int, suit: int) -> None:
        if not 2 <= rank <= 14:
            raise ValueError(f"bad rank {rank}")
        if not 0 <= suit <= 3:
            raise ValueError(f"bad suit {suit}")
        self.rank = rank
        self.suit = suit

    def __repr__(self) -> str:
        return f"Card({self.rank}, {self.suit})"

    @property
    def name(self) -> str:
        return f"{RANK_NAMES.get(self.rank, str(self.rank))}{SUIT_NAMES[self.suit]}"

    @property
    def label(self) -> str:
        """Human wording used by the chatter, e.g. 'pair of aces'."""
        return f"{RANK_NAMES.get(self.rank, str(self.rank))} of {SUIT_LABEL[self.suit]}"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Card):
            return NotImplemented
        return (self.rank, self.suit) == (other.rank, other.suit)

    def __hash__(self) -> int:
        return hash((self.rank, self.suit))

    def __lt__(self, other: "Card") -> bool:
        return (self.rank, self.suit) < (other.rank, other.suit)


def fresh_deck() -> list[Card]:
    return [Card(rank, suit) for rank in range(2, 15) for suit in range(4)]


def hand_rank(cards: list[Card]) -> tuple:
    """Comparable strength of a five-card hand: higher tuple wins.

    Returns ``(category, primary, secondary)`` where the trailing elements
    break ties (kickers, and the low card of a wheel for straights).
    """
    if len(cards) != HAND_SIZE:
        raise ValueError("need exactly five cards")

    ranks = sorted((c.rank for c in cards), reverse=True)
    counts = {}
    for rank in ranks:
        counts[rank] = counts.get(rank, 0) + 1

    groups = sorted(counts, key=lambda r: (counts[r], r), reverse=True)
    pattern = tuple(counts[r] for r in groups)

    flush = len({c.suit for c in cards}) == 1
    straight, wheel = _straight_info(ranks)

    if flush and straight:
        cat = ROYAL if ranks[0] == 14 and ranks[-1] == 10 else STRAIGHT_FLUSH
        return (cat, ranks[0], tuple(ranks))

    if pattern[0] == 4:
        return (QUADS, groups[0], groups[1])

    if pattern[0] == 3 and pattern[1] == 2:
        return (FULL_HOUSE, groups[0], groups[1])

    if flush:
        return (FLUSH, 0, tuple(ranks))

    if straight:
        return (STRAIGHT, 14 if 14 in ranks else ranks[0], tuple(sorted(ranks)))

    if pattern[0] == 3:
        kickers = tuple(r for r in ranks if counts[r] != 3)
        return (TRIPS, groups[0], kickers)

    if pattern[0] == 2 and pattern[1] == 2:
        pair_ranks = tuple(r for r in groups if counts[r] == 2)
        kicker = tuple(r for r in ranks if counts[r] == 1)
        return (TWO_PAIR, pair_ranks, kicker)

    if pattern[0] == 2:
        kicker = tuple(r for r in ranks if counts[r] == 1)
        return (PAIR, groups[0], kicker)

    return (HIGH, 0, tuple(ranks))


def _straight_info(ranks: list[int]) -> tuple[bool, bool]:
    """(is_straight, is_wheel) for five sorted-descending ranks."""
    if len(set(ranks)) != 5:
        return False, False
    if ranks[0] - ranks[-1] == 4 and len(set(ranks)) == 5:
        return True, False
    if set(ranks) == {14, 5, 4, 3, 2}:          # the wheel: A-5-4-3-2
        return True, True
    return False, False


RANK_WORD = {2: "deuce", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
             8: "eight", 9: "nine", 10: "ten", 11: "jack", 12: "queen",
             13: "king", 14: "ace"}


def _plural(rank: int) -> str:
    """Poker phrasing for a rank: 'deuces', 'aces', 'kings'."""
    word = RANK_WORD.get(rank, str(rank))
    if rank == 2:
        return "deuces"
    if rank == 14:
        return "aces"
    return word + "s"


def describe(rank_tuple: tuple) -> str:
    """Spoken form for the chatter, e.g. 'full house, deuces full of aces'."""
    cat = rank_tuple[0]
    if cat in (ROYAL, STRAIGHT_FLUSH, FLUSH, STRAIGHT, HIGH):
        return CATEGORY_NAME[cat]
    if cat == FULL_HOUSE:
        return f"full house, {_plural(rank_tuple[1])} full of {_plural(rank_tuple[2])}"
    if cat == QUADS:
        return f"four {_plural(rank_tuple[1])}"
    if cat == TRIPS:
        return f"three {_plural(rank_tuple[1])}"
    if cat == TWO_PAIR:
        return "two pair, " + " and ".join(_plural(r) for r in rank_tuple[1])
    if cat == PAIR:
        return f"pair of {_plural(rank_tuple[1])}"
    return CATEGORY_NAME.get(cat, "something")


@dataclass
class Seat:
    """One player at the table."""

    name: str
    cash: int = START_CASH
    bet: int = 0
    cards: list[Card] = field(default_factory=list)
    folded: bool = False

    def commit(self, amount: int) -> None:
        if amount > self.cash:
            raise ValueError(f"{self.name} cannot spend {amount} with {self.cash} chips")
        self.cash -= amount
        self.bet += amount


class Hand:
    """A single deal.

    Flow: ``start()`` (ante + deal) -> betting round -> ``open_draw()`` (optional
    replacements) -> betting round -> ``showdown()``. Fold ends it early.
    The betting phase exposes ``legal_actions()`` and ``legal_for(seat)``.
    """

    def __init__(self, seats: list[Seat], rng: random.Random | None = None,
                 ante: int = ANTE, no_bets: bool = False) -> None:
        self.seats = seats
        self.rng = rng or random.Random()
        self.ante = ante
        # "play without bets": nothing is at risk, so there is no ante and the
        # only betting action is a check. The hand is played for its own sake
        # and scored by hands won, which is what makes a table workable when a
        # seat has nothing to ante with.
        self.no_bets = no_bets
        self.pot = 0
        self.phase = "idle"          # idle | bet1 | draw | bet2 | done
        self.to_act = 0
        self._acted: set[int] = set()
        self._raises = 0
        self._awarded = False
        self.winner: Seat | None = None
        self.reason = ""
        self.log: list[str] = []
        self.deck: list[Card] = []

    # ------------------------------------------------------------------ setup
    def start(self) -> None:
        """Ante both seats, shuffle and deal five cards each."""
        self.deck = fresh_deck()
        self.rng.shuffle(self.deck)
        for seat in self.seats:
            seat.bet = 0
            seat.folded = False
            seat.cards = []
        for seat in self.seats:
            if self.no_bets:
                continue
            amount = min(self.ante, seat.cash)
            seat.commit(amount)
            self.pot += amount
        for _ in range(HAND_SIZE):
            for seat in self.seats:
                seat.cards.append(self.deck.pop())
        for seat in self.seats:
            seat.cards.sort(reverse=True)
        self.phase = "bet1"
        self.to_act = 0
        self._acted, self._raises, self._awarded = set(), 0, False
        self.log.append("no bets: pot 0" if self.no_bets else f"ante {self.ante}: pot {self.pot}")

    # ---------------------------------------------------------------- betting
    def legal_actions(self) -> list[tuple[str, int]]:
        """Actions the seat to act may take, as (action, amount) pairs."""
        seat = self.seats[self.to_act]
        return self.legal_for(seat)

    def legal_for(self, seat: Seat) -> list[tuple[str, int]]:
        if self.no_bets:
            return [("check", 0)]
        other = self.other(seat)
        need = max(0, other.bet - seat.bet)
        if need > seat.cash:
            return [("fold", 0)]
        actions: list[tuple[str, int]] = [("call", need)]
        room = min(MAX_RAISE, seat.cash - need)
        if room > 0 and self._raises < MAX_RAISES_PER_ROUND:
            for chip in (20, 50, MAX_RAISE):
                if chip <= room:
                    actions.append(("raise", chip))
            if room not in (20, 50, MAX_RAISE):
                actions.append(("raise", room))
        if seat.bet > 0 or need > 0:
            actions.append(("fold", 0))
        else:
            actions.append(("check", 0))
        return actions

    def other(self, seat: Seat) -> Seat:
        return self.seats[1] if self.seats[0] is seat else self.seats[0]

    def apply(self, action: str, amount: int = 0) -> str:
        """Play one betting action for the seat to act."""
        seat = self.seats[self.to_act]
        if action == "fold":
            seat.folded = True
            self.winner = self.other(seat)
            self.reason = "fold"
            self.phase = "done"
            self.log.append(f"{seat.name} folds")
            return "fold"
        if action == "check":
            self.log.append(f"{seat.name} checks")
        elif action == "call":
            seat.commit(amount)
            self.pot += amount
            self.log.append(f"{seat.name} calls {amount}")
        elif action == "raise":
            need = max(0, self.other(seat).bet - seat.bet)
            raised = self._clamp_raise(seat, amount)
            seat.commit(need + raised)
            self.pot += need + raised
            self.log.append(f"{seat.name} raises {raised} to bet {seat.bet}")
        else:
            raise ValueError(f"unknown action {action}")
        opponent = 1 - self.seats.index(seat)
        if action in ("call", "check") and opponent in self._acted:
            self._end_betting_phase()
        else:
            self.to_act = opponent
            self._acted.update({self.seats.index(seat), opponent})
            if action == "raise":
                self._raises += 1
        return action

    def _clamp_raise(self, seat: Seat, amount: int) -> int:
        """A raise can never exceed MAX_RAISE, nor the seat's chips."""
        other = self.other(seat)
        need = max(0, other.bet - seat.bet)
        limit = min(MAX_RAISE, seat.cash - need)
        return max(0, min(amount, limit))

    def _end_betting_phase(self) -> None:
        if self.phase == "bet1":
            self.phase = "draw"
            self.log.append("both seats in - show cards, offer the draw")
        elif self.phase == "bet2":
            self.showdown()

    def open_draw(self, discards: dict[int, list[int]]) -> None:
        """Replace cards: {seat index: [card slots to throw away]} (max five).

        A card that is not thrown away keeps its slot, so what you see on the
        felt is still what you hold - the row is never re-sorted under your eyes.
        """
        self.phase = "bet2"
        self._acted, self._raises = set(), 0
        for index, slots in discards.items():
            seat = self.seats[index]
            slots = [s for s in slots if 0 <= s < len(seat.cards)][:HAND_SIZE]
            for slot in sorted(slots, reverse=True):
                seat.cards[slot] = self.deck.pop()
            if slots:
                self.log.append(f"{seat.name} draws {len(slots)}")

    def showdown(self) -> None:
        if self._awarded:                       # pot already handed out (fold ended it)
            return
        self.phase = "done"
        live = [seat for seat in self.seats if not seat.folded]
        if len(live) == 1:
            self.winner = live[0]
            self.reason = "fold"
        else:
            ranks = [hand_rank(seat.cards) for seat in live]
            best = max(range(len(live)), key=lambda i: ranks[i])
            if len(set(ranks)) == 1:
                self.winner = None
                self.reason = "split"
            else:
                self.winner = live[best]
                self.reason = CATEGORY_NAME[ranks[best][0]]
        if self.winner is not None:
            won = self.pot
            self.winner.cash += won
            self.pot = 0
            self._awarded = True
            self.log.append(f"{self.winner.name} wins {won} ({self.reason})")
        else:
            won = self.pot // len(live)
            for seat in live:
                seat.cash += won
            self.pot = self.pot - won * len(live)
            self._awarded = True
            self.log.append("split pot")

    # ------------------------------------------------------------------ chips
    @property
    def chips(self) -> tuple:
        return tuple(seat.cash for seat in self.seats)

    @property
    def money_total(self) -> int:
        """Cash on both seats plus the pot - never changes during a hand."""
        return sum(self.chips) + self.pot

    def bankrupt_seat(self) -> Seat | None:
        """A seat that cannot ante. Without bets nothing is at risk, so no seat
        is ever bankrupt and the table keeps dealing."""
        if self.no_bets:
            return None
        for seat in self.seats:
            if seat.cash < max(1, self.ante):
                return seat
        return None


def draw_slots(seat: Seat, count: int) -> list[int]:
    """Which card slots a seat would throw away: singles first, low ranks first."""
    if count <= 0 or not seat.cards:
        return []
    counts: dict[int, int] = {}
    for card in seat.cards:
        counts[card.rank] = counts.get(card.rank, 0) + 1
    order = sorted(range(len(seat.cards)),
                   key=lambda i: (counts[seat.cards[i].rank], seat.cards[i].rank))
    return sorted(order[:min(count, len(seat.cards))])


def computer_draw_count(seat: Seat, rng: random.Random | None = None) -> int:
    """How many cards the banker draws - a weak hand draws more."""
    rng = rng or random.Random()
    strength = strength_of(seat)
    if strength > 0.60:
        return 0
    if strength > 0.35:
        return 1
    if strength > 0.18:
        return 2
    return min(HAND_SIZE, 3 + rng.randrange(3))


def strength_of(seat: Seat) -> float:
    """0 (nothing) .. 1 (nuts-ish) for the seat's current five cards."""
    if len(seat.cards) != HAND_SIZE:
        return 0.0
    cat, _, kicker = hand_rank(seat.cards)
    base = {ROYAL: 1.0, STRAIGHT_FLUSH: 0.95, QUADS: 0.88, FULL_HOUSE: 0.76,
            FLUSH: 0.66, STRAIGHT: 0.52, TRIPS: 0.4, TWO_PAIR: 0.28,
            PAIR: 0.15, HIGH: 0.02}[cat]
    # hand_rank hands back a rank for quads and a full house, a tuple of
    # kickers for the rest, so both shapes are counted, not measured.
    kickers = kicker if isinstance(kicker, tuple) else ((kicker,) if kicker else ())
    top = max(card.rank for card in seat.cards)
    return min(1.0, base + 0.02 * (top / 14.0) + 0.01 * len(kickers))


def choose_for_computer(hand: Hand, seat: Seat, rng: random.Random | None = None) -> tuple[str, int]:
    """Cheap, readable opponent policy: raise good hands, fold bad ones."""
    rng = rng or random.Random()
    actions = hand.legal_for(seat)
    strength = strength_of(seat)
    other = hand.other(seat)
    pressure = max(0, other.bet - seat.bet)

    fold = [a for a in actions if a[0] == "fold"]
    raises = [a for a in actions if a[0] == "raise"]
    calls = [a for a in actions if a[0] == "call"]
    check = [a for a in actions if a[0] == "check"]

    if pressure == 0:
        # Nothing to answer: strong hands squeeze the pot, weak ones just check.
        if raises and (strength > 0.55 or (strength > 0.3 and rng.random() < 0.35)):
            pick = max(raises) if strength > 0.75 else raises[rng.randrange(len(raises))]
            return pick
        if check:
            return check[0]
        return calls[0] if calls else fold[0]

    if strength < 0.16 and rng.random() < 0.8:
        return fold[0] if fold else calls[0]
    if strength > 0.7 and raises and rng.random() < 0.75:
        return raises[rng.randrange(len(raises))]
    return calls[0] if calls else (fold[0] if fold else check[0])
