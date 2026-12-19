"""Inspect, extract, and update MP3 metadata."""

from argparse import ArgumentParser
import glob
import json
import mimetypes
import sys
from pathlib import Path
from typing import Optional

from mutagen import MutagenError
from mutagen.id3 import APIC, COMM, TCOM, TALB, TCON, TDRC, TIT2, TPE1, TPE2, TPOS, TRCK
from mutagen.mp3 import MP3

from src.config import MP3_INPUT_DIR


INPUT_DIR = MP3_INPUT_DIR
INPUT_DIR.mkdir(parents=True, exist_ok=True)

BASIC_FIELDS = {
    "title": "TIT2",
    "artist": "TPE1",
    "album": "TALB",
    "album_artist": "TPE2",
    "year": "TDRC",
    "genre": "TCON",
    "track": "TRCK",
    "disc": "TPOS",
    "composer": "TCOM",
}

UPDATE_FRAMES = {
    "title": TIT2,
    "artist": TPE1,
    "album": TALB,
    "album_artist": TPE2,
    "year": TDRC,
    "genre": TCON,
    "track": TRCK,
    "disc": TPOS,
    "composer": TCOM,
}


def frame_text(frame) -> Optional[str]:
    """Return a readable value from an ID3 text or URL frame."""
    if frame is None:
        return None

    value = getattr(frame, "text", None)
    if value is not None:
        return "; ".join(str(item) for item in value)

    value = getattr(frame, "url", None)
    if value is not None:
        return str(value)

    return str(frame)


def frame_display_text(frame) -> Optional[str]:
    """Include descriptions and language where ID3 frames provide them."""
    value = frame_text(frame)
    if value is None:
        return None

    description = getattr(frame, "desc", None)
    language = getattr(frame, "lang", None)

    labels = []
    if description:
        labels.append(f"description: {description}")
    if language:
        labels.append(f"language: {language}")

    if labels:
        return f"[{', '.join(labels)}] {value}"

    return value


def get_mp3_metadata(file_path: Path, details: str = "basic") -> dict:
    """Read basic or extended metadata and technical properties."""
    audio = MP3(file_path)
    tags = audio.tags

    metadata = {
        name: frame_text(tags.get(frame_id)) if tags else None
        for name, frame_id in BASIC_FIELDS.items()
    }

    metadata["duration"] = audio.info.length
    metadata["bitrate"] = audio.info.bitrate
    metadata["sample_rate"] = audio.info.sample_rate
    metadata["channels"] = audio.info.channels

    if details == "all":
        frames = {}
        artwork = []

        if tags:
            for frame in tags.values():
                frame_id = frame.FrameID

                if isinstance(frame, APIC):
                    artwork.append({
                        "mime_type": frame.mime,
                        "description": frame.desc,
                        "picture_type": frame.type,
                        "size_bytes": len(frame.data),
                    })
                    continue

                # Include meaningful text, URL, comment and lyric frames.
                if (
                    frame_id.startswith(("T", "W"))
                    or isinstance(frame, (COMM,))
                    or frame_id == "USLT"
                ):
                    value = frame_display_text(frame)
                    frames.setdefault(frame_id, []).append(value)

        metadata["id3_version"] = tags.version if tags else None
        metadata["frames"] = frames
        metadata["artwork"] = artwork

    return metadata


def format_duration(seconds: float) -> str:
    """Format duration as minutes and seconds."""
    total_seconds = int(seconds)
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes}:{seconds:02d}"


