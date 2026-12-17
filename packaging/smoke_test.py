"""Checks the packaged app the way another PC would run it: without conda or Python on PATH,
and with a fresh app folder. Run with the filetoolkit env's python, after build.ps1.

    python packaging/smoke_test.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pikepdf
import pillow_heif
import pypdfium2
from PIL import Image, ImageDraw, ImageFont

APP = Path(os.environ["LOCALAPPDATA"]) / "filetoolkit-build" / "dist" / "File Toolkit"
CLI = APP / "filetoolkit.exe"
failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([str(CLI), *args], capture_output=True, text=True, env=ENV, timeout=300)


def make_pdf(path: Path, pages: int) -> Path:
    with pikepdf.new() as pdf:
        for _ in range(pages):
            pdf.add_blank_page(page_size=(300, 400))
        pdf.save(path)
    return path


def pdf_text(path: Path) -> str:
    document = pypdfium2.PdfDocument(path)
    try:
        return "".join(document[index].get_textpage().get_text_range() for index in range(len(document)))
    finally:
        document.close()


work = Path(tempfile.mkdtemp(prefix="filetoolkit-smoke-"))
app_data = work / "appdata"
ENV = os.environ | {
    "LOCALAPPDATA": str(app_data),  # no settings, no languages of its own
    "PATH": os.pathsep.join(
        part for part in os.environ["PATH"].split(os.pathsep)
        if not any(word in part.lower() for word in ("miniforge", "conda", "python"))
    ),
}
ENV.pop("PYTHONPATH", None)
has_ffmpeg = shutil.which("ffmpeg", path=ENV["PATH"]) is not None
has_tesseract = Path(os.path.expandvars(r"%ProgramFiles%\Tesseract-OCR\tesseract.exe")).exists()
files = work / "files"
files.mkdir()

done = run("list")
check("list", done.returncode == 0 and "pipelines" not in done.stderr.lower() and "ocr " in done.stdout, done.stderr)

one = make_pdf(files / "one.pdf", 3)
done = run("rotate", str(one), "--pages", "2")
check("rotate", done.returncode == 0 and (files / "one_rotated.pdf").exists(), done.stderr)

folder = files / "folder"
folder.mkdir()
for name in ("a.pdf", "b.pdf"):
    make_pdf(folder / name, 2)
done = run("page-numbers", str(folder), "-o", str(work / "numbered"))
check("a folder", done.returncode == 0 and len(list((work / "numbered").glob("*.pdf"))) == 2, done.stderr)

with pikepdf.open(one) as pdf:  # XMP metadata, so that it goes through lxml
    with pdf.open_metadata() as xmp:
        xmp["dc:title"] = "Old"
    pdf.save(files / "described.pdf")
done = run("edit-metadata", str(files / "described.pdf"), "--title", "Smoke")
with pikepdf.open(files / "described_edited.pdf") as pdf:
    titles = (str(pdf.docinfo.get("/Title")), pdf.open_metadata().get("dc:title"))
    check("edit metadata (lxml)", done.returncode == 0 and titles == ("Smoke", "Smoke"), done.stderr or str(titles))

app_data.joinpath("filetoolkit").mkdir(parents=True, exist_ok=True)
app_data.joinpath("filetoolkit", "settings.json").write_text(json.dumps({
    "saved_options": {"rotate": {"Half": {"angle": "180"}}},
    "pipelines": {"Turn and number": [{"tool": "rotate", "saved": "Half"}, {"tool": "page-numbers"}]},
}))
done = run("turn-and-number", str(one), "-o", str(work / "pipeline"))
check("pipeline", done.returncode == 0 and (work / "pipeline" / "one_rotated_numbered.pdf").exists(), done.stderr)

scribble = Image.new("RGB", (200, 60), "white")
ImageDraw.Draw(scribble).line([(10, 50), (100, 10), (190, 50)], fill="black", width=6)
scribble.save(files / "signature.jpg")
done = run("sign", str(one), "--image", str(files / "signature.jpg"), "--text", "Signed {date}", "--x", "1", "--y", "2")
signed = files / "one_signed.pdf"
check("sign", done.returncode == 0 and signed.exists() and "Signed 20" in pdf_text(signed), done.stderr)

photo = files / "photo.heic"
pillow_heif.from_pillow(Image.new("RGB", (64, 48), "orange")).save(photo)
done = run("convert-image", str(photo), "--format", "png")
check("HEIC photo (pillow-heif)", done.returncode == 0 and (files / "photo.png").exists(), done.stderr)

if has_tesseract:
    picture = Image.new("L", (1700, 600), "white")
    ImageDraw.Draw(picture).text((100, 200), "Packaged reading works", "black", ImageFont.truetype("arial.ttf", 80))
    picture.save(files / "scan.png")
    done = run("images-to-pdf", str(files / "scan.png"))
    done = run("ocr", str(files / "scan.pdf"), "--language", "eng") if done.returncode == 0 else done
    text = pdf_text(files / "scan_ocr.pdf") if done.returncode == 0 else ""
    check("OCR with the packaged languages", "Packaged" in text, done.stderr or text)
else:
    print("skip OCR: Tesseract isn't installed")

if has_ffmpeg:
    video = files / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=1:size=160x120:rate=10",
         "-f", "lavfi", "-i", "sine=duration=1", "-shortest", "-pix_fmt", "yuv420p", str(video)],
        check=True, env=ENV,
    )
    done = run("convert-audio", str(video), "--format", "mp3")
    check("video to audio (FFmpeg)", done.returncode == 0 and (files / "clip.mp3").exists(), done.stderr)
else:
    print("skip video: FFmpeg isn't on PATH")

# The window: it must start and stay open without errors
window = subprocess.Popen([str(APP / "File Toolkit.exe")], env=ENV)
time.sleep(8)
running = window.poll() is None
window.kill()
log = app_data / "filetoolkit" / "filetoolkit.log"
log_text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
check("window starts", running and "CRITICAL" not in log_text and "Traceback" not in log_text, log_text[-2000:])

print(f"\n{len(failures)} failed." if failures else "\nAll checks passed.")
shutil.rmtree(work, ignore_errors=True)
sys.exit(1 if failures else 0)
