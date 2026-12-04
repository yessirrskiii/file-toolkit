from filetoolkit.core.base import FileKind, Operation, Param
from filetoolkit.core.batch import convert_each
from filetoolkit.operations.convert_video import fast_start, open_video, streams

QUALITY = {"high": "23", "medium": "27", "low": "31"}  # for H.264, where lower numbers are better


class CompressVideo(Operation):
    id = "compress-video"
    name = "Compress videos"
    description = "Make videos smaller. The result is always an MP4."
    category = "Video"
    suffix = "_compressed"
    input_kind = FileKind.VIDEO
    output_kind = FileKind.VIDEO
    max_inputs = None
    requires = ("ffmpeg",)
    params = (
        Param(
            "quality",
            "choice",
            "high: best picture. low: smallest file.",
            default="medium",
            choices=tuple(QUALITY),
        ),
        Param(
            "resolution",
            "choice",
            "1080 is Full HD. Smaller videos are never enlarged.",
            default="original",
            choices=("original", "1080", "720", "480"),
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        def convert(path, target, report):
            media = open_video(path)
            options = ["-c:v", "libx264", "-crf", QUALITY[params["quality"]], "-pix_fmt", "yuv420p"]
            options += ["-vf", scale(params["resolution"]), "-c:a", "aac", "-b:a", "128k"]
            media.convert(target, [*streams(media), *options, *fast_start("mp4")], report)
            return f"{path.name}: the subtitles were left out." if media.has_subtitles else ""

        return convert_each(
            inputs,
            output_dir,
            progress,
            lambda path: f"{path.stem}{self.suffix}.mp4",
            convert,
            only_smaller=True,
        )


def scale(resolution: str) -> str:
    """Limit the shorter side, so upright phone videos work too. H.264 needs even sizes."""
    if resolution == "original":
        return "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    width = f"if(lt(iw,ih),trunc(min(iw,{resolution})/2)*2,-2)"
    height = f"if(lt(iw,ih),-2,trunc(min(ih,{resolution})/2)*2)"
    return f"scale='{width}':'{height}'"
