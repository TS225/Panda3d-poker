# Poker 2.0

Two-player poker at a saloon table: you against the banker.  Five-card draw, ante
ten, 500 chips each, and no bet or raise above 100.  The banker bets on what he is
holding and talks while he does it.

V 2.0 includes some feature and performance improvements.

## Playing

Your five cards sit in the near row face up; the banker's five show their backs
until the showdown.  The keys in front of you never change:

| Key | What it does |
|---|---|
| 1 - 5 | the raise steps |
| 6 | the passive action: call, or keep all at the draw |
| 7 | fold |
| 8 | switch the draw mode: **auto** takes the weakest cards from the raise step, **manual** marks each card on the felt |
| Go plate | commits a manual draw |
| Esc / q | leave the saloon; the final cash is printed |

## The files

| File | What it is |
|---|---|
| `poker_v1.py` | the table, the hand cycle and the answers you can give |
| `poker_rules.py` | the rules and the hand evaluation |
| `poker_table.py` | deals, chips, the felt's slot numbers, the banker's policy |
| `poker_geom.py`, `poker_art.py` | the geometry, and the textures drawn on first run |
| `poker_props.py` | the furniture on the felt |
| `poker_chatter.py` | the banker's banter and your three replies |
| `poker_sfx.py` | the six clips, built on first run |
| `run_poker.py` | the entry point the Windows executable is compiled from |
| `game_version.py` | the version the release carries |
| `test_*.py` | the eight checks that come with the game |
| `assets/`, `sounds/` | what the game drew and built for the release |
| `UNLICENSE.txt` | the licence of the game |
| `licenses/` | the licences of the libraries the release carries |

## Running it from source

```
pip install panda3d pillow
python poker_v1.py
```

`--offscreen` runs it with no window, for a smoke test.  Run it from this folder:
the table loads `assets/` and `sounds/` by paths beside the script, and writes them
there if they are not there yet.

## Running it on Windows

Unzip `Poker-2.0-windows` anywhere, then double-click `Poker.exe`.  Nothing is
installed: Panda3D and Pillow are compiled into the program.  Keep the folder
writable - the table draws its card faces into `assets/` and its clips into
`sounds/` on the first run, and writes `poker-crash.log` beside itself if it stops.

## Licence

The game is public domain under the Unlicense (`UNLICENSE.txt`); the pictures and
clips it generates are part of it.  Panda3D (BSD-3-Clause) and Pillow (its own
free licence) are compiled into the executable and keep their licences, in
`licenses/`.
