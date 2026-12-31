---
icon: lucide/users
---
# Contributing &amp; Support

There are many ways to help support this project, regardless of skills and abilities. If you enjoy this project and want
to get involved, consider checking out one of the various ways below. Feel free to get creative, there may be other ways
to contribute in which we have not thought of!

## Become a Sponsor :octicons-heart-fill-16:{: .heart-throb}

Open source projects take time and money. Help support the project by becoming a sponsor. You can add your support at
any tier you feel comfortable with. No amount is too little. We also accept one time contributions via PayPal.

[:octicons-mark-github-16: GitHub Sponsors](https://github.com/sponsors/facelessuser){: .md-button .md-button--primary }
[:fontawesome-brands-paypal: PayPal](https://www.paypal.me/facelessuser){ .md-button}

## Bug Reports

1. Please **read the documentation** and **search the issue tracker** to try and find the answer to your question
  **before** posting an issue.

2. When creating an issue on the repository, please provide as much info as possible:

    -   Version being used.
    -   Operating system.
    -   Version of Python.
    -   Errors in console.
    -   Detailed description of the problem.
    -   Examples for reproducing the error.  You can post pictures, but if specific text or code is required to
        reproduce the issue, please provide the text in a plain text format for easy copy/paste.

    The more info provided, the greater the chance someone will take the time to answer, implement, or fix the issue.

3. Be prepared to answer questions and provide additional information if required.  Issues in which the creator refuses
  to respond to follow up questions will be marked as stale and closed.

## Reviewing Code

Take part in reviewing pull requests and/or reviewing direct commits.  Make suggestions to improve the code and discuss
solutions to overcome weakness in the algorithm.

## Answer Questions in Issues

Take time and answer questions and offer suggestions to people who've created issues in the issue tracker. Often people
will have questions that you might have an answer for.  Or maybe you know how to help them accomplish a specific task
they are asking about. Feel free to share your experience to help others out.

## Pull Requests

Pull requests are welcome, and a great way to help fix bugs and add new features.

## Documentation Improvements

A ton of time has been spent not only creating and supporting this tool and related extensions, but also spent making
this documentation.  If you feel it is still lacking, show your appreciation for the tool and/or extensions by helping
to improve the documentation.

### Building the Documentation

The project uses [Hatch][hatch]. To look at the documentation while working on it:

```console
$ hatch run docs:serve
```

To check the spelling, which needs Aspell, and that all links work:

```console
$ hatch run docs:spellcheck
```

### Diagrams

Each diagram in the documentation is described by a scene in `docs/scenes`, or in a folder in it. The images are not
kept in the repository, but are drawn in `docs/src/markdown/images/diagrams` when the documentation is built, and have
the same name as their scene. They are not in folders, so every scene needs a name of its own. A second image, which
ends with `-light`, is shown when the documentation uses its light theme. This needs one of the
[browsers](../cli.md#browsers) that `render` uses.

`docs:serve` draws images that are missing, or that are older than their scene, as small drafts. Pull requests use drafts
as well, while the published documentation always has all images drawn in full quality. To see what they will look like, or
to draw them again after changing how something is drawn:

```console
$ hatch run docs:diagrams
```

Add `--draft` to draw all of them as drafts, and `--changed` to only draw those that are missing or older than their
scene.

In a page, add both images right after each other. The scene can be shown without repeating it:

````
![Oklab](../images/diagrams/gamut-3d.png#only-dark)
![Oklab](../images/diagrams/gamut-3d-light.png#only-light)

```json
;--8<-- "gamut-3d.json"
```
````

## Development

Command                       | Description
----------------------------- | -----------
`hatch run dev.py3.14:tests`  | Run the tests. Those that draw need one of the [browsers](../cli.md#browsers) that `render` uses, and are skipped without one.
`hatch run dev.py3.14:types`  | Check types.
`hatch run dev.py3.14:lint`   | Check the Python code.
`npm run lint`                | Check the code of the page, after `npm install`.
`hatch run dev.py3.14:web`    | Build the version that runs in the browser, and check that it starts. See [below](#trying-the-version-in-the-browser).

### Trying the Version in the Browser

The [version that needs no installation](../index.md#try-it-online) runs Python in the browser with [Pyodide][pyodide].
To try it with local changes, build it first, which also checks that it starts, and then serve it:

```console
$ hatch run dev.py3.14:web
$ python3 -m http.server 8799 --bind 127.0.0.1 --directory build/web
```

It is then at `http://127.0.0.1:8799/`, until the server is stopped with ++ctrl+c++. After changing something, build it
again and reload the page, the server can keep running. If the page is still the old one, reload it without the cache of
the browser.

Pyodide itself is downloaded, so this needs a connection to the internet. ColorAide is the one that is installed in the
environment of Hatch, not a local copy of its repository.

`docs:serve` builds this version as well, as a part of the documentation.

### Files

In `coloraide_explorer`:

File               | Description
------------------ | -----------
`scene.py`         | Checks scenes, and turns them into what is drawn.
`fields.py`        | What a scene can contain.
`layers.py`        | Every kind of layer, and what plots it.
`geometry.py`      | Turns colors into positions, points, lines, solids, and slices.
`charts.py`        | What is in charts.
`color.py`         | Decides which Color object everything uses.
`commands.py`      | What the command line does.
`server.py`        | Serves the page and does the math.
`chromaticity.py`  | The shapes that are in CIE diagrams.
`trace.py`         | Tells what ray tracing does.
`contours.py`      | Follows lines along which something is the same.
`filters.py`       | Filters the colors that are shown.
`curves.py`        | The curves that are in charts.
`page/renderer.js` | Draws a scene, the same way for the window and for images.
`page/spatial.js`  | Draws 3D scenes.
`page/flat.js`     | Draws 2D scenes and CIE diagrams.
`page/chart.js`    | Draws charts.
`page/geometry.js` | The shapes of solids, cutting them open, and finding what a ray gets to.
`page/common.js`   | What the drawing code has in common.
`page/dialog.js`   | Asks for names of files, and before losing changes.
`page/app.js`      | The window.

To add a kind of layer, write a function that plots it, and describe it in `LAYERS`, in `layers.py`: where it is shown, its
fields, and what is special about it, such as having points or a solid. Fields that all layers with lines or points have are
added to it, and the window creates the controls. A test makes sure that its fields are in the documentation.
