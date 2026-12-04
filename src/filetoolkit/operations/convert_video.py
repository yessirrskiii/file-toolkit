from fractions import Fraction

from filetoolkit.core.base import FileKind, Operation, Param, ToolkitError
from filetoolkit.core.batch import convert_each
from filetoolkit.core.ffmpeg import Media

EVEN_SIZE = ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-pix_fmt", "yuv420p"]
H264 = ["-c:v", "libx264", "-crf", "20", *EVEN_SIZE]
AAC = ["-c:a", "aac", "-b:a", "192k"]
# libopus refuses some kinds of surround sound unless they are converted first.
OPUS = ["-c:a", "libopus", "-b:a", "160k", "-af", "aformat=channel_layouts=7.1|5.1|stereo|mono"]

# For each format: the video and audio it can hold as they are, and how to make them otherwise.
FORMATS = {
    "mp4": ({"h264", "hevc"}, {"aac", "mp3"}, H264, AAC),
    "mkv": (
        {"h264", "hevc", "vp8", "vp9", "av1", "mpeg4", "mpeg2video"},
        {"aac", "mp3", "ac3", "eac3", "dts", "flac", "opus", "vorbis"},
        H264,
        AAC,
    ),
    "mov": ({"h264", "hevc", "prores"}, {"aac", "mp3", "alac", "pcm_s16le"}, H264, AAC),
    "webm": (
        {"vp8", "vp9", "av1"},
        {"opus", "vorbis"},
        ["-c:v", "libvpx-vp9", "-crf", "31", "-b:v", "0", "-row-mt", "1", "-cpu-used", "4", *EVEN_SIZE],
        OPUS,
    ),
    "avi": (
        {"mpeg4"},
        {"mp3"},
        ["-c:v", "mpeg4", "-vtag", "xvid", "-q:v", "3", *EVEN_SIZE],
        ["-c:a", "libmp3lame", "-b:a", "192k"],
    ),
}


class ConvertVideo(Operation):
    id = "convert-video"
    name = "Convert videos"
    description = "Save videos in another format, without losing quality when possible."
    category = "Video"
    suffix = ""
    input_kind = FileKind.VIDEO
    output_kind = FileKind.VIDEO
    max_inputs = None
    requires = ("ffmpeg",)
    params = (
        Param(
            "format",
            "choice",
            "mp4: works everywhere. webm: for websites, slow to make. avi: for old devices.",
            default="mp4",
            choices=tuple(FORMATS),
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        return convert_each(
            inputs,
            output_dir,
            progress,
            lambda path: f"{path.stem}{self.suffix}.{params['format']}",
            lambda path, target, report: convert_video(path, target, params["format"], report),
        )


def convert_video(path, target, format, report) -> str:
    media = open_video(path)
    good_video, good_audio, new_video, new_audio = FORMATS[format]
    sound = new_audio
    if all(stream["codec_name"] in good_audio for stream in media.audio):
        sound = ["-c:a", "copy"]
    if format == "avi":  # it needs a steady frame rate, which phone videos don't have
        rate = Fraction(media.video["avg_frame_rate"].replace("/0", "/1")).limit_denominator(1001)
        new_video = [*new_video, "-r", str(min(rate, 60) or 30)]

    copy = ["-c:v", "copy"]
    if media.video["codec_name"] == "hevc" and format in ("mp4", "mov"):
        copy += ["-tag:v", "hvc1"]  # Apple devices need this
    tries = [new_video]
    if media.video["codec_name"] in good_video:
        tries.insert(0, copy)
    for picture in tries:
        try:
            media.convert(target, [*streams(media), *picture, *sound, *fast_start(format)], report)
            break
        except ToolkitError:  # some videos can't be copied after all
            if picture is tries[-1]:
                raise
    return f"{path.name}: the subtitles were left out." if media.has_subtitles else ""


def open_video(path) -> Media:
    media = Media(path)
    if media.video is None:
        raise ToolkitError(f"{path.name} has no video.")
    return media


def streams(media: Media) -> list[str]:
    """Choose the video and every sound track. Also keeps the recording date, which FFmpeg drops."""
    chosen = [media.video, *media.audio]
    options = [option for stream in chosen for option in ("-map", f"0:{stream['index']}")]
    return [*options, "-metadata", f"creation_time={media.date}"] if media.date else options


def fast_start(format: str) -> list[str]:
    """Let websites play the video before it has fully loaded."""
    return ["-movflags", "+faststart"] if format in ("mp4", "mov") else []
