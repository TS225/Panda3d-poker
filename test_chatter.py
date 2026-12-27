"""Checks for the table talk (``poker_chatter``).

Run: ``python test_chatter.py``
"""

import unittest

import poker_chatter


class LineTests(unittest.TestCase):
    def setUp(self):
        self.talk = poker_chatter.Chatter(seed=7)

    def test_every_event_the_engine_emits_has_a_line(self):
        events = {"hand_start", "player_call", "player_raise", "player_check",
                  "player_fold", "computer_call", "computer_raise",
                  "computer_check", "computer_fold", "draw", "player_wins",
                  "computer_wins", "split", "bankrupt", "game_over"}
        missing = {event for event in events if not poker_chatter.LINES.get(event)}
        self.assertEqual(set(), missing)

    def test_reply_events_also_have_lines(self):
        for event in poker_chatter.REPLIES:
            self.assertIn(event, poker_chatter.LINES, event)

    def test_lines_are_filled_in(self):
        line = self.talk.line("player_wins", pot=120)
        self.assertIn("120", line)
        self.assertNotIn("{", line)

    def test_a_line_is_never_repeated_twice_in_a_row(self):
        bank = poker_chatter.LINES["hand_start"]
        seen = [self.talk.line("hand_start") for _ in range(len(bank) * 3)]
        for earlier, later in zip(seen, seen[1:]):
            self.assertNotEqual(earlier, later)

    def test_unknown_events_are_quiet(self):
        self.assertEqual("", self.talk.line("no_such_event"))
        self.assertEqual((), self.talk.options("no_such_event"))


class OptionTests(unittest.TestCase):
    def setUp(self):
        self.talk = poker_chatter.Chatter(seed=11)

    def test_three_options_are_offered(self):
        for event in poker_chatter.REPLIES:
            lines = self.talk.options(event)
            self.assertLessEqual(len(lines), 3, event)
            self.assertEqual(len(set(lines)), len(lines), event)
            self.assertTrue(all(line.strip() for line in lines), event)

    def test_options_do_not_repeat_the_previous_set(self):
        event = "computer_raise"
        first = set(self.talk.options(event))
        self.assertEqual(3, len(first))
        second = self.talk.options(event)
        self.assertEqual(3, len(second))
        self.assertNotEqual(first, set(second))

    def test_describe_returns_both_halves(self):
        class FakeHand:
            pot = 90

        text, options = self.talk.describe("computer_raise", FakeHand())
        self.assertTrue(text)
        self.assertEqual(3, len(options))


if __name__ == "__main__":
    unittest.main()
