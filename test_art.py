"""The pictures the game draws for itself - card faces and the room surfaces.

Run: ``python test_art.py``   (Pillow only, no Panda3D window.)
"""

import unittest

from PIL import Image

import poker_art


class ArtTests(unittest.TestCase):
    def test_every_card_face_is_drawn(self):
        paths = poker_art.ensure_assets()
        self.assertEqual(52, len([key for key in paths if key.startswith("card:")]))
        for rank in range(2, 15):
            for suit in range(4):
                self.assertTrue(paths[f"card:{rank}:{suit}"].exists())

    def test_the_back_is_blue_and_checkerboarded(self):
        with Image.open(poker_art.card_back()) as handle:
            img = handle.convert("RGB")
            px = img.load()
            centre = px[img.width // 2, img.height // 2]
        self.assertGreater(centre[2], centre[0] + 40, "the back is not blue")
        blues = {px[x, y] for y in range(40, img.height - 40, 9)
                 for x in range(24, img.width - 24, 7)}
        self.assertGreater(len({c for c in blues if c[2] > c[0]}), 2,
                           "one flat blue, not a checkerboard")

    def test_the_paper_side_is_lighter_than_the_back(self):
        paths = poker_art.ensure_assets()
        with Image.open(paths["card:14:2"]) as handle:
            face = handle.convert("RGB").load()
        with Image.open(poker_art.card_back()) as handle:
            back = handle.convert("RGB")
        corner = face[6, 6][0]
        middle = back.load()[back.width // 2, back.height // 2][0]
        self.assertGreater(corner, middle, "the face side should read as paper")

    def test_the_felt_plates_are_printed_the_right_way_round(self):
        """Your row carries a cream number plaque and a status plate: 'KEEP' is
        ink on paper, 'DRAW' is cream on clay, so a flip reads at a glance."""
        paths = poker_art.ensure_assets()
        for key in ("num1", "num2", "num3", "num4", "num5", "status_keep",
                    "status_draw"):
            self.assertTrue(paths[key].exists(), f"{key} was never drawn")
        with Image.open(paths["num3"]) as handle:
            plaque = handle.convert("RGB")
        px = plaque.load()
        cream = px[24, 104]
        self.assertGreater(cream[0], 200, "the plaque is not light paper")
        self.assertGreater(cream[0] - cream[2], 20, "the plaque is not warm cream")
        darkest = min(sum(px[x, y]) for y in range(46, 87)
                      for x in range(50, 79))
        self.assertLess(darkest + 200, sum(cream), "no ink numeral on the plaque")
        keep = Image.open(paths["status_keep"]).convert("RGB")
        draw = Image.open(paths["status_draw"]).convert("RGB")
        kpx, dpx = keep.load(), draw.load()
        self.assertGreater(sum(kpx[30, 55]), sum(dpx[30, 55]) + 150,
                           "KEEP is not ink on paper")
        darkest = min(sum(kpx[x, y]) for y in range(12, 98)
                      for x in range(14, 242))
        self.assertLess(darkest + 150, sum(kpx[30, 55]), "no ink KEEP on paper")
        brightest = max(sum(dpx[x, y]) for y in range(12, 98)
                        for x in range(14, 242))
        self.assertGreater(brightest, sum(dpx[30, 55]) + 150,
                           "DRAW is not cream lettering on clay")


if __name__ == "__main__":
    unittest.main()
