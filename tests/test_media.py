import shutil
import subprocess
import time

import pytest

from filetoolkit.core.base import Cancelled, ToolkitError
from filetoolkit.core.ffmpeg import Media
from filetoolkit.operations.compress_video import CompressVideo
from filetoolkit.operations.convert_audio import ConvertAudio
from filetoolkit.operations.convert_video import ConvertVideo

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg isn't installed")

SOUND = ["-f", "lavfi", "-i", "sine=duration=1"]


def ffmpeg(*arguments):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, arguments)], check=True)


@pytest.fixture
def make_video(tmp_path):
    def make(name, size="320x240", options=("-c:v", "libx264", "-c:a", "aac"), seconds=1):
        path = tmp_path / name
        picture = f"testsrc=size={size}:rate=30:duration={seconds}"
        ffmpeg("-f", "lavfi", "-i", picture, *SOUND, "-pix_fmt", "yuv420p", *options, path)
        return path

    return make


def codecs(path):
    media = Media(path)
    return media.video["codec_name"], media.audio[0]["codec_name"]


@pytest.mark.parametrize(
    ("format", "expected"),
    [
        ("mp4", ("h264", "aac")),
        ("mkv", ("h264", "aac")),
        ("mov", ("h264", "aac")),
        ("webm", ("vp9", "opus")),
        ("avi", ("mpeg4", "mp3")),
    ],
)
@pytest.mark.parametrize("source", ["in.mkv", "in.webm", "in.avi"])
def test_convert_video(make_video, source, format, expected):
    options = {"in.mkv": ("-c:v", "libx264", "-c:a", "aac")}.get(source, ())
    path = make_video(source, options=options)
    before = path.read_bytes()
    output = ConvertVideo().execute([path], {"format": format}).outputs[0]
    assert path.read_bytes() == before
    if source == "in.mkv":
        assert codecs(output) == expected
    assert 0.9 < Media(output).duration < 1.2


def frames(path):
    """A fingerprint of the stored video, which only stays the same if it was copied."""
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v", "-c", "copy"]
    command += ["-bsf:v", "h264_mp4toannexb", "-f", "h264", "-"]
    return subprocess.run(command, capture_output=True, check=True).stdout


def test_video_is_copied_when_it_fits(make_video):
    path = make_video("in.mov")
    output = ConvertVideo().execute([path], {"format": "mp4"}).outputs[0]
    assert frames(output) == frames(path)


def test_date_and_location(make_video):
    details = ("-metadata", "creation_time=2026-12-04T10:00:00Z", "-metadata", "location=+45.5+009.2/")
    path = make_video("in.mov", options=details)
    assert Media(ConvertVideo().execute([path]).outputs[0]).date.startswith("2026-12-04T10:00:00")
    assert b"+45.5" not in ConvertAudio().execute([path]).outputs[0].read_bytes()


def test_surround_sound_to_webm(make_video):
    surround = ("-c:v", "libx264", "-c:a", "ac3", "-af", "aformat=channel_layouts=5.1(side)")
    path = make_video("in.mkv", options=surround)
    output = ConvertVideo().execute([path], {"format": "webm"}).outputs[0]
    assert Media(output).audio[0]["channels"] == 6


def test_video_without_sound_and_with_odd_size(tmp_path):
    path = tmp_path / "odd.mkv"
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=321x241:duration=1", "-c:v", "ffv1", path)
    for output in (
        ConvertVideo().execute([path]).outputs[0],
        CompressVideo().execute([path]).outputs[0],
    ):
        assert (Media(output).video["width"], Media(output).audio) == (320, [])


@pytest.mark.parametrize(("size", "expected"), [("1280x720", (854, 480)), ("720x1280", (480, 854))])
def test_compress_video(make_video, size, expected):
    path = make_video("in.mp4", size, ("-c:v", "libx264", "-crf", "5"))
    result = CompressVideo().execute([path], {"resolution": "480"})
    video = Media(result.outputs[0]).video
    assert result.outputs[0].name == "in_compressed.mp4"
    assert (video["width"], video["height"]) == expected
    assert "smaller" in result.message


