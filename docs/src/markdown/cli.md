# Command Line

There are two commands: `explore` opens [the window](window.md), and `render` creates images without one.

```console
$ coloraide-explorer explore                       # Open the window
$ coloraide-explorer explore mine.json             # Open a scene, creating it when saved
$ coloraide-explorer render mine.json -o mine.png  # Create an image of a scene
$ coloraide-explorer render --all -o folder        # Create images of all the scenes in `scenes`
```

## Explore

Option             | Description
------------------ | -----------
`--port`, `-p`     | Port to use, 8790 if left out. With 0, it is any that is free.
`--no-open`, `-n`  | Don't open a browser.
`--scenes`, `-f`   | Folder for scenes, `scenes` in the current folder if left out.
`--color`          | [Color object](#other-color-objects) to use.
`--extras`         | Use the Color object of [ColorAide Extras][extras].

## Render

Option             | Description
------------------ | -----------
`--all`, `-a`      | Draw all the scenes in the folder for scenes.
`--output`, `-o`   | Image to create, or a folder to put images in.
`--set`, `-s`      | [Change something](#changing-a-scene) in every scene. Can be used several times.
`--theme`          | Draw in the `light` or `dark` theme, or in `both`.
`--suffix`         | Add something to the name of every image.
`--browser`, `-b`  | [Browser](#browsers) to draw with.
`--timeout`, `-t`  | Seconds to wait on an image, 120 if left out.
`--scenes`, `-f`   | Folder for scenes, `scenes` in the current folder if left out.
`--color`          | [Color object](#other-color-objects) to use.
`--extras`         | Use the Color object of [ColorAide Extras][extras].

It fails, with a non-zero exit code, if a scene contains anything that isn't recognized.

### One or Many

Images of single scenes, no matter where they are:

```console
$ coloraide-explorer render one.json -o one.png
$ coloraide-explorer render one.json two.json -o folder
```

Images of all scenes in a folder:

```console
$ coloraide-explorer render --all --scenes path/to/scenes -o folder
```

This includes scenes in the folders in it, whose images are put in folders of the same name.

With `-` as the scene, it is read from standard input.

### Changing a Scene

`--set` changes parts of a scene as it is drawn, but not the file:

```console
$ coloraide-explorer render mine.json -o mine.png --set space=oklab --set camera.azimuth=30 --set layers.0.gamut=rec2020
```

### Light and Dark

`--theme` draws in another theme, no matter which one the scene has. With `both`, there are two images of every scene, which
have the theme added to their name, such as `mine-dark.png` and `mine-light.png`:

```console
$ coloraide-explorer render mine.json -o mine.png --theme light
$ coloraide-explorer render --all -o folder --theme both
```

`--suffix` adds something to the name of every image, such as to draw only the light ones again without replacing others.
The equal sign is needed if it starts with a dash:

```console
$ coloraide-explorer render --all -o folder --theme light --suffix=-light
```

### Browsers

`render` uses Chrome, Chromium, Edge, Brave, or Firefox, in that order. Use `--browser`, or the environment variable
`EXPLORER_BROWSER`, to pick one. Safari cannot draw without a window.

Where the graphics card cannot be used, all but Firefox continue without it, which is slower.

Creating images with [`display`](scenes/index.md#scene) set to `display-p3` needs a Chromium based browser, as Firefox can
only create sRGB images. It fails instead of creating an image with the wrong colors.

## Which ColorAide Is Used

`explore` says which ColorAide it is using. The command always uses the one that is installed. To use the one in the current
folder, such as a checkout of ColorAide, run it as a module instead. Restart it after changing ColorAide.

```console
$ python3 -m coloraide_explorer explore
```

## Other Color Objects

To have the spaces of [ColorAide Extras][extras], use `--extras`. For those of a project, `--color` says where its Color
object is. Both work with `explore` and `render`, and `EXPLORER_COLOR` does the same as `--color` for all commands. Where
they are looked for is the same as with ColorAide.

```console
$ coloraide-explorer explore --extras
$ python3 -m coloraide_explorer explore --color project.colors:Color
```

Whatever a Color object lacks is added to a copy of it, so everything that ColorAide has can be used as well. Scenes don't
say which one they need.
