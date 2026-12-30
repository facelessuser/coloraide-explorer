# Introduction

## What is ColorAide Explorer?

ColorAide Explorer is an environment to explore color spaces with [ColorAide][coloraide]. It draws gamuts, interpolations,
harmonies, gamut mapping, and more, either in a window where everything can be changed as you look at it, or straight to
images from the command line.

![sRGB and Display P3 in OkLCh, with a green being mapped into sRGB](images/diagrams/first-scene.png#only-dark)
![sRGB and Display P3 in OkLCh, with a green being mapped into sRGB](images/diagrams/first-scene-light.png#only-light)


-   [x] Look at any of ColorAide's color spaces in 3D, as 2D slices, and in CIE diagrams.

-   [x] See how colors are interpolated, mixed, averaged, and mapped into a gamut.

-   [x] Compare what every channel does with line charts.

-   [x] Look at everything as someone with a color vision deficiency would.

-   [x] Save what you find as a scene, which is a small JSON file, and draw it again at any time.

-   [x] Draw images in light and dark themes, such as for documentation. All the diagrams here were created this way.

All of the math is done by ColorAide, so what is shown is what ColorAide does.

## Try It Online

[Open ColorAide Explorer in your browser](explorer/index.html){target="_blank" rel="noopener"}, without installing
anything. It is the same window, but Python runs in the browser as well, by means of [Pyodide][pyodide]. That takes a
moment to start, as it has to be downloaded the first time, and it is slower than the installed one. There are no files
either, so to keep a scene, copy its JSON, and to bring it back, paste it, or [load it from a link](window.md#links).

## Installation

```console
$ pip install coloraide-explorer
```

It needs nothing but Python and a browser. The window works in any browser that has WebGL 2, such as Chrome, Edge,
Firefox, and Safari. To create images from the command line, one that can draw without a window is needed. See
[Browsers](cli.md#browsers).

## Getting Started

Open the window with:

```console
$ coloraide-explorer explore
```

It opens in the default browser, and starts with sRGB inside of Display P3. Drag to look at it from another side, change
the color space, and add layers. [The Window](window.md) describes everything that is in it.

What you see is described by a [scene](scenes/index.md). This is the one of the image above:

```json
--8<-- "first-scene.json"
```

Save it as `mine.json` and open it, or create an image of it:

```console
$ coloraide-explorer explore mine.json
$ coloraide-explorer render mine.json -o mine.png
```

## Examples

There are a few scenes to start from in [`examples`][examples], at least one for every view. They are not installed with the
package. From a checkout of the project, open them with:

```console
$ coloraide-explorer explore --scenes examples
```

Some of them are in [folders](window.md#files), which the window lists them by.
