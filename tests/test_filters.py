"""Test filtering what is shown."""
from coloraide.everything import ColorAll as Color
from coloraide_explorer import filters
from . import util


def wanted(name, amount=None, **options):
    """Describe a filter."""

    return {'name': name, 'amount': amount, 'options': options}


class TestFilters(util.Case):
    """Test filters."""

    def test_look(self):
        """Test that ColorAide does the filtering."""

        rgb = [0.8, 0.3, 0.1]
        for name in filters.NAMES:
            with self.subTest(name=name):
                expected = Color('srgb', rgb).filter(name, out_space='srgb').clip().coords()
                self.assertClose(filters.look(rgb, 'srgb', wanted(name)), expected)

    def test_options(self):
        """Test the amount and options."""

        rgb = [0.8, 0.3, 0.1]
        expected = Color('srgb', rgb).filter('deutan', 0.5, method='machado', out_space='srgb').clip().coords()
        self.assertClose(filters.look(rgb, 'srgb', wanted('deutan', 0.5, method='machado')), expected)

    def test_none(self):
        """Test that nothing happens without a filter."""

        for nothing in (None, wanted('')):
            self.assertEqual(filters.look([0.1, 0.2, 0.3], 'srgb', nothing), [0.1, 0.2, 0.3])
        self.assertIsNone(filters.table('srgb-linear', wanted('')))

    def test_several(self):
        """Test that filters are applied in order, and that what is in between can be shown."""

        first, second = wanted('deutan-correct'), wanted('deutan')
        for rgb in ([0.8, 0.3, 0.1], [0, 1, 0], [1, 0, 0]):
            shown = Color('srgb', rgb).filter('deutan-correct', out_space='srgb').clip()
            expected = shown.filter('deutan', out_space='srgb').clip().coords()
            self.assertClose(filters.look(rgb, 'srgb', [first, second]), expected)
            self.assertClose(filters.look(rgb, 'srgb', [first, wanted(''), second]), expected)
        self.assertNotEqual(filters.look(rgb, 'srgb', [first, second]), filters.look(rgb, 'srgb', [second, first]))

        table = filters.table('srgb-linear', [first, second])
        steps, values = table['steps'], table['values']
        for r, g, b in ((steps - 1, 0, 0), (3, 20, 9)):
            i = (r + g * steps + b * steps ** 2) * 3
            shown = Color('srgb-linear', [v / (steps - 1) for v in (r, g, b)])
            shown.filter('deutan-correct', out_space='srgb-linear', in_place=True).clip()
            self.assertClose(values[i:i + 3], shown.filter('deutan', out_space='srgb-linear').coords(), 1e-5)

    def test_opacity(self):
        """Test that what makes no sense is left out."""

        self.assertNotIn('opacity', filters.NAMES)

    def test_table(self):
        """Test that a table has the filtered color of each of its steps, red changing first."""

        table = filters.table('srgb-linear', wanted('protan'))
        steps, values = table['steps'], table['values']
        self.assertEqual(len(values), steps ** 3 * 3)
        for r, g, b in ((0, 0, 0), (steps - 1, 0, 0), (3, 20, 9)):
            i = (r + g * steps + b * steps ** 2) * 3
            color = Color('srgb-linear', [v / (steps - 1) for v in (r, g, b)])
            self.assertClose(values[i:i + 3], color.filter('protan', out_space='srgb-linear').coords(), 1e-5)
