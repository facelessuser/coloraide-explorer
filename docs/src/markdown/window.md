# The Window

```console
$ coloraide-explorer explore
```

![The window, with an interpolation from blue to yellow in 3D and its controls](images/window.png)

The scene is on one side, and everything that can be changed is on the other. Changes are shown right away.

## Looking Around

View            | Drag                       | ++shift++ and drag | Scroll                   | Double-click
--------------- | -------------------------- | ------------------ | ------------------------ | ------------
3D              | Rotate                     | Move               | Zoom                     | Back to the initial view
2D, CIE, charts | [Zoom](#zooming-in) to it  | Move               | Zoom if holding ++ctrl++ | Back to the initial view
Color wheels    | [Zoom](#zooming-in) to it  |                    | Zoom if holding ++ctrl++ | Back to the initial view

Scrolling is easy to do by accident, so it only zooms on its own in 3D. On a Mac, ++cmd++ works as well. Pinching on a
trackpad zooms everywhere.

After clicking on the scene, the arrow keys rotate or move it, and ++plus++ and ++minus++ zoom. In 3D, hold ++shift++ for the
arrow keys to move it.

On a touch screen, use two fingers to zoom and move at the same time. Tapping twice is the same as a double-click.

Point at something to see which color it is. In a chart, this shows the values of all the curves.

### Zooming In

In everything but 3D, drag over what to see up close. What will be gone fades while dragging:

-   Drag sideways for a range from left to right, or up or down for a range from bottom to top. The lines at both ends are as
    long as there is room to stray before it is a box.
-   Drag diagonally for a box.
-   In a color wheel, drag for a circle around the middle, as it always stays round.
-   Charts with several panels only have ranges from left to right, as that is all that the panels have in common.

To change direction, go back to where it started and drag another way. Releasing it there does nothing, and neither does
++escape++, or in a color wheel, releasing it at the edge.

### Tools

There are tools in the corner when pointing at the scene, and they are always there on touch screens:

-   **Rotate**, **orbit**, **zoom**, and **move** are what dragging does, the first two only being there in 3D. Using the one
    that is on turns it off, so that dragging does nothing. On a touch screen, it then scrolls the page.

    Rotating goes around the vertical axis, which stays upright. Orbiting goes in any direction, also over the top, which can
    tilt it. To have it upright again, choose to rotate.

    Holding ++shift++ moves with any of them. If it already moves, it rotates in 3D, and zooms in everything else.

    In 3D, zooming gets closer when dragging up, and further away when dragging down.
-   **Play** keeps rotating it around the vertical axis in 3D, until it is used again. It stops where it is by then. It waits
    while holding on to the scene, which can still be dragged and zoomed, and also stops when going back to the initial view,
    saving an image, or showing something that is not 3D. This is only for looking at it, so it is not a part of the scene.
-   The **lock** keeps the proportions. Axes that have the same scale, as in a slice through Oklab or in a CIE diagram, are
    stretched to fill the plot with a range or a box, so distances and angles no longer look as they are. If it is locked,
    they keep their scale, and what is shown the other way follows. Other axes have no proportions to keep, and it is not
    there in 3D.
-   The **house** goes back to the initial view, as does a double-click. That is how the scene was seen when it was opened or
    last saved, and for a new scene, it is the default. Nothing else about the scene changes. If only a part of a plot was
    saved, doing it again shows everything.

The browser remembers the lock, and the tool for 3D and for everything else. Whether a scene is stretched is saved along with
its ranges, as [`stretch`](scenes/2d.md#plane).

## Files

Scenes work like files in an editor. The buttons above the list are "Save scene", "Save scene as…", and
["Save image"](#images), followed by those for [undo](#undo). Whatever is opened, from the command line or from the list, is
what "Save scene" writes to, and hovering over it tells which file that is. "Save scene as…" creates another file, and from
then on, that is the one being worked on. A new scene has no file until it is saved. A dot in front of the name means that
there are changes that are not saved.

As long as the layers of a new scene are the ones that it started with, changing the view also changes them to what that view
is about, such as `easing` for an easing chart. Once any of them is changed, added, or removed, they are left alone.

If there are layers that are not shown in the current view, saving asks whether to keep them or leave them out of the file.
"Save scene as…" always does, and so does saving a scene for the first time. After that, "Save scene" only asks if the view
was changed, or if any of them was not there the last time. Otherwise, it was already decided to keep them. Layers that are
hidden are always kept, and leaving out layers can be undone in the window.

"Reset", the round arrow next to the list, goes back to how the scene was saved, including where it is seen from, and a
new scene starts over. It asks first if anything else than where it is seen from was changed.

The list has every scene in the folder `scenes` of where the command is run from. Use `--scenes` for another folder:

```console
$ coloraide-explorer explore --scenes path/to/folder
```

Folders in it can be used to organize scenes. They are listed as well, below the name of the folder that they are in. Names
of files can have a folder, such as `gamuts/mine`, and "Save scene as…" offers to create it if there is none. They start at
the folder for scenes, unless the current scene is somewhere else, in which case they are next to that one.

"Search" finds scenes by their name, title, and folder, and also by what is in them: the view, the color space, and the types
of layers. It shows scenes that have all the words, such as `2d delta-e`, no matter in which order. ++enter++ opens the first
one, the arrow keys go through all of them, and ++escape++ ends the search. What was found stays open while going through it, and
is back after returning to the search.

## Undo

The arrows above the list of scenes are "Undo", which takes back the last change, and "Redo", which brings it back. Moving a
slider is a single change, no matter how far it goes. Rotating, moving, and zooming are not changes, so the scene stays
where it is seen from, unless a change was about that, such as cutting a solid open somewhere else.

"Reset", "Apply JSON", and "Load JSON from a link" can be undone as well. Opening another scene, or reloading the page,
starts over.

## Keyboard

Keys                     | macOS                   | What they do
------------------------ | ----------------------- | ------------
++ctrl+z++               | ++cmd+z++               | Undo
++ctrl+shift+z++         | ++cmd+shift+z++         | Redo
++ctrl+s++               | ++cmd+s++               | Save scene
++ctrl+shift+s++         | ++cmd+shift+s++         | Save scene as…

While typing in a field, undo is about the text until it is used, which is when leaving the field or pressing ++enter++. In
the search and in "Scene as JSON", it is always about the text.

## Controls

Every section can be closed, and the browser remembers which ones are.

-   **Scene** has the title, the view, the color space, and more of what is the same for all layers.

-   **Layers** is what is drawn. What is added at the top goes below all others. Each can be hidden, duplicated, or removed, with the buttons next to its name. A
    duplicate is right below the original. Some of them report what they found, such as the difference between a color
    and what it was mapped to. Use the name of a layer to close it. Layers are open again when
    another scene is opened.

    A layer goes by its type, and what it is about. To call it something else, select it twice, or use the pencil. ++enter++ keeps the new title, and ++escape++ the old one. Without a title, it goes by its type again.
    Layers that would look the same are numbered.

    Drag the dots in front of a layer to change the order, or select them and use the up and down arrow keys.
    ++escape++ puts a layer that is dragged back. Layers that are not shown in the current view are only counted below
    all others. Open that to see which ones, or use the button next to it to remove all of them. They are back in
    place in a view that shows them.

    In 2D and CIE diagrams, later layers are on top of earlier ones, but areas are always below lines, and lines below
    points. In 3D, it depends on what is in front.

-   **Cut** is where solids are cut open in 3D, which "Range" turns into two cuts. Slices and volumes
    have their own, unless "Cut all" is used. In 2D, this is the slice that is shown.

-   **Drawing** is how it is drawn, such as the size of images and the thickness of lines. Below the line is
    ["Upscale"](#large-screens), which is not a part of the scene.

-   **Scene as JSON** is the full scene, including everything that has its default. Edit it, or paste another one, and use
    "Apply JSON", which is the first button below it. "Load JSON from a link" does the same with JSON that is somewhere else,
    see [Links](#links), and "Copy command" is for [images](#images).

The arrow on the edge of the controls hides them, which leaves more room for the scene, and shows them again. In a narrow
window, they are below the scene instead, and are always there.

Drag that edge to make the controls wider, up to 60% of the window, or select it and use the left and right arrow keys.
Double-click it to go back to the usual width. The browser remembers how wide they are.

What every value does is described in [Scenes](scenes/index.md) and [Layers](layers/index.md).

A color that is only there to tell things apart, such as that of an outline, has "Per theme" next to it. Turn it on to have
one for the light theme and one for the dark theme.

Next to every color that is typed is what it looks like, which already changes while typing. A color that `display` doesn't
have is shown as what `fit` makes of it, and one that is transparent has a checkerboard behind it. Filters are left out. See
[Transparency](layers/index.md#transparency) for what it means in a scene.

Click where a color is typed, or on what is shown next to it, to pick one instead. ++arrow-down++ does the same, and
++escape++ closes the color picker again. In a list, it is about the color that was clicked, and typing `;` at the end adds
another one.

-   If there is no color yet, one is suggested. "Use this color" takes it as it is, and moving a slider
    changes it first.
-   Colors can be picked in every color space, each with its own channels. Selecting another space shows the same color in
    it, and only changes what is typed once one of its channels is changed.
-   Behind every slider is what its channel leads to. Just like the preview, this is what `fit` makes of colors that
    `display` doesn't have.
-   Colors can be typed, and so can the values of the channels, which may be beyond what the sliders offer. The number is
    what it really is then, while the slider stays at its end, or at the same angle for a hue. Moving any of the sliders
    brings all channels into range.
-   A channel that is undefined has no number. Clear a number to make it undefined.

## Links

"Load JSON from a link", below "Scene as JSON", replaces the scene with one that is somewhere else, the same way as pasting
its JSON and applying it. Nothing is saved until you do so.

-   A link to a gist, or to a file on GitHub, can be the one of the page that shows it. If a gist has several files, this is
    the first one. For any other, use the link of its "Raw" button.
-   Anything else has to be a link to just the JSON. As it is your browser that reads it, the site has to let other pages do
    that, which not all of them do.

## Images

"Save image", above the list of scenes, creates an image of what is shown, using the `size` and `scale` of the scene.

"Copy command", below "Scene as JSON", copies a command that creates the image from that JSON instead, see
[Command Line](cli.md). It asks what the command is for, as that isn't always the computer that the window is on:

-   **Bash, Zsh** is for macOS and Linux.
-   **PowerShell** is for Windows, or wherever else it is used.
-   **Command Prompt** is for the older one of Windows. It can't take commands that are longer than about 8,000 characters,
    so scenes with many layers need PowerShell.

The scene is a part of the command, so nothing has to be saved first. The `coloraide-explorer` that runs it should not be
older than the one that it was copied from, as it may not know everything that is in the scene.

## Large Screens

"Upscale", at the end of "Drawing", draws lines and text larger, which otherwise get lost on a large screen. It normally
follows the size of the window. It belongs to the browser, not to the scene, so it has no effect on images.
