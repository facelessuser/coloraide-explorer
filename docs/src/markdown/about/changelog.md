---
icon: lucide/scroll-text
---
# Changelog

## 0.1.0b3

-   **NEW**: The numbers of a wheel's rings are between two hues in 2D and 3D, instead of on the line of one. In 3D, the
    name of the channel follows them, just outside of the wheel.
-   **NEW**: When rotating in 3D, the numbers of a wheel's rings fade from one place to the next instead of jumping there.

## 0.1.0b2

-   **NEW**: Add the `area` layer, which shows a part of a gamut in 2D, limited by ranges of the channels that are shown.
-   **NEW**: Solids, slices, and volumes can be cut along chroma in 3D, which leaves the middle, what is around it, or a ring.
-   **NEW**: Slices and volumes can have a `peak`, just like gamuts.
-   **NEW**: In everything but 3D, scrolling only zooms while holding ++ctrl++ or ++cmd++. Dragging and pinching still do.
-   **NEW**: What is cut in 3D, and what slice is shown in 2D, are both called "Cut" in the window.
-   **FIX**: The name of a gamut that is only filled in says `fill` in 2D and CIE diagrams, the same as its style.
-   **FIX**: Gamuts that can be seen through no longer have a strip, or holes, next to gray if a slice has hue along the
    bottom.

## 0.1.0b1

-   **NEW**: Add the `volume` layer, which shows what is left of a single gamut after cutting it.
-   **NEW**: The cut of a scene can have a `range` in 3D, which leaves only what is in it, or with `flip`, takes it away.
-   **NEW**: The cut of a scene also cuts slices and volumes if `all` is set, which is "Cut all" in the window.
-   **NEW**: Layers are added at the top of all layers in the window, instead of having to go past them.
-   **NEW**: Plots in 3D end where the colors do instead of at a whole step of the grid, so that there is always the same
    room around them.
-   **NEW**: In 3D, every ring of a wheel has its number, and the name of the channel is next to the last one.
-   **NEW**: A button next to the tools in 3D keeps rotating the scene.
-   **FIX**: Gamuts in spaces such as HSL no longer end in a tip at black and white, which could be seen when cutting there.
-   **FIX**: A cut at the very end of a channel, where there is nothing to remove, no longer covers gamuts with a lid.
-   **FIX**: Slices, and faces of a cut, that can be seen through no longer hide what is behind them.
-   **FIX**: The bottom of gamuts in HWB no longer has white all over its colors with versions of ColorAide after 8.20.
-   **FIX**: Gamuts are more exact next to their edges. Slices through dark blue in OkLCh could have a spike.
-   **FIX**: Gamuts no longer stick out of their own circle here and there if the hues of a wheel are `even`.

## 0.1.0a12

-   **NEW**: The documentation has a version that runs in the browser, without installing anything.
-   **NEW**: Add `border` to `slice`, which can turn its border off.
-   **NEW**: Scenes can be loaded from a link, such as one to a gist.
-   **NEW**: The window also shows the version of ColorAide.
-   **NEW**: Gamuts are always shown in full. Colors that are far away from all others are no longer cut off, only those that
    are infinite or not a number are missing.
-   **FIX**: Slices and gamuts that are cut open are no longer ragged if some of their colors are far away from all others.

## 0.1.0a11

-   **NEW**: Add a logo.
-   **NEW**: The layers of a new scene go with the view until they are changed.
-   **NEW**: Layers that are not shown in the current view are out of the way, and can be removed all at once.
-   **NEW**: Saving asks whether to leave out layers that are not shown in the current view, unless it was already decided to
    keep them.
-   **NEW**: The color that the color picker suggests can be used as it is.
-   **NEW**: Layers cover the values of a color wheel's rings, unless `plane.axis-on-top` is enabled.
-   **NEW**: Layers can have a `title`, which is what they are called in the window, and in legends.
-   **NEW**: Layers always say what they are about in the window, and are numbered if they would look the same.
-   **NEW**: The controls can be made wider by dragging their edge.
-   **NEW**: Saving scenes and images is at the top of the controls, next to undo and redo.
-   **NEW**: "Copy command" is below "Scene as JSON", and has commands for PowerShell and Command Prompt as well.
-   **FIX**: Scenes can start with a byte order mark, which Windows PowerShell can add to what is piped into `render`.
-   **FIX**: Fix spikes on the outside of wheels with `plane.even`, where the edge of the gamut goes almost straight outward.
-   **FIX**: The list of easings always has all of them, no matter which one is already there.
-   **FIX**: Slices that are almost black are no longer missing a part in spaces such as Oklch.