def display_metadata(file_path: Path, details: str) -> dict:
    """Print metadata for one file and return its structured representation."""
    metadata = get_mp3_metadata(file_path, details)

    print(f"\n{'=' * 60}")
    print(file_path.name)
    print("=" * 60)

    if details == "basic":
        for key in BASIC_FIELDS:
            value = metadata[key]
            if value is not None:
                print(f"{key.replace(chr(95), chr(32)).title():<15} {value}")
    else:
        print("ID3 metadata:")
        for frame_id, values in metadata["frames"].items():
            for value in values:
                print(f"  {frame_id:<8} {value}")

        if metadata["artwork"]:
            print("\nEmbedded artwork:")
            for index, artwork in enumerate(metadata["artwork"], start=1):
                print(f"  Image {index}:")
                print(f"    MIME type: {artwork['mime_type']}")
                print(f"    Description: {artwork['description'] or '(none)'}")
                print(f"    Picture type: {artwork['picture_type']}")
                print(f"    Size: {artwork['size_bytes']} bytes")
        else:
            print("\nEmbedded artwork: None")

    print("\nAudio properties:")
    print(f"  Duration:    {format_duration(metadata['duration'])}")
    print(f"  Bitrate:     {metadata['bitrate'] // 1000} kbps")
    print(f"  Sample rate: {metadata['sample_rate']} Hz")
    print(f"  Channels:    {metadata['channels']}")

    return metadata


def find_input_files(input_value: str, use_glob: bool) -> list[Path]:
    """Find MP3 files by exact filename or glob pattern."""
    if use_glob:
        pattern = Path(input_value).expanduser()

        if not pattern.is_absolute():
            pattern = INPUT_DIR / pattern

        matches = glob.glob(str(pattern))
    else:
        candidate = Path(input_value).expanduser()

        if not candidate.is_absolute():
            candidate = INPUT_DIR / candidate

        matches = [str(candidate)]

    files = sorted(
        {
            Path(match).resolve()
            for match in matches
            if Path(match).is_file()
            and Path(match).suffix.casefold() == ".mp3"
        },
        key=lambda path: path.name.casefold(),
    )

    return files


def select_file(files: list[Path]) -> Path:
    """Select exactly one file from the search results."""
    if len(files) == 1:
        print(f"Selected: {files[0].name}")
        return files[0]

    print(f"\nFound {len(files)} matching MP3 files:\n")

    for index, file_path in enumerate(files, start=1):
        print(f"[{index}] {file_path.name}")

    while True:
        try:
            selection = input(f"\nSelect a file (1-{len(files)}): ").strip()
            index = int(selection)

            if 1 <= index <= len(files):
                return files[index - 1]

        except ValueError:
            pass

        print("Invalid selection. Please enter one of the listed numbers.")


def update_mp3_metadata(file_path: Path, changes: dict) -> None:
    """Update only the explicitly supplied metadata fields."""
    audio = MP3(file_path)

    if audio.tags is None:
        audio.add_tags()

    for field, value in changes.items():
        frame_class = UPDATE_FRAMES[field]
        frame_id = frame_class.__name__

        audio.tags.delall(frame_id)
        audio.tags.add(frame_class(encoding=3, text=[value]))

    audio.save()


def update_action(files: list[Path], args) -> None:
    """Select one file, preview changes, and update its metadata."""
    changes = {
        field: getattr(args, argument)
        for field, argument in {
            "title": "title",
            "artist": "artist",
            "album": "album",
            "album_artist": "album_artist",
            "year": "year",
            "genre": "genre",
            "track": "track",
            "disc": "disc",
            "composer": "composer",
        }.items()
        if getattr(args, argument) is not None
    }

    if not changes:
        raise ValueError("Provide at least one metadata field to update.")

    for field, value in changes.items():
        if not value.strip():
            raise ValueError(f"The {field} value cannot be empty.")

    file_path = select_file(files)
    current_metadata = get_mp3_metadata(file_path)

    print("\nProposed metadata changes:")
    for field, new_value in changes.items():
        old_value = current_metadata.get(field)
        old_value = old_value if old_value is not None else "(not set)"
        print(f"  {field.title()}: {old_value} -> {new_value}")

    if not args.yes:
        confirmation = input("\nApply these changes? [y/N]: ").strip().casefold()

        if confirmation not in {"y", "yes"}:
            print("Update cancelled.")
            return

    update_mp3_metadata(file_path, changes)
    print(f"\nSuccessfully updated: {file_path.name}")


