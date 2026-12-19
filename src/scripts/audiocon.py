from argparse import ArgumentParser
import filecmp
import glob
from pathlib import Path
import shutil
import subprocess
import unicodedata

from imageio_ffmpeg import get_ffmpeg_exe
from moviepy import VideoFileClip

from ..config import AUDIOCON_DIR


def normalize_for_search(value: str) -> str:
    """Remove accents, punctuation, and case differences for filename searches."""
    value = unicodedata.normalize("NFKD", value)
    return "".join(
        character.lower()
        for character in value
        if not unicodedata.combining(character) and character.isalnum()
    )


def convert_durationless_file(input_path: Path, output_path: Path) -> None:
    """Extract audio with FFmpeg when MoviePy cannot determine the duration."""
    command = [
        get_ffmpeg_exe(),
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-c:a",
        "libmp3lame",
        "-q:a",
        "2",
        str(output_path),
    ]

    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"FFmpeg could not convert {input_path}") from exc


def find_input_files(input_value: str, search: bool, search_directory: Path) -> list[Path]:
    """Resolve an input path, glob pattern, or accent-insensitive search query."""
    if search:
        search_pattern = normalize_for_search(input_value)

        if not search_pattern:
            raise ValueError("The search query must contain at least one letter or digit.")

        if not search_directory.is_dir():
            raise ValueError(f"Search directory does not exist: {search_directory}")

        return sorted(
            (
                path.resolve()
                for path in search_directory.iterdir()
                if path.is_file()
                and search_pattern in normalize_for_search(path.stem)
            ),
            key=lambda path: path.name.casefold(),
        )

    matches = glob.glob(input_value, recursive=True)

    return sorted(
        (Path(match).resolve() for match in matches if Path(match).is_file()),
        key=lambda path: str(path).casefold(),
    )


def prepare_original(
    input_path: Path,
    destination_path: Path,
    overwrite: bool,
) -> None:
    """Copy the original video without silently replacing another file."""
    if input_path == destination_path.resolve():
        return

    if destination_path.exists():
        if filecmp.cmp(input_path, destination_path, shallow=False):
            return

        if not overwrite:
            raise FileExistsError(
                f"A different original file already exists: {destination_path}"
            )

    temporary_path = destination_path.with_name(
        f"{destination_path.name}.tmp"
    )

    try:
        shutil.copy2(input_path, temporary_path)
        temporary_path.replace(destination_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def convert_file(input_path: Path, storage_root: Path, overwrite: bool) -> None:
    """Copy a video and convert its audio inside its dedicated directory."""
    output_directory = storage_root / input_path.stem
    original_path = output_directory / input_path.name
    output_path = output_directory / f"{input_path.stem}.mp3"
    temporary_path = output_directory / f"{input_path.stem}.tmp.mp3"

    if output_path.exists() and not overwrite:
        print(f"Skipping {input_path.name}: MP3 already exists.")
        return

    output_directory.mkdir(parents=True, exist_ok=True)

    prepare_original(input_path, original_path, overwrite)

    print(f"Converting {input_path.name}...")

    try:
        try:
            with VideoFileClip(str(original_path)) as video:
                if video.audio is None:
                    raise ValueError(f"Input file has no audio track: {input_path}")

                video.audio.write_audiofile(str(temporary_path), logger=None)

        except OSError as exc:
            if "Duration: N/A" not in str(exc):
                raise

            print("Duration is unavailable; falling back to direct FFmpeg conversion...")
            convert_durationless_file(original_path, temporary_path)

        temporary_path.replace(output_path)

    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"Done: {output_path} ({size_mb:.2f} MB)")


def main() -> None:
    parser = ArgumentParser(description="Convert video files to MP3")

    parser.add_argument(
        "-i", "--input",
        required=True,
        help="Input file path, glob pattern, or filename search query",
    )
    parser.add_argument(
        "-r", "--regex", "--search",
        action="store_true",
        help="Search filenames using accent-insensitive substring matching",
    )
    parser.add_argument(
        "-s", "--search-directory",
        type=Path,
        default=Path.cwd(),
        help="Directory to search (default: current working directory)",
    )
    parser.add_argument(
        "-d", "--directory",
        type=Path,
        help="Parent directory for AudioUtils storage (default: ~/AudioUtils)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing MP3 conversions and stored original videos",
    )

    args = parser.parse_args()

    try:
        input_files = find_input_files(
            args.input,
            args.regex,
            args.search_directory.expanduser().resolve(),
        )

        if not input_files:
            parser.error(f"No files matched the input: {args.input}")

        # Prevent two input files with identical stems from sharing a destination.
        stems = [path.stem.casefold() for path in input_files]
        if len(stems) != len(set(stems)):
            parser.error(
                "Multiple input files have the same filename stem. "
                "Process them separately to avoid destination conflicts."
            )

        if args.regex:
            print("Matched input files:")
            for path in input_files:
                print(f"  - {path.name}")

            input("Press Enter to continue or Ctrl+C to cancel...")

        storage_root = (
            args.directory.expanduser().resolve() / "AudioUtils" / "audiocon"
            if args.directory is not None
            else AUDIOCON_DIR
        )

        for input_path in input_files:
            try:
                convert_file(input_path, storage_root, args.overwrite)
            except (OSError, RuntimeError, ValueError) as exc:
                print(f"Error processing {input_path.name}: {exc}")

    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