## 0.1.0a10

-   **NEW**: Add the layer and view `contrast`, which compare what contrast methods make of text on a background.
-   **NEW**: Add the `tone-curve` and `tone-sweep` layers, with a chart for each, which show what tone mapping does. They are
    only there if the version of ColorAide can tone map.
-   **NEW**: Add the `tone-map` layer, which shows where tone mapping takes colors, and the path that they are on when they are
    getting brighter, in 3D, 2D, and CIE diagrams.
-   **NEW**: Add `peak` to the `gamut` layer, which shows what a display of that luminance can show, such as in HDR.
-   **NEW**: The color picker, and the scenes that are found, fade in and out.
-   **NEW**: Names of files are asked for in the window itself, which is also where it says what is wrong with them, and so
    is whether to discard changes.
-   **NEW**: Require ColorAide 8.20, which now tells how ray tracing maps a color itself.
-   **NEW**: In the window, dragging in 2D, CIE diagrams, and charts now zooms to a range, a box, or in color wheels, a circle.
    Hold ++shift++ to move instead, or choose what dragging does with the new tools in the corner.
-   **NEW**: Add `stretch` to `plane`, which fills the plot with a range, even if axes then no longer have the same scale. The
    window does this when zooming by dragging, unless proportions are locked.
-   **NEW**: There are tools in 3D as well, to rotate, orbit, zoom, or move by dragging. Holding ++shift++ moves.
-   **NEW**: Add `roll` to `camera`, which tilts it. Orbiting does this, as it can go in any direction.
-   **NEW**: A house in the corner, and a double-click, go back to how the scene was seen when it was opened or last saved. In
    2D, CIE diagrams, and charts, doing it again shows everything if that was only a part.
-   **NEW**: Solids can be seen from straight above and below by rotating them in the window.
-   **NEW**: Add `offset` to `camera`, which is how far away from the middle, or from `focus`, it looks.
-   **NEW**: On touch screens, two fingers zoom and move, and tapping twice goes back to the initial view.
-   **FIX**: The window no longer keeps saying that it is working after something newer was already done.
-   **FIX**: Names of colors are on the other side of their color if they would be cut off.

## 0.1.0a9

-   **NEW**: Show the value next to the sliders for opacity.
-   **NEW**: Messages in the window fade in and out.
-   **NEW**: Colors have a preview next to where they are typed.
-   **NEW**: Add a color picker to everything that takes a color, which can pick in every color space.
-   **FIX**: The window no longer keeps saying that a scene was saved until something else changes.

## 0.1.0a8

-   **NEW**: The light theme is now white, with plots on a light gray that has a white grid. In the dark theme, plots are
    on a lighter gray. Setting `background` gives plain lines, as before.
-   **NEW**: Add `walls`, which are behind solids in 3D and have a grid as well. They are there by default.
-   **NEW**: In 3D, there is some room between what is plotted and the grid and walls around it.
-   **NEW**: Add `xray`, which can be turned off to hide lines and colors that are behind solids in 3D.
-   **NEW**: In 3D, the grid is above solids when they are seen from below, so that it is never in front of them.
-   **NEW**: Add `legend`, which puts the legend of 2D and CIE diagrams inside, above, or to the side of the plot, or turns
    it off. It replaces the one in `diagram`, which still works.
-   **NEW**: Legends are on the same color as plots, so that colors that can be seen in one can be seen in the other.
-   **NEW**: `casing` is now a darker version of a line's own color if it is light, and a lighter one if it is dark, instead
    of black or white. Legends and what is shown for the pointer have it as well.
-   **NEW**: Points have a single, thinner edge like that as well, instead of a black and a white one, so that more of their
    color can be seen.
-   **NEW**: Add `edge` to layers with points, which is the color to draw their edges in.
-   **NEW**: Points with corners, such as colors that are out of gamut, are smaller, so that they look as large as others.
-   **NEW**: Add `fit-options`, which are the options of the gamut mapping method in `fit`.
-   **NEW**: Add a button to the window that resets a scene to how it was saved.
-   **NEW**: Changes in the window can be undone and redone.
-   **NEW**: The window shows a dot next to the name of a scene that has changes that are not saved.
-   **NEW**: ++ctrl+s++, or ++cmd+s++ on macOS, saves the scene in the window.
-   **NEW**: Scenes can be organized in folders within the folder for scenes. The window lists them by folder, and offers to
    create one when saving. `render --all` includes them as well.
