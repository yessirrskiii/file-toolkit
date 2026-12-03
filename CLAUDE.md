# PDF Toolkit

A personal, local PDF app for Windows, extended over many sessions. All PDF logic lives in a core package that knows nothing about the interface. The CLI is generated from the list of operations, and the PySide6 GUI (Phase 2) will be too.

## Rules

1. **Ask before installing anything.** Say what it is, why it's needed, its size and its licence, then wait for an OK.
2. **Work in phases.** Stop at the end of each one, summarize, and ask before continuing.
3. Every operation gets a test with a small generated PDF.
4. Never overwrite or change input files.
5. No AGPL libraries (PyMuPDF, Ghostscript) without a new decision.

## Project log

The log is in the Obsidian vault, not in this repo: `C:\Users\andre\OneDrive\Documents\Projects\Projects\PDF APP`

- `Roadmap.md`: current status and what's next. Read it first.
- `Decisions.md`: date, decision, reason, alternatives. Add every decision that is hard to reverse.
- `Log.md`: add a short entry at the end of each session.
- `Issues.md`: the user's bug list. Tick items when fixed.
- `Brief.md`: the original brief, with the full feature list and the phases.

Don't commit in the vault. It has its own backup.

## Commands

```powershell
conda run -n pdftoolkit pdftoolkit list
conda run -n pdftoolkit python -m pytest
```

Setup is in `README.md`. Plain `python` may point to another conda env, so always use the `pdftoolkit` one.

## Structure

- `core/base.py`: `Operation`, `Param`, `Result`, `ToolkitError`
- `core/registry.py`: finds the operations
- `core/deps.py`: checks which libraries and programs are installed
- `core/pages.py`: page ranges such as `1-3,5,8-end`
- `core/output.py`: safe output files
- `core/pdf.py`: opens PDFs with clear errors
- `operations/`: one file per operation
- `cli/main.py`: the command line

Interfaces call `operation.execute()`, which checks the inputs and then calls `run()`.

## How to add an operation

1. Create `src/pdftoolkit/operations/<id>.py` from the template below.
2. If it needs a new library or program, add it to `DEPENDENCIES` in `core/deps.py`. Ask before installing it.
3. Add `tests/test_<id>.py`. The `make_pdf` and `page_widths` fixtures create and check sample PDFs.
4. Run the tests, then update `Roadmap.md` in the vault.

It then appears in the CLI by itself.

```python
from pdftoolkit.core.base import Operation, Param, Result
from pdftoolkit.core.output import OutputFiles
from pdftoolkit.core.pages import parse_pages
from pdftoolkit.core.pdf import open_pdf


class Rotate(Operation):
    id = "rotate"
    name = "Rotate"
    description = "Rotate all pages or selected ones."
    category = "Pages"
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
            pdf.save(out.new(f"{path.stem}_rotated.pdf"))
        return Result(out.paths)
```

## Conventions

- Import PDF libraries inside `run()`, never at the top of an operation's file. Otherwise the app can't start when one is missing. A test checks this.
- Write every output through `OutputFiles`. It avoids overwriting, and removes partial files if the job fails.
- Name outputs `<input>_<what was done>.pdf`.
- For problems the user can fix, raise `ToolkitError` with a message that names the file.
- Call `progress(fraction, message)` regularly in long jobs. It is also how a job gets cancelled, so don't catch `Cancelled`.
