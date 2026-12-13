#!/usr/bin/env python3
"""Compress audio to a size limit (10 MB by default).

Audio is converted to mono MP3 by default. Requires ffmpeg and ffprobe on PATH.
The source file is never overwritten.
"""

from __future__ import annotations
import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def duration_seconds(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    try:
        seconds = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError("Could not read the audio duration.") from exc
    if seconds <= 0:
        raise RuntimeError("The audio duration must be greater than zero.")
    return seconds


def encode(source: Path, destination: Path, bitrate: int, codec: str) -> None:
    encoder = "libopus" if codec == "opus" else "libmp3lame"
    sample_rate = ["-ar", "22050"] if codec == "mp3" and bitrate < 32 else []
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
         "-map", "0:a:0", "-map_metadata", "0", "-vn", "-ac", "1",
         *sample_rate, "-codec:a", encoder, "-b:a", f"{bitrate}k", str(destination)],
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Audio file to compress")
    parser.add_argument("-o", "--output", type=Path,
                        help="Output path (default: <input>_compressed.<format>)")
    parser.add_argument("--format", choices=("opus", "mp3"), default="mp3",
                        help="Output codec (default: mp3)")
    parser.add_argument("-s", "--size-mb", type=float, default=13,
                        help="Maximum output size in decimal MB (default: 13)")
    args = parser.parse_args()

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        parser.error("ffmpeg and ffprobe must be installed and available on PATH")
    source = args.input.expanduser().resolve()
    if not source.is_file():
        parser.error(f"Input file does not exist: {source}")
    if args.size_mb <= 0:
        parser.error("--size-mb must be greater than zero")

    extension = "opus" if args.format == "opus" else "mp3"
    output = (args.output.expanduser().resolve() if args.output else
              source.with_name(f"{source.stem}_compressed.{extension}"))
    if output == source:
        parser.error("Output path must differ from the input path")
    output.parent.mkdir(parents=True, exist_ok=True)

    target_bytes = int(args.size_mb * 1_000_000)
    try:
        seconds = duration_seconds(source)
        # Leave room for headers and metadata, then measure the actual output.
        min_bitrate = 8 if args.format == "mp3" else 6
        bitrate = min(64, max(min_bitrate, int(target_bytes * 8 * 0.94 / seconds / 1000)))
        while bitrate >= min_bitrate:
            encode(source, output, bitrate, args.format)
            size = output.stat().st_size
            if size <= target_bytes:
                print(f"Created: {output}")
                print(f"Size: {size / 1_000_000:.2f} MB (limit {args.size_mb:g} MB); "
                      f"bitrate: {bitrate} kbps; mono {args.format.upper()}")
                return 0
            bitrate = max(min_bitrate, int(bitrate * 0.85)) if bitrate > min_bitrate else min_bitrate - 1

        print(f"Could not fit the audio under {args.size_mb:g} MB at the minimum bitrate. "
              f"Smallest result: {output.stat().st_size / 1_000_000:.2f} MB.", file=sys.stderr)
        return 2
    except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
        print(f"Compression failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