-   **NEW**: Scenes can be searched, by their name as well as by what is in them.
-   **NEW**: The controls of the window can be hidden, to have more room for the scene.
-   **NEW**: Sections of the controls can be closed, and so can individual layers, which then show a summary.
-   **NEW**: The order of layers can be changed in the window.
-   **NEW**: Layers can be duplicated in the window.
-   **NEW**: Show the version at the bottom of the window's controls.
-   **FIX**: Legends no longer name `delta-e` layers that have no contours, instead of the ones that do.
-   **FIX**: `casing` no longer fills the gaps of dashed lines in legends.
-   **FIX**: Color wheels stay round when dragging or zooming, instead of turning into a rectangle.
-   **FIX**: What is whole in 3D is no longer cut open after changing the view to 2D and back.
-   **FIX**: Scrolling or pressing a key right before a new chart is drawn is no longer an error.
-   **FIX**: Moving or zooming several times before anything is drawn in 2D no longer loses all but the last of it.
-   **FIX**: A scene that is applied in the window is checked like any other, instead of ignoring what does not exist.
-   **FIX**: If ColorAide changes how it does ray tracing, only showing its steps stops working, and not everything.

## 0.1.0a7

-   **NEW**: Show `delta-e` in 3D, as surfaces that have everything that is just as different from a color.
-   **NEW**: Add `style`, `face`, `opacity`, and `resolution` to `delta-e`, which are for these surfaces.
-   **NEW**: Add `extrapolate` to `interpolate`, which shows what comes before the first and after the last color, and
    `range`, which is how far that goes.
-   **NEW**: Add the `munsell` layer, which shows how well a space follows the Munsell color system, and measures it.
-   **NEW**: Allow `filter` to be a list, such as to see what a correction looks like to someone it is for.
-   **NEW**: Add `at` to `interpolate` and `reflectance`, which marks exact positions.

## 0.1.0a6

-   **NEW**: Allow spaces with four channels, such as Prismatic and CMYK, in 2D, in charts, and as what layers use.
-   **NEW**: Add `fixed` to `plane`, which is the other channel that a slice of CMYK has to hold.
-   **NEW**: Colors of `gamut-map` that are outside of the gamut are diamonds instead of hollow, so that their color can
    be seen. Those that are inside no longer look as if they were outside.
-   **NEW**: Colors of `delta-e` that are not on the slice are pentagons instead of hollow.
-   **NEW**: Add the `mapped` layer, which fills a slice with every color that is in range, including those outside of a
    gamut, as they are once they are mapped to it.
-   **NEW**: Curves in charts use the same colors as gamuts, which are easier to tell apart with color vision
    deficiencies.
-   **NEW**: Lines in CIE diagrams are gray by default if the background is at full strength, as white ones could not be
    seen near white.
-   **NEW**: Add documentation.
-   **FIX**: Outline slices all the way around in 2D. They were open along gray if only one hue was shown, and where hue
    starts and ends if it had an axis.

## 0.1.0a5

-   **NEW**: Add the `slice` layer, which shows a gamut where it is cut, inside of others that are still whole.
-   **NEW**: Add `face` to `gamut`, which fills in where a `wire` is cut in 3D.
-   **FIX**: Apply `opacity` to a `cloud` in 3D.
-   **FIX**: Outline where a gamut is cut when it is a `wire` and the only one.

## 0.1.0a4

-   **NEW**: Add `--extras` to use ColorAide Extras, and `--color` to use any other Color object and what it registers.

## 0.1.0a3

-   **NEW**: Allow `stroke`, and the `color` of `gamut` and `delta-e`, to be different for each theme.
-   **NEW**: Add `--theme` to `render`, which draws images in a `light` or `dark` theme, or in `both`.
-   **NEW**: Add `--suffix` to `render`, which adds something to the name of every image.
-   **NEW**: Colors that tell gamuts and differences apart are easier to see in the light theme.

## 0.1.0a2

-   **NEW**: Add `stroke` to layers with lines, which is the color to draw them in.
-   **NEW**: Add `within` to `gamut`, which brings a solid into another gamut.
-   **NEW**: Add `path` to `gamut-map`, which shows all of the path that ray tracing reduces chroma along.
-   **NEW**: Add `luminance` to `gamut`, which outlines a gamut at a luminance instead of a lightness.
-   **NEW**: Add `cube` to `proportions`, which has every axis fill the same room in 3D, and make it the default. Use
    `fit` for what it was before.
-   **NEW**: Add example scenes to the repository.
-   **FIX**: Allow `--set` to change text to something that looks like a number, or like `true`.
-   **FIX**: Label hues that are in radians, such as the ones of `msh`, with parts of π.

## 0.1.0a1

-   **NEW**: Initial release.
