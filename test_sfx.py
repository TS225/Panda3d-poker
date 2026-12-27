"""Checks for the synthesised card-handling clips (``poker_sfx``).

Run: ``python test_sfx.py``
"""

import contextlib
import io
import sys
import types
import unittest
import wave

import poker_sfx


class ClipTests(unittest.TestCase):
    def setUp(self):
        self.paths = poker_sfx.ensure_sfx()

    def test_every_gesture_is_written(self):
        self.assertEqual(
            {"slide", "snap", "riffle", "chip", "pot", "talk"},
            set(self.paths))
        for path in self.paths.values():
            self.assertTrue(path.is_file(), path)
            self.assertGreater(path.stat().st_size, 1000, path)

    def test_clips_are_mono_pcm_at_the_stated_rate(self):
        for name, path in self.paths.items():
            with wave.open(str(path), "rb") as fh:
                self.assertEqual(1, fh.getnchannels(), name)
                self.assertEqual(2, fh.getsampwidth(), name)
                self.assertEqual(poker_sfx.RATE, fh.getframerate(), name)
                duration = fh.getnframes() / fh.getframerate()
                self.assertGreater(duration, 0.03, name)
                self.assertLess(duration, 1.0, name)

    def test_clips_are_not_silent_or_clipped(self):
        import array
        for name, path in self.paths.items():
            with wave.open(str(path), "rb") as fh:
                frames = array.array("h", fh.readframes(fh.getnframes()))
            peak = max(abs(frame) for frame in frames)
            self.assertGreater(peak, 3000, f"{name} is silent")
            self.assertLessEqual(peak, 32000, f"{name} clips")

    def test_regenerating_is_deterministic(self):
        first = {name: path.stat().st_size for name, path in self.paths.items()}
        second = {name: path.stat().st_size for name, path in poker_sfx.ensure_sfx().items()}
        self.assertEqual(first, second)


class ReportTests(unittest.TestCase):
    """Where the clip count is said, since the built program has nowhere to print.

    Drive starts the game as its own process with the standard output sent to
    nothing and reads back the file it named with ``--log``, which the launcher
    writes.  A count printed instead is a count nobody sees - the reason a silent
    table could not be told apart from a working one in the release.
    """

    def test_the_line_is_printed_when_the_game_was_started_by_hand(self):
        saved = sys.modules.pop("launcher", None)
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                poker_sfx.report("POKER SFX: 6 of 6 clips open")
            self.assertEqual(out.getvalue().strip(), "POKER SFX: 6 of 6 clips open")
        finally:
            if saved is not None:
                sys.modules["launcher"] = saved

    def test_the_line_goes_to_the_log_when_drive_started_the_game(self):
        lines = []
        fake = types.ModuleType("launcher")
        fake.log_line = lines.append
        saved = sys.modules.get("launcher")
        sys.modules["launcher"] = fake
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                poker_sfx.report("POKER SFX: 6 of 6 clips open")
            self.assertEqual(lines, ["POKER SFX: 6 of 6 clips open"])
            self.assertEqual(out.getvalue(), "")
        finally:
            if saved is None:
                del sys.modules["launcher"]
            else:
                sys.modules["launcher"] = saved


    def test_the_line_goes_to_the_log_when_launcher_is_the_main_module(self):
        """A source run starts it as `python launcher.py`, which is `__main__`."""
        lines = []
        fake = types.ModuleType("__main__")
        fake.log_line = lines.append
        saved = sys.modules["__main__"]
        sys.modules["__main__"] = fake
        try:
            poker_sfx.report("POKER SFX: 6 of 6 clips open")
        finally:
            sys.modules["__main__"] = saved
        self.assertEqual(lines, ["POKER SFX: 6 of 6 clips open"])


class DeviceTests(unittest.TestCase):
    """The back-end named in the same line, because `0 of 6` has two meanings.

    Without a device every clip is a placeholder, so the count says nothing about
    the game; the manager's own name is what tells the two cases apart.
    """

    class Manager:
        def __init__(self, name, valid=True):
            self._name = name
            self.isValid = lambda: valid

        def __str__(self):
            return self._name

    class Base:
        def __init__(self, manager=None):
            self.sfxManagerList = [manager] if manager else []

    def test_the_back_end_is_named(self):
        self.assertEqual("OpenALAudioManager",
                         poker_sfx.device_name(self.Base(self.Manager("OpenALAudioManager"))))
        self.assertEqual("NullAudioManager",
                         poker_sfx.device_name(self.Base(self.Manager("NullAudioManager"))))
        self.assertEqual("no audio manager", poker_sfx.device_name(self.Base()))

    def test_a_device_is_told_from_its_absence(self):
        self.assertTrue(poker_sfx.has_device(self.Base(self.Manager("OpenALAudioManager"))))
        self.assertFalse(poker_sfx.has_device(self.Base(self.Manager("NullAudioManager", False))))
        self.assertFalse(poker_sfx.has_device(self.Base()))


class NameTests(unittest.TestCase):
    """The names Panda3D is handed, and what a refused one comes back as.

    Panda3D reads a plain string as one of its own paths, so an absolute Windows
    name is not a name to it and ``loadSfx`` answers with a placeholder that plays
    nothing and raises nothing: the table looks quiet rather than broken.
    """

    class Placeholder:
        """What Panda3D gives back for a file it could not open."""

        def getType(self):
            return "NullAudioSound"

        def getName(self):
            return ""

    class Clip:
        """A real clip: the type underneath is the audio sound, and it has a name."""

        def getType(self):
            return "OpenALAudioSound"

        def getName(self):
            return "chip.wav"

    def setUp(self):
        self.paths = poker_sfx.ensure_sfx()

    def test_the_names_are_ones_without_backslashes(self):
        for name, path in self.paths.items():
            names = poker_sfx.panda_names(path)
            self.assertTrue(names, name)
            for spelling in names:
                self.assertNotIn("\\", spelling, f"{name}: {spelling}")

    def test_the_first_name_is_panda3ds_own(self):
        # on Windows that is `/c/dir/file`; on this box the absolute path is already
        # Panda3D's form, so the same name comes back
        first = poker_sfx.panda_names(self.paths["chip"])[0]
        self.assertTrue(first.startswith("/"), first)

    def test_a_relative_name_is_offered_too(self):
        names = poker_sfx.panda_names(self.paths["chip"])
        self.assertIn("sounds/chip.wav", names)

    def test_a_placeholder_is_recognised(self):
        self.assertTrue(poker_sfx.is_null(None))
        self.assertTrue(poker_sfx.is_null(self.Placeholder()))
        self.assertFalse(poker_sfx.is_null(self.Clip()))

    def test_load_clip_gives_back_nothing_when_panda3d_refuses_every_name(self):
        class Loader:
            def load_sfx(self, name):
                return NameTests.Placeholder()

        self.assertIsNone(poker_sfx.load_clip(Loader(), self.paths["chip"]))

    def test_load_clip_keeps_the_first_name_that_works(self):
        seen = []

        class Loader:
            def load_sfx(self, name):
                seen.append(name)
                return NameTests.Clip() if name.startswith("/") else NameTests.Placeholder()

        clip = poker_sfx.load_clip(Loader(), self.paths["chip"])
        self.assertIsInstance(clip, NameTests.Clip)
        self.assertEqual(seen, [poker_sfx.panda_names(self.paths["chip"])[0]])


if __name__ == "__main__":
    unittest.main()
