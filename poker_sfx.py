"""Card-handling sounds, synthesised in pure Python into ``sounds/``.

No audio files in the repo: every wav below is written on first run, the way
``skijump_v2/ski_sound.py`` does it. All clips are short, mono, 16-bit.

    slide   a card hissing across the felt
    snap    a card landing square
    riffle  the pack being squared up
    chip    one clay chip pushed in
    pot     chips gathered for the showdown
    talk    a light wood tap under a line of chatter
"""

from __future__ import annotations

import array
import math
import os
import random
import sys
import wave
from pathlib import Path

RATE = 22050


def sounds_dir() -> Path:
    """The ``sounds/`` folder next to this file (created on first run)."""
    home = Path(os.environ.get("DRIVE_GAME_DIR") or Path(__file__).resolve().parent)
    path = home / "sounds"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write(name: str, samples: list[float], peak: float = 0.75,
           bits: int = 16) -> Path:
    """Quantise a float sample list into a mono wav file."""
    top = max(peak, max(abs(s) for s in samples) if samples else peak)
    scaled = array.array("h", [int(max(-1.0, min(1.0, s / top)) * 32000) for s in samples])
    path = sounds_dir() / f"{name}.wav"
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(bits // 8)
        fh.setframerate(RATE)
        fh.writeframes(scaled.tobytes())
    return path


def _envelope(t: float, attack: float, decay: float) -> float:
    """Ramp up over ``attack``, fall off over ``decay`` (both in seconds)."""
    if t < 0:
        return 0.0
    if t < attack:
        return t / attack
    return math.exp(-(t - attack) / max(decay, 1e-5))


def _noise_hit(duration: float, rng: random.Random, attack: float = 0.004,
               decay: float = 0.09, gain: float = 0.5, cutoff: float = 0.35,
               pitch: float = 900.0) -> list[float]:
    """Filtered noise: paper and felt, never a beep."""
    n = int(duration * RATE)
    out = [0.0] * n
    prev = 0.0
    for i in range(n):
        t = i / RATE
        raw = rng.uniform(-1.0, 1.0)
        prev = cutoff * prev + (1.0 - cutoff) * raw      # cheap low-pass
        out[i] = gain * prev * _envelope(t, attack, decay)
    return out


def _tone(duration: float, freq: float, gain: float = 0.4, decay: float = 0.12,
          wobble: float = 0.0) -> list[float]:
    """A struck-timber tone with a little pitch wobble."""
    n = int(duration * RATE)
    out = [0.0] * n
    for i in range(n):
        t = i / RATE
        f = freq * (1.0 + wobble * math.sin(2 * math.pi * 6 * t))
        body = math.sin(2 * math.pi * f * t) + 0.35 * math.sin(4 * math.pi * f * t)
        out[i] = gain * body * _envelope(t, 0.002, decay)
    return out


def _mix(*parts: list[float]) -> list[float]:
    """Overlay sample lists, padding the shorter ones."""
    n = max(len(p) for p in parts)
    out = [0.0] * n
    for part in parts:
        for i, value in enumerate(part):
            out[i] += value
    return out


def _pad(part: list[float], offset: float) -> list[float]:
    """Delay a clip by inserting silence in front of it."""
    lead = int(offset * RATE)
    return [0.0] * lead + part


# ---------------------------------------------------------------------------
# one file per gesture
# ---------------------------------------------------------------------------
def slide(rng: random.Random | None = None) -> Path:
    rng = rng or random.Random(11)
    body = _noise_hit(0.30, rng, attack=0.02, decay=0.14, gain=0.42, cutoff=0.55)
    tap = _tone(0.06, 1500, gain=0.16, decay=0.05)
    return _write("slide", _mix(body, _pad(tap, 0.22)))


def snap(rng: random.Random | None = None) -> Path:
    rng = rng or random.Random(23)
    thud = _tone(0.16, 190, gain=0.5, decay=0.07)
    tick = _noise_hit(0.09, rng, attack=0.001, decay=0.03, gain=0.3, cutoff=0.2)
    return _write("snap", _mix(thud, tick))


def riffle(rng: random.Random | None = None) -> Path:
    rng = rng or random.Random(31)
    parts = []
    for k in range(7):
        burst = _noise_hit(0.07, rng, attack=0.001, decay=0.02, gain=0.34, cutoff=0.28)
        parts.append(_pad(burst, 0.03 + 0.028 * k))
    return _write("riffle", _mix(*parts))


def chip(rng: random.Random | None = None) -> Path:
    rng = rng or random.Random(5)
    click = _tone(0.09, 2100, gain=0.3, decay=0.025)
    body = _noise_hit(0.05, rng, attack=0.001, decay=0.02, gain=0.2, cutoff=0.15)
    return _write("chip", _mix(click, body))


def pot(rng: random.Random | None = None) -> Path:
    rng = rng or random.Random(13)
    parts = [_pad(_tone(0.08, 1800 + 220 * k, gain=0.26, decay=0.03), 0.05 * k)
             for k in range(5)]
    body = _noise_hit(0.20, rng, attack=0.002, decay=0.09, gain=0.18, cutoff=0.2)
    return _write("pot", _mix(*parts, body))


def talk(rng: random.Random | None = None) -> Path:
    rng = rng or random.Random(2)
    knock = _tone(0.10, 320, gain=0.28, decay=0.05)
    return _write("talk", _mix(knock, _noise_hit(0.05, rng, gain=0.12, cutoff=0.3)))


def ensure_sfx() -> dict[str, Path]:
    """Regenerate every clip (they are deterministic, ~0.1 s total)."""
    return {"slide": slide(), "snap": snap(), "riffle": riffle(), "chip": chip(),
            "pot": pot(), "talk": talk()}


# ---------------------------------------------------------------------------
# handing a clip to Panda3D so it actually plays
# ---------------------------------------------------------------------------
def panda_names(path: Path) -> list[str]:
    """The names Panda3D might open this file by, the likeliest first.

    Panda3D reads a plain string as one of its own paths.  An absolute Windows
    name - `C:\\Users\\...\\sounds\\chip.wav`, which is what a path built here is
    on that system - is not such a name: the file layer answers "expected
    Unix-style path", and ``loadSfx`` then hands back a sound that plays nothing
    and raises nothing.  That is how the table went silent in the release while
    its pictures loaded.

    ``Filename.from_os_specific`` answers the form Panda3D uses on Windows
    (`/c/users/...`), and a bare name is what the station's songs are opened by:
    looked for in the folder the program started in.
    """
    text = str(path)
    names: list[str] = []
    try:
        from panda3d.core import Filename     # only needed to speak to the engine

        panda = Filename.from_os_specific(text)
        for meth in ("getFullpath", "get_fullpath"):
            fn = getattr(panda, meth, None)
            if fn is not None:
                names.append(str(fn()))
                break
        else:
            names.append(str(panda))
    except Exception:                       # noqa: BLE001 - no Panda3D to please
        pass
    slash = text.replace("\\", "/")
    for extra in (text, slash):
        if extra not in names:
            names.append(extra)
    try:
        here = os.path.relpath(text, os.getcwd()).replace("\\", "/")
    except ValueError:                      # another drive on Windows
        here = ""
    if here and here not in names:
        names.append(here)
    return names


def is_null(sound) -> bool:
    """Whether Panda3D gave back its placeholder rather than a clip.

    The Python type is ``AudioSound`` either way on this Panda3D, so the type has
    to be read off the object underneath; a placeholder carries no name and no
    length.  Checking for ``None`` is not enough - it is never ``None``.
    """
    if sound is None:
        return True
    get_type = getattr(sound, "getType", None) or getattr(sound, "get_type", None)
    if get_type is not None and "NullAudioSound" in str(get_type()):
        return True
    get_name = getattr(sound, "getName", None) or getattr(sound, "get_name", None)
    if get_name is not None:
        return not str(get_name())
    length = getattr(sound, "length", None)
    if callable(length):
        length = length()
    return length is not None and float(length) <= 0.0


def load_clip(loader, path: Path):
    """The clip, loaded by the first name Panda3D will open; None if none of them."""
    for name in panda_names(path):
        try:
            sound = loader.load_sfx(name)
        except Exception:                   # noqa: BLE001 - the next name may work
            continue
        if not is_null(sound):
            return sound
    return None


def has_device(base) -> bool:
    """Whether this process has an audio device to play anything through."""
    managers = getattr(base, "sfxManagerList", None) or []
    manager = managers[0] if managers else getattr(base, "musicManager", None)
    if manager is None:
        return False
    valid = getattr(manager, "isValid", None) or getattr(manager, "is_valid", None)
    return bool(valid()) if valid is not None else True


def device_name(base) -> str:
    """The back-end by name, so a count of zero can be read correctly.

    A run started with `audio-library-name null` has no device at all: every clip
    is a placeholder however well the file is named, and `0 of 6` means nothing
    about the game.  Panda3D's own manager says which case this is - its string is
    `OpenALAudioManager` or `NullAudioManager`.
    """
    managers = getattr(base, "sfxManagerList", None) or []
    manager = managers[0] if managers else getattr(base, "musicManager", None)
    if manager is None:
        return "no audio manager"
    return str(manager).split("\n")[0]


def report(text: str) -> None:
    """Say one thing where whoever started the game can read it back.

    Drive starts this game as its own process, with no console and the child's
    standard output sent to nothing, and reads instead the file it named with
    ``--log``.  A plain ``print`` of how many clips opened would therefore vanish
    in exactly the build a player has.  The launcher module is already loaded in
    that process, so its ``log_line`` - which writes that file - is the way in.
    Started from a command line the launcher is not there, and the line is printed.
    A source run starts it as `python launcher.py`, which makes that file the main
    module rather than a module called `launcher`, so both names are looked at.
    """
    for name in ("launcher", "__main__"):
        log_line = getattr(sys.modules.get(name), "log_line", None)
        if log_line is not None:
            log_line(text)
            return
    print(text)


if __name__ == "__main__":
    for name, path in sorted(ensure_sfx().items()):
        print(f"{name:7s} {path.name} {path.stat().st_size} bytes")
