# File Toolkit

A personal, local app for Windows that works on files, extended over many sessions. It also has image, video and audio tools. All file logic lives in a core package that knows nothing about the interface. The CLI and the PySide6 window are both generated from the list of operations.

## Rules

1. **Ask before installing anything.** Say what it is, why it's needed, its size and its licence, then wait for an OK.
2. **Work in phases.** Stop at the end of each one, summarize, and ask before continuing.
3. Every operation gets a test with a small generated PDF.
4. Never overwrite or change input files.
5. No AGPL libraries (PyMuPDF, Ghostscript) without a new decision.

## Project log

The log is in an Obsidian vault, not in this repo. Its folder is in `CLAUDE.local.md`, which isn't committed.

- `Roadmap.md`: current status and what's next. Read it first.
- `Features.md`: how to use each feature. **Whenever a feature is added or changed, update it** with the syntax, the different ways to use the feature (for example, compress has presets and a custom DPI), and its limits. Write it for the user, with an example command for each way.
- `Decisions.md`: date, decision, reason, alternatives. Add every decision that is hard to reverse.
- `Log.md`: add a short entry at the end of each session.
- `Issues.md`: the user's bug list. Tick items when fixed.
- `Brief.md`: the original brief, with the full feature list and the phases.

Don't commit in the vault. It has its own backup.

## Commands

```powershell
conda run -n filetoolkit filetoolkit list
conda run -n filetoolkit filetoolkit-gui
conda run -n filetoolkit python -m pytest
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
conda run -n filetoolkit python packaging\smoke_test.py
```

The last two build the packaged app in `%LOCALAPPDATA%\filetoolkit-build` and check it. Run them from the Bash tool: the PowerShell tool may see a different `%LOCALAPPDATA%`, without the OCR languages. After adding a library or a program, rebuild and run the check, and add the new tool to it if it needs one.

Setup is in `README.md`. Plain `python` may point to another conda env, so always use the `filetoolkit` one.

## Structure

- `core/base.py`: `Operation`, `Param`, `Result`, `ToolkitError`
- `core/registry.py`: finds the operations
- `core/deps.py`: checks which libraries and programs are installed
- `core/pages.py`: page ranges such as `1-3,5,8-end`
- `core/output.py`: safe output files
- `core/pdf.py`: opens PDFs with clear errors, and copies pages between PDFs
- `core/pdfium.py`: turns pages into pictures and text. PDFium can't do two things at once, so always open files with `open_document`
- `core/stamp.py`: draws text and pictures on existing pages, the right way up
- `core/images.py`: opens and saves pictures, including HEIC
- `core/batch.py`: `convert_each` makes one new file per input, and skips the ones that fail
- `core/files.py`: the file names each kind of input has, and `expand`, which turns folders into their files
- `core/ffmpeg.py`: `Media` reads video and audio files, and converts them with FFmpeg
- `core/tesseract.py`: reads text in pictures, for OCR. Languages are in `%LOCALAPPDATA%\filetoolkit\tessdata`, or else in the packaged app's own `tessdata`
- `core/app_files.py`: settings and log, in `%LOCALAPPDATA%\filetoolkit`
- `core/saved_options.py`: named sets of a tool's options (presets), in settings.json
- `core/pipeline.py`: `Pipeline`, an operation that runs several tools in a row. `load_pipelines` makes them from settings.json, after the settings are applied
- `operations/`: one file per operation
- `cli/main.py`: the command line
- `ui/window.py`: the window. `ui/widgets.py` has the file list and the options form, `ui/page_order.py` the draggable thumbnails, `ui/job.py` runs operations in the background, `ui/settings.py` is the settings screen, `ui/pipelines.py` the pipeline editor, `ui/place.py` the page on which to drag a signature (for operations with `placeable = True`)
- `packaging/`: the PyInstaller recipe (`filetoolkit.spec`), `build.ps1`, the licence copier and `smoke_test.py`. Tools are found while the app runs, so the recipe lists `filetoolkit.operations` explicitly; new operations need no change there

Interfaces call `operation.execute()`, which checks the inputs and then calls `run()`. Given several files, an operation with `max_inputs = 1` runs once per file, so `run()` always gets one. Set `batch = False` if its options only make sense for one file, as in reorder.

## How to add an operation

1. Create `src/filetoolkit/operations/<id>.py` from the template below (a shorter `rotate.py`).
2. If it needs a new library or program, add it to `DEPENDENCIES` in `core/deps.py`. Ask before installing it.
3. Add `tests/test_<id>.py`. The `make_pdf` and `page_widths` fixtures create and check sample PDFs.
4. Run the tests, then update `Features.md` and `Roadmap.md` in the vault.

It then appears in the CLI and the window by itself.

```python
from filetoolkit.core.base import Operation, Param, Result
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf


class Rotate(Operation):
    id = "rotate"
    name = "Rotate"
    description = "Rotate all pages or selected ones."
    category = "PDF"
    suffix = "_rotated"
    requires = ("pikepdf",)
    params = (
        Param("pages", "pages", "Pages to rotate", default="1-end"),
        Param("angle", "choice", "Degrees clockwise", default="90", choices=("90", "180", "270")),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            for index in set(parse_pages(params["pages"], len(pdf.pages))):
                pdf.pages[index].rotate(int(params["angle"]), relative=True)
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"))
        return Result(out.paths)
```

## Conventions

- Video and audio tests are skipped when FFmpeg isn't on PATH, and OCR tests when Tesseract isn't installed. Check that they really ran.
- In window tests, wait with `app.processEvents()` and `time.sleep()`. `QTest.qWait` blocks Python's background threads.
- Import PDF libraries inside `run()`, never at the top of an operation's file. Otherwise the app can't start when one is missing. A test checks this.
- Write every output through `OutputFiles`. It avoids overwriting, and removes partial files if the job fails.
- Name outputs with the input's name plus `self.suffix`, because the user can change the suffix in the settings.
- Copy pages between PDFs with `add_pages` or `copy_pages` from `core/pdf.py`, not `pages.append` or `pages.extend`. They keep bookmarks, links and forms, and leave nothing hidden from the other pages.
- For secrets, use a `password` param. It stays out of the log and the settings file.
- For problems the user can fix, raise `ToolkitError` with a message that names the file.
- Call `progress(fraction, message)` regularly in long jobs. It is also how a job gets cancelled, so don't catch `Cancelled`.
