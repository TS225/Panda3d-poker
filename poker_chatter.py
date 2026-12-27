"""Table talk: what the banker says, and the replies offered back to him.

Pure Python - the app owns the widgets, this module owns the words. Every
event the betting engine can emit has a bank of lines, and the player is
offered three canned replies to answer with (keys ``1``/``2``/``3``, or one
click on the button row). Lines never repeat twice in a row.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

BANKER = "Banker"
PLAYER = "You"

#: Events the betting engine emits, mapped to what the banker says.
LINES = {
    "hand_start": [
        "Deal 'em up. Antee ten, nothin' fancy.",
        "Shuffle, cut, ante. Your call now.",
        "Cards in. What'll you be worth this round?",
    ],
    "player_raise": [
        "Say so. I'll match that for pocket aces, no less.",
        "Noted. I'm keeping my price honest this hand.",
        "You've bought room. I'll see what you've got.",
    ],
    "player_check": [
        "You passed on the price. Nothing added.",
        "Checked it. We'll see about that later.",
        "No chips in from you yet.",
    ],
    "player_call": [
        "You're in it, plain and simple.",
        "Matched. No smoke in that, mind you.",
        "Called it. Now then, what are you holding?",
    ],
    "player_fold": [
        "You folded. Table money's still clean.",
        "Gone. Save your chips for a better set.",
        "Folded it. Suit yourself, partner.",
    ],
    "computer_raise": [
        "I'm raising. My hand says it's worth the chips.",
        "Twenty more in. I don't bluff twice a night.",
        "Put my price up. Follow me or let it go.",
    ],
    "computer_check": [
        "I'm not buying yet. My hand can wait.",
        "Price stays where it is. Your move.",
        "I passed. Watch the cards, not my chips.",
    ],
    "computer_call": [
        "I called. My cards can pay for it.",
        "Matched you. Steady hand, nothing funny.",
        "In on the merits. Show me when you're set.",
    ],
    "computer_fold": [
        "I folded my hand. Nothing here worth the price.",
        "Banker quit. Your chips stay put.",
        "Gone on my side. Take the pot and move on.",
    ],
    "player_wins": [
        "You take the pot. {pot} in chips.",
        "Your hand rides. {pot} goes your way.",
        "You had it. {pot} chips, paid out.",
    ],
    "computer_wins": [
        "Banker takes it. {pot} off your stack.",
        "My hand rode over yours. {pot} chips gone.",
        "I had it. {pot} out of your pocket.",
    ],
    "split": [
        "Kickers tie. We split {pot} down the middle.",
        "Same hand both sides. Half {pot} each.",
    ],
    "draw": [
        "Draw as many as you like. I'll take what I need.",
        "Your discard, my discard, then the last card.",
    ],
    "hand_wins": [
        "Hand to you. Nothing was at stake, but you had it.",
        "Your cards rode. That one goes on the count for you.",
        "You take the hand. Play for nothing still counts for something.",
    ],
    "hand_loses": [
        "My hand, so the count goes to me. No chips changed hands.",
        "Mine rode over yours. Nothing at stake, still mine.",
        "You had it beat. The tally stands against you.",
    ],
    "hand_ties": [
        "Kickers tied. Call it even, then.",
        "Same hand both sides. Nothing to split, so no hard feelings.",
    ],
    "no_bets_start": [
        "No ante, so no betting. Play the hand and let the cards speak.",
        "Nothing at stake this time. Pick your cards and check.",
        "Playing for the hands only. Check when it's your turn.",
    ],
    "bankrupt": [
        "Out of chips on my side. Table's done.",
        "You're broke to the ante. No more hands.",
    ],
    "game_over": [
        "Table closed. Count your stack, partner.",
        "That's the night's work. Chips counted.",
    ],
}

#: Replies the player can answer with, per event that offers them.
REPLIES = {
    "computer_raise": [
        "He don't bluff twice a night, so he means it.",
        "I'll fold before I pay a raise I can't read.",
        "Raise back at him and see who's holding aces.",
        "Match the most I can stand behind, no more.",
    ],
    "computer_wins": [
        "He's cold. I'll bury him by morning.",
        "One hand don't mean much - stack him up slow.",
        "Take my chips and go sit at the bar for a spell.",
        "One bad set don't break a stack of five hundred.",
    ],
    "player_wins": [
        "He can't see it, so I'll rub it in gentle.",
        "Banker's been paid the same as me all night.",
        "Don't gloat, just keep the game running.",
        "My hand had it. Deal on, partner.",
    ],
    "computer_fold": [
        "He folded his price off me - nice and clean.",
        "Table money beats a pot I'll never hold.",
        "Call him a quitter and deal again.",
        "He saved his chips; I took mine.",
    ],
    "split": [
        "Same cards both sides, so half the pot each.",
        "No beef with him - the kickers were tied.",
        "Split it and get straight back in.",
        "Tied kickers both sides - no hard feelings.",
    ],
    "hand_wins": [
        "Playing for nothing and still winning - that counts.",
        "No chips, no brag. Just the tally.",
        "Deal on. The tally is the only score here.",
    ],
    "hand_loses": [
        "Beat on the cards, so I'll take one back next time.",
        "Nothing lost but the count. Deal again.",
        "The cards turned against me. Play on.",
    ],
    "hand_ties": [
        "Even so - no hard feelings.",
        "Tied kickers. Deal 'em again.",
        "Nobody paid for that one, and nobody owes anyone.",
    ],
    "hand_start": [
        "Deal me first. I'll wait on his price.",
        "Ante ten, hold the raise for a real hand.",
        "Let him talk, then read his cards not his mouth.",
        "Ante ten, and no raise till I like my hand.",
    ],
}


@dataclass
class Chatter:
    """Talk tracks its own rng and never repeats a line back to back.

    Parameters
    ----------
    seed: optional seed so a run's banter is reproducible.
    """

    seed: int | None = None

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed if self.seed is not None else 9973)
        self._last: dict[str, str] = {}
        self._offsets: dict[str, int] = {}

    def line(self, event: str, **fmt) -> str:
        """One line of banker talk for ``event``."""
        bank = LINES.get(event)
        if not bank:
            return ""
        pool = [x for x in bank if x != self._last.get(event)] or bank
        choice = self.rng.choice(pool)
        self._last[event] = choice
        return choice.format(**fmt)

    def options(self, event: str, count: int = 3) -> tuple[str, ...]:
        """Up to ``count`` replies the player can answer with.

        The bank is walked round in order, so the same three replies never
        turn up twice in a row and every line gets its turn.
        """
        bank = REPLIES.get(event)
        if not bank:
            return ()
        count = min(count, len(bank))
        offset = self._offsets.get(event, 0)
        picked = tuple(bank[(offset + i) % len(bank)] for i in range(count))
        self._offsets[event] = offset + count
        return picked

    def describe(self, event: str, hand, **fmt) -> tuple[str, tuple[str, ...]]:
        """Banter plus replies for a betting event in one shot.

        ``hand`` is a :class:`poker_rules.Hand`, used for the pot amount.
        """
        amount = getattr(hand, "pot", 0)
        text = self.line(event, pot=amount, **fmt)
        return text, self.options(event)
