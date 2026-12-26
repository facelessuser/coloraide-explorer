"""Test following contours."""
import math
from coloraide_explorer import contours
from . import util


def far(x, y):
    """Get the distance from the middle."""

    return math.hypot(x, y)


class TestContours(util.Case):
    """Test contours of which the shape is known."""

    def test_circle(self):
        """Test that a contour is closed, and right everywhere."""

        lines = contours.follow(far, 0.5, [0, 0], [1, 1])
        self.assertEqual(len(lines), 1)
        self.assertClose(lines[0][0], lines[0][-1])
        for p in lines[0]:
            self.assertAlmostEqual(far(*p), 0.5, 6)

    def test_stretched(self):
        """Test a shape that is far from round."""

        lines = contours.follow(lambda x, y: math.hypot(x, y * 50), 0.5, [0, 0], [1, 1])
        self.assertEqual(len(lines), 1)
        for x, y in lines[0]:
            self.assertAlmostEqual(math.hypot(x, y * 50), 0.5, 5)
        self.assertGreater(max(x for x, _ in lines[0]), 0.499)

    def test_corners(self):
        """Test a shape with corners."""

        lines = contours.follow(lambda x, y: max(abs(x), abs(y)), 0.5, [0, 0], [1, 1])
        self.assertEqual(len(lines), 1)
        for x, y in lines[0]:
            self.assertAlmostEqual(max(abs(x), abs(y)), 0.5, 5)

    def test_out_of_reach(self):
        """Test a level that is never reached."""

        self.assertEqual(contours.follow(far, 50, [0, 0], [1, 1]), [])

    def test_lowest(self):
        """Test finding the lowest value."""

        at, value = contours.lowest(lambda x, y: far(x - 0.3, y + 0.2), [0, 0], [1, 1])
        self.assertClose(at, [0.3, -0.2], 1e-4)
        self.assertLess(value, 1e-4)

    def test_clip(self):
        """Test leaving out part of a line."""

        lines = contours.clip([[0, 0], [1, 0], [2, 0], [3, 0]], lambda x, y: x < 0.5 or x > 1.5)
        self.assertEqual(len(lines), 2)
        self.assertClose([lines[0][-1][0], lines[1][0][0]], [0.5, 1.5])

    def test_clip_closed(self):
        """Test that a closed line that starts in the middle of what is kept stays in one piece."""

        square = [[1, 0], [1, 1], [-1, 1], [-1, -1], [1, -1], [1, 0]]
        lines = contours.clip(square, lambda x, y: x > 0)
        self.assertEqual(len(lines), 1)
        self.assertClose([lines[0][0][0], lines[0][-1][0]], [0, 0])
