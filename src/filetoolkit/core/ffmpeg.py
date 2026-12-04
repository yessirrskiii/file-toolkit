"""Runs FFmpeg, the program behind the video and audio tools."""

import json
import logging
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from filetoolkit.core.base import ToolkitError

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # only exists on Windows


class Media:
    """What is inside a video or audio file."""

    def __init__(self, path: Path):
        command = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]
        done = subprocess.run(
            command, capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW
        )
        if done.returncode:
            raise ToolkitError(f"{path.name} can't be used: it's damaged or not a video or audio file.")
        found = json.loads(done.stdout)
        streams = found.get("streams", [])
        self.path = path
        self.duration = float(found["format"].get("duration", 0))
        self.format = found["format"]["format_name"]
        self.date = found["format"].get("tags", {}).get("creation_time", "")
        pictures = [stream for stream in streams if stream.get("codec_type") == "video"]
        self.covers = [stream for stream in pictures if stream["disposition"]["attached_pic"]]
        self.video = next((stream for stream in pictures if stream not in self.covers), None)
        # Newer iPhones add a second sound track (apac) that FFmpeg can't read.
        self.audio = [
            stream
            for stream in streams
            if stream.get("codec_type") == "audio"
            and stream.get("codec_name", "unknown") not in ("unknown", "none", "apac")
        ]
        self.has_subtitles = any(stream.get("codec_type") == "subtitle" for stream in streams)

    def convert(self, target: Path, options: list[str], report: Callable[[float], None]) -> None:
        """Run FFmpeg on this file. Stops it if report() raises, for example to cancel."""
        command = ["ffmpeg", "-y", "-nostdin", "-v", "error", "-progress", "pipe:1", "-stats_period", "0.2"]
        command += ["-fflags", "+genpts", "-i", str(self.path), *options, str(target)]
        logging.info("%s", command)
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=errors,
                text=True,
                encoding="utf-8",
                creationflags=NO_WINDOW,
            )
            try:
                for line in process.stdout:
                    name, _, value = line.strip().partition("=")
                    if name == "out_time_us":
                        done = int(value) / 1e6 if value.lstrip("-").isdigit() else 0
                        report(min(max(done / self.duration, 0), 1) if self.duration else 0)
                process.wait()
            finally:
                process.kill()  # does nothing if it has already finished
                process.wait()
                process.stdout.close()
            errors.seek(0)
            if problems := errors.read().decode("utf-8", "replace").strip():
                logging.info("FFmpeg on %s: %s", self.path.name, problems[-5000:])
        if process.returncode:
            raise ToolkitError(f"{self.path.name} can't be converted. The log file has the details.")
