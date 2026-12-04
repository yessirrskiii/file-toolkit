from filetoolkit.core.base import FileKind, Operation, Param, ToolkitError
from filetoolkit.core.batch import convert_each
from filetoolkit.core.ffmpeg import Media

# For each format: the sound it can hold as it is, and how to make it otherwise.
FORMATS = {
    "mp3": ({"mp3"}, "libmp3lame"),
    "m4a": ({"aac", "alac"}, "aac"),
    "ogg": ({"vorbis", "opus"}, "libvorbis"),
    "wav": ({"pcm_s16le", "pcm_s24le"}, "pcm"),
    "flac": ({"flac"}, "flac"),
}
VORBIS_QUALITY = {"128": "4", "192": "6", "256": "8", "320": "9"}


class ConvertAudio(Operation):
    id = "convert-audio"
    name = "Convert audio"
    description = "Save audio in another format, or take the sound out of a video."
    category = "Audio"
    suffix = ""
    input_kind = FileKind.AUDIO
    output_kind = FileKind.AUDIO
    max_inputs = None
    requires = ("ffmpeg",)
    params = (
        Param(
            "format",
            "choice",
            "mp3: works everywhere. m4a, ogg: similar. wav, flac: no quality loss, big files.",
            default="mp3",
            choices=tuple(FORMATS),
        ),
        Param(
            "bitrate",
            "choice",
            "Quality in kbps, for mp3, m4a and ogg. auto: 192, or unchanged if the sound already fits.",
            default="auto",
            choices=("auto", *VORBIS_QUALITY),
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        return convert_each(
            inputs,
            output_dir,
            progress,
            lambda path: f"{path.stem}{self.suffix}.{params['format']}",
            lambda path, target, report: convert_audio(path, target, **params, report=report),
        )


def convert_audio(path, target, format, bitrate, report) -> str:
    media = Media(path)
    if not media.audio:
        raise ToolkitError(f"{path.name} has no sound.")
    sound = media.audio[0]
    options = ["-map", f"0:{sound['index']}"]
    if media.video:  # its details are about the video, such as where it was filmed
        options += ["-map_metadata", "-1"]
    elif media.format == "ogg":  # it keeps the title and artist with the sound, not with the file
        options += ["-map_metadata", f"0:s:{sound['index']}"]
    if media.covers and format in ("mp3", "m4a", "flac"):
        options += ["-map", f"0:{media.covers[0]['index']}", "-c:v", "copy"]
        options += ["-disposition:v:0", "attached_pic"]

    fits, encoder = FORMATS[format]
    has_bitrate = format in ("mp3", "m4a", "ogg")
    if sound["codec_name"] in fits and (bitrate == "auto" or not has_bitrate):
        options += ["-c:a", "copy"]
    elif has_bitrate:
        bitrate = "192" if bitrate == "auto" else bitrate
        quality = ["-q:a", VORBIS_QUALITY[bitrate]] if format == "ogg" else ["-b:a", f"{bitrate}k"]
        options += ["-c:a", encoder, *quality]
    else:
        bits = max(int(sound.get(name) or 0) for name in ("bits_per_sample", "bits_per_raw_sample"))
        if format == "wav":
            encoder = "pcm_s24le" if bits > 16 else "pcm_s16le"
        options += ["-c:a", encoder]
        if format == "flac":
            options += ["-sample_fmt", "s32" if bits > 16 else "s16"]
    media.convert(target, options, report)
    return ""