def extract_artwork(file_path: Path) -> list[Path]:
    """Extract embedded artwork images without overwriting existing files."""
    audio = MP3(file_path)
    tags = audio.tags

    if not tags:
        raise ValueError(f"No embedded artwork found in {file_path.name}")

    artwork_frames = [
        frame for frame in tags.values()
        if isinstance(frame, APIC)
    ]

    if not artwork_frames:
        raise ValueError(f"No embedded artwork found in {file_path.name}")

    output_paths = []

    for index, frame in enumerate(artwork_frames, start=1):
        extension = mimetypes.guess_extension(frame.mime) or ".img"

        if extension == ".jpe":
            extension = ".jpg"

        suffix = "" if len(artwork_frames) == 1 else f"-{index}"
        output_path = file_path.with_name(
            f"{file_path.stem}.cover{suffix}{extension}"
        )
        output_paths.append(output_path)

    conflicts = [path for path in output_paths if path.exists()]

    if conflicts:
        paths = "\n".join(str(path) for path in conflicts)
        raise FileExistsError(
            f"Artwork destination already exists:\n{paths}"
        )

    for frame, output_path in zip(artwork_frames, output_paths):
        output_path.write_bytes(frame.data)

    return output_paths


def main() -> None:
    parser = ArgumentParser(description="Inspect and update MP3 metadata")

    parser.add_argument(
        "-i", "--input",
        required=True,
        help="MP3 filename or glob pattern",
    )
    parser.add_argument(
        "-a", "--action",
        choices=["info", "update"],
        default="info",
        help="Action to perform (default: info)",
    )
    parser.add_argument(
        "-r", "--regex", "--glob",
        action="store_true",
        help="Treat input as a glob pattern",
    )
    parser.add_argument(
        "--details",
        choices=["basic", "all"],
        default="basic",
        help="Metadata detail level (default: basic)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format for metadata inspection",
    )
    parser.add_argument(
        "--extract-artwork",
        action="store_true",
        help="Extract embedded artwork instead of displaying metadata",
    )
    parser.add_argument("--title")
    parser.add_argument("--artist")
    parser.add_argument("--album")
    parser.add_argument("--album-artist")
    parser.add_argument("--year")
    parser.add_argument("--genre")
    parser.add_argument("--track")
    parser.add_argument("--disc")
    parser.add_argument("--composer")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation when updating metadata",
    )

    args = parser.parse_args()

    try:
        files = find_input_files(args.input, args.regex)

        if not files:
            parser.error(f"No MP3 files matched the input: {args.input}")

        if args.action == "update":
            if args.extract_artwork or args.format != "text":
                parser.error("--extract-artwork and --format are only for info.")

            update_action(files, args)
            return

        if args.yes or any(
            getattr(args, field) is not None
            for field in UPDATE_FRAMES
        ):
            parser.error("Metadata update arguments require --action update.")

        if args.extract_artwork:
            extracted = 0
            skipped = 0
            failed = 0

            for file_path in files:
                try:
                    output_paths = extract_artwork(file_path)

                    for output_path in output_paths:
                        print(f"Extracted artwork: {output_path}")

                    extracted += 1

                except ValueError as exc:
                    print(f"Skipped: {file_path.name} ({exc})")
                    skipped += 1

                except (OSError, MutagenError) as exc:
                    print(
                        f"Failed: {file_path.name} ({exc})",
                        file=sys.stderr,
                    )
                    failed += 1

            print("\nArtwork extraction summary:")
            print(f"  Successfully processed: {extracted}")
            print(f"  Skipped (no artwork):   {skipped}")
            print(f"  Failed:                 {failed}")

            if failed:
                raise SystemExit(1)

            return

        if args.format == "json":
            results = [
                {
                    "file": str(file_path),
                    "metadata": get_mp3_metadata(file_path, args.details),
                }
                for file_path in files
            ]
            print(json.dumps(results, indent=2, ensure_ascii=False))
        else:
            for file_path in files:
                display_metadata(file_path, args.details)

    except (KeyboardInterrupt, EOFError):
        parser.exit(130, "\nCancelled.\n")
    except (OSError, ValueError, MutagenError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