def test_bigger_video_is_not_saved(make_video):
    path = make_video("in.mp4", options=("-c:v", "libx264", "-crf", "45", "-b:a", "32k"))
    assert CompressVideo().execute([path], {"quality": "high"}).outputs == []


def test_subtitles_are_mentioned(make_video, tmp_path):
    subtitles = tmp_path / "in.srt"
    subtitles.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
    path = tmp_path / "subtitled.mkv"
    ffmpeg("-i", make_video("in.mp4"), "-i", subtitles, "-c", "copy", path)
    assert "subtitles were left out" in ConvertVideo().execute([path]).message


@pytest.mark.parametrize("format", ["mp3", "m4a", "ogg", "wav", "flac"])
@pytest.mark.parametrize("source", ["in.mp3", "in.m4a", "in.ogg", "in.wav", "in.flac", "in.mp4"])
def test_convert_audio(make_video, tmp_path, source, format):
    path = tmp_path / source
    if source == "in.mp4":
        make_video(source)
    else:
        vorbis = ["-c:a", "libvorbis"] if source == "in.ogg" else []
        ffmpeg(*SOUND, "-metadata", "title=Song", *vorbis, path)
    output = ConvertAudio().execute([path], {"format": format}).outputs[0]
    media = Media(output)
    assert (media.video, len(media.audio)) == (None, 1)
    assert 0.9 < media.duration < 1.2
    if source != "in.mp4":
        assert "Song" in output.read_bytes().decode("latin-1")


@pytest.mark.parametrize("format", ["mp3", "m4a", "ogg"])
def test_bitrate(tmp_path, format):
    path = tmp_path / "in.wav"
    ffmpeg("-f", "lavfi", "-i", "anoisesrc=duration=3", "-ac", "2", path)
    sizes = [
        ConvertAudio().execute([path], {"format": format, "bitrate": bitrate}).outputs[0].stat().st_size
        for bitrate in ("128", "320")
    ]
    assert sizes[1] > 1.5 * sizes[0]


@pytest.mark.parametrize("format", ["mp3", "m4a", "flac", "ogg"])
def test_cover_picture(tmp_path, format):
    cover, path = tmp_path / "cover.jpg", tmp_path / "in.mp3"
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=100x100", "-frames:v", "1", cover)
    both = ["-map", "0", "-map", "1", "-c:v", "copy", "-disposition:v", "attached_pic"]
    ffmpeg(*SOUND, "-i", cover, *both, path)
    output = ConvertAudio().execute([path], {"format": format}).outputs[0]
    assert len(Media(output).covers) == (0 if format == "ogg" else 1)


def test_unusable_files(tmp_path, make_video):
    bad, silent = tmp_path / "bad.mp4", tmp_path / "silent.mp4"
    bad.write_text("not a video")
    ffmpeg("-f", "lavfi", "-i", "testsrc=duration=1", silent)
    result = ConvertAudio().execute([bad, silent, make_video("good.mp4")])
    assert [path.name for path in result.outputs] == ["good.mp3"]
    assert "bad.mp4 can't be used" in result.message
    assert "silent.mp4 has no sound" in result.message
    with pytest.raises(ToolkitError, match="no video"):
        ConvertVideo().execute(result.outputs)


def test_cancelling_stops_ffmpeg(make_video, tmp_path):
    path = make_video("long.mp4", "1920x1080", ("-c:v", "libx264", "-preset", "ultrafast"), seconds=60)
    started = time.monotonic()

    def progress(fraction, message):
        if fraction > 0:
            raise Cancelled

    with pytest.raises(Cancelled):
        ConvertVideo().execute([path], {"format": "webm"}, progress=progress)
    assert time.monotonic() - started < 10
    assert list(tmp_path.iterdir()) == [path]  # impossible on Windows if FFmpeg still used its file
