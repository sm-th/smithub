import random
import unittest
from collections import Counter

from smithub import screen

WORDS = ("apple river stone cloud paper garden window table orange music light train "
         "forest bridge yellow market winter letter silver summer").split()


def sentence(seed, n):
    rnd = random.Random(f"{seed}-{n}")
    return " ".join(rnd.choice(WORDS) for _ in range(6))


def line(x, y, text, w=600):
    return {"x": x, "y": y, "w": w, "h": 16, "t": text}


def prepared(lines):
    return [dict(l, k=screen.text_key(l["t"]), n=screen.norm(l["t"])) for l in lines]


class StitchTest(unittest.TestCase):
    def stitch(self, frames):
        return screen.stitch_region([prepared(f) for f in frames], Counter())

    def page(self, top, count=10):
        return [line(300, 100 + 30 * r, f"{top + r}: {sentence('doc', top + r)}") for r in range(count)]

    def test_scrolling_down_then_back_up_keeps_each_line_once_in_order(self):
        lines, _ = self.stitch([self.page(0), self.page(4), self.page(8), self.page(2)])
        self.assertEqual([int(l.split(":")[0]) for l in lines], list(range(18)))

    def test_rows_on_one_visual_line_are_joined_left_to_right(self):
        lines, _ = self.stitch([[line(700, 101, "right part", w=100), line(300, 100, "left part", w=100)]])
        self.assertEqual(lines, ["left part   right part"])

    def test_typing_keeps_only_the_finished_line(self):
        frames = [[line(300, 800, text)] for text in ("Save the", "Save the file", "Save the file before closing")]
        lines, _ = self.stitch(frames)
        self.assertEqual(lines, ["Save the file before closing"])

    def test_a_changing_timer_is_one_line_with_the_last_value(self):
        frames = [[line(300, 100, "build the release"), line(300, 130, f"Wall: {s}s elapsed")] for s in (1, 2, 3)]
        lines, _ = self.stitch(frames)
        self.assertEqual(lines, ["build the release", "Wall: 3s elapsed"])

    def test_numbered_lines_in_one_frame_stay_separate(self):
        lines, _ = self.stitch([[line(300, 100, "line 1 of doc"), line(300, 130, "line 2 of doc")]])
        self.assertEqual(lines, ["line 1 of doc", "line 2 of doc"])

    def test_ocr_variant_is_not_added_again(self):
        lines, _ = self.stitch([[line(300, 100, "Deploy the service to production")],
                                [line(300, 100, "Dep1oy the service to production")]])
        self.assertEqual(lines, ["Deploy the service to production"])

    def test_header_that_stays_while_text_scrolls_is_pinned_once(self):
        frames = [[line(300, 40, "TASK: Write the report")] + self.page(top) for top in (0, 3, 6, 9)]
        lines, pinned = self.stitch(frames)
        self.assertEqual(pinned, ["TASK: Write the report"])
        self.assertNotIn("TASK: Write the report", lines)


class RegionsTest(unittest.TestCase):
    def frames(self, pane, sidebar):
        out = []
        for f in range(6):
            lines = [line(10, 50 + 30 * k, text, w=150) for k, text in enumerate(sidebar)]
            lines += [line(300, 100 + 30 * r, f"{3 * f + r}: {sentence(pane, 3 * f + r)}", w=900) for r in range(12)]
            out.append({"window": {"w": 1500}, "lines": lines})
        return out

    def test_sidebar_is_dropped_even_when_its_text_is_garbled_in_one_tab(self):
        sidebar = ["workspace alpha", "machine one", "machine two"]
        panes = "ABCD"
        atoms = [{"app": "Terminal", "key": ("Terminal", p)} for p in panes + "E"]
        frames = [self.frames(p, sidebar) for p in panes]
        frames.append(self.frames("E", ["wqrks0aqe a1hpa", "mxchlne 0ne", "rnachine tvvo"]))
        for regions in screen.atom_documents(atoms, frames, {}, Counter()):
            self.assertEqual(len(regions), 1)
            region, lines, _ = regions[0]
            self.assertGreaterEqual(region[0], 150)
            self.assertEqual(len(lines), 27)

    def test_content_regions_are_not_dropped_for_resembling_each_other(self):
        atoms = [{"app": "Terminal", "key": ("Terminal", p)} for p in "ABCDEF"]
        docs = screen.atom_documents(atoms, [self.frames(p, []) for p in "ABCDEF"], {}, Counter())
        self.assertTrue(all(len(regions) == 1 for regions in docs))


if __name__ == "__main__":
    unittest.main()
