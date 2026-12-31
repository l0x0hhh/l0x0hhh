# 验证贪吃蛇路线、公开贡献日历边界和 GitHub 可显示的 SVG。
import unittest
from xml.etree import ElementTree as ET

from scripts.trace import render, route


def calendar_data(level=0):
    weeks = [[0] * 7 for _ in range(53)]
    weeks[-1][4:] = [level, None, None]  # 截至周四，周五和周六还没到。
    return {"start": "2025-12-28", "end": "2026-12-31", "weeks": weeks}


class TraceTests(unittest.TestCase):
    def test_route_eats_every_cell_without_jumps_or_self_collisions(self):
        for food in (
            {(52, 6)},
            {(0, 0), (0, 6), (1, 6), (52, 0), (52, 6)},
            {(x, y) for x in range(53) for y in range(7)},
        ):
            with self.subTest(cells=len(food)):
                path = route(food.copy())
                self.assertFalse(food.difference(path))
                for i, (x, y) in enumerate(path[1:], start=1):
                    px, py = path[i - 1]
                    self.assertEqual(abs(x - px) + abs(y - py), 1)
                    self.assertNotIn((x, y), path[max(0, i - 5):i])

    def test_svg_with_and_without_contributions(self):
        for level in (0, 4):
            with self.subTest(level=level):
                svg = render(calendar_data(level))
                self.assertEqual(svg, render(calendar_data(level)))
                root = ET.fromstring(svg)
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertTrue(root.findtext("{*}title", "").strip())
                self.assertIsNone(root.find(".//{*}script"))
                if level:
                    self.assertIn("prefers-reduced-motion", svg)

    def test_invalid_window(self):
        for changes in (
            {"start": "2025-12-29"},
            {"end": "2026-12-26"},
            {"weeks": calendar_data()["weeks"][:-1]},
            {"weeks": [[0] * 6] + calendar_data()["weeks"][1:]},
        ):
            with self.subTest(field=next(iter(changes))), self.assertRaises(ValueError):
                render({**calendar_data(), **changes})

    def test_invalid_levels_and_future_dates(self):
        for day, value in ((0, -1), (0, 5), (0, True), (0, None), (5, 0), (6, 2)):
            with self.subTest(day=day, value=value):
                data = calendar_data()
                data["weeks"][-1][day] = value
                with self.assertRaises(ValueError):
                    render(data)


if __name__ == "__main__":
    unittest.main()
