<p align="center">
  <img src="https://raw.githubusercontent.com/facelessuser/coloraide-explorer/main/docs/src/markdown/images/logo.svg" alt="ColorAide Explorer logo" width="128">
</p>

[![Donate via PayPal][donate-image]][donate-link]
[![Coverage Status][codecov-image]][codecov-link]
[![PyPI Version][pypi-image]][pypi-link]
[![PyPI Downloads][pypi-down]][pypi-link]
[![PyPI - Python Version][python-image]][pypi-link]
[![License][license-image-mit]][license-link]

# ColorAide Explorer

An environment to explore color spaces with [ColorAide](https://github.com/facelessuser/coloraide), and to regenerate
what is found from the command line. It needs nothing but Python and a browser. This is a tool designed to help with
development of ColorAide, but others may find it useful for exploring colors.

> [!note]
> You can try an online version [here](https://facelessuser.github.io/coloraide-explorer/explorer/index.html) that uses
> [Pyodide](https://pyodide.org/en/stable/). It provides most functionality except for local file handling. ColorAide
> Explorer will have much better performance if run locally as it won't need to run Python in a browser, but it provides
> quick access, and an easy way to try it out.

![The window, with an interpolation from blue to yellow in 3D and its controls](https://raw.githubusercontent.com/facelessuser/coloraide-explorer/main/images/screenshot.png)

```
pip install coloraide-explorer
```

```
coloraide-explorer explore                       # Open the window
coloraide-explorer explore mine.json             # Open a scene, creating it when saved
coloraide-explorer render mine.json -o mine.png  # Draw a scene without a window
```

What is shown is a scene, which is a small JSON file:

```json
{
  "space": "oklch",
  "cut": {"channel": "h", "at": 30},
  "camera": {"azimuth": 300, "elevation": 20},
  "layers": [
    {"type": "gamut", "gamut": "srgb"},
    {"type": "gamut", "gamut": "display-p3", "style": "wire"},
    {"type": "gamut-map", "colors": ["color(display-p3 0 1 0)"], "methods": ["clip", "raytrace"]}
  ]
}
```

- Look at any of ColorAide's color spaces in 3D, as 2D slices, and in CIE diagrams.
- See how colors are interpolated, mixed, averaged, and mapped into a gamut.
- Compare what every channel does with line charts.
- Look at everything as someone with a color vision deficiency would.
- Draw images in light and dark themes, such as for documentation.

There are a few scenes to start from in [`examples`](https://github.com/facelessuser/coloraide-explorer/tree/main/examples).

## Documentation

https://facelessuser.github.io/coloraide-explorer

## License

MIT

[codecov-image]: https://img.shields.io/codecov/c/github/facelessuser/coloraide-explorer/main.svg?logo=codecov&logoColor=aaaaaa&labelColor=333333
[codecov-link]: https://codecov.io/github/facelessuser/coloraide-explorer
[pypi-image]: https://img.shields.io/pypi/v/coloraide-explorer.svg?logo=pypi&logoColor=aaaaaa&labelColor=333333
[pypi-down]: https://img.shields.io/pypi/dm/coloraide-explorer.svg?logo=pypi&logoColor=aaaaaa&labelColor=333333
[pypi-link]: https://pypi.python.org/pypi/coloraide-explorer
[python-image]: https://img.shields.io/pypi/pyversions/coloraide-explorer?logo=python&logoColor=aaaaaa&labelColor=333333
[license-image-mit]: https://img.shields.io/badge/license-MIT-blue.svg?labelColor=333333
[license-link]: https://github.com/facelessuser/coloraide-explorer/blob/main/LICENSE
[donate-image]: https://img.shields.io/badge/Donate-PayPal-3fabd1?logo=paypal
[donate-link]: https://www.paypal.me/facelessuser
