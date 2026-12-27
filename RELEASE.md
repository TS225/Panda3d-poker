# Poker 2.0 - the release described

Version **2.0.0** (`game_version.py`), built 26 December 2026.  Everything below is measured from this folder as it stands.

## 1. What this folder is

Poker: five-card draw against the banker at a saloon table, ante ten, bets capped at 100, with the banker's policy and his banter.

The program in Python, ready to run with a Panda3D of your own.  `README.md` says what it is, how to play it and how to run it; `UNLICENSE.txt` is its licence, and `licenses/` holds the licences of the libraries it uses.

Run it from this folder with `poker_v1.py`.

8 `test_*.py` files are the game's own checks, kept with the source.  Run each one on its own, `python test_art.py`, on the same Panda3D: a game and its art is a lot of memory, and the engine wants one window per process.

## 2. The files at the top of the folder

| File | Size |
|---|---
| poker_v1.py | 43.5 KiB |
| poker_art.py | 24.1 KiB |
| test_flow.py | 19.2 KiB |
| poker_table.py | 17.3 KiB |
| poker_rules.py | 16.7 KiB |
| test_button.py | 14.4 KiB |
| test_poker.py | 10.8 KiB |
| poker_sfx.py | 10.4 KiB |
| poker_geom.py | 7.7 KiB |
| test_sfx.py | 7.7 KiB |
| poker_chatter.py | 7.5 KiB |
| poker_props.py | 7.3 KiB |
| test_no_bets.py | 6.4 KiB |
| test_hand_loop.py | 4.9 KiB |
| info.txt | 4.3 KiB |
| run_poker.py | 4.0 KiB |
| test_art.py | 3.3 KiB |
| UNLICENSE.txt | 2.9 KiB |
| README.md | 2.5 KiB |
| test_chatter.py | 2.5 KiB |
| RELEASE.md | 2.2 KiB |
| game_version.py | 1.2 KiB |

## 3. The folders in it

| Folder | Files | Size |
|---|---|---
| assets/ | 67 | 781.0 KiB |
| licenses/ | 3 | 79.1 KiB |
| sounds/ | 6 | 51.8 KiB |

The folders the program writes while it runs - logs, caches, generated art - are not in this inventory because a shipped folder has none of them yet.
## 4. What is in it, and under what licence

| Thing | Licence | What it is |
|---|---|---
| Panda3D 1.10.16 | BSD-3-Clause | the engine, compiled into the program |
| Pillow 13.0.0 | the PIL licence | draws the card faces and the felt art |

The game itself is public domain under the Unlicense: `UNLICENSE.txt`.  `licenses/README.md` lists the licence text carried for each library.

## 5. What the release weighs

|  |  |
|---|---
| files | 98 |
| bytes | 1159988 (1.1 MiB) |

The archive `Poker-2.0-source.zip`: 939.5 KiB, sha256 `ab1a013d4518a86df8c01e9851b3f34621c34269c7df97f40eea30523d19ed94`.

