# AudioUtils

AudioUtils is a Python command-line toolkit for working with audio files.

It currently provides two utilities:

- **`audiocon`** – converts video files into MP3 audio files.
- **`mp3`** – inspects and updates MP3 metadata and extracts embedded artwork.

## Installation

AudioUtils requires Python 3.9 or newer.

Install the project using [pipx](https://pipx.pypa.io/):

```bash
pipx install --editable .
```

This makes the `audiocon` and `mp3` commands available globally.

For development, install the project into a virtual environment:

```bash
python -m pip install --editable .
```

## Audiocon – Video to MP3

Convert video files into MP3 format while retaining the original video files.

```bash
# Convert a specific file
audiocon -i "video.mp4"

# Convert files matching a glob pattern
audiocon -i "*.mp4"

# Search for filenames using accent-insensitive matching
audiocon -i "video name" -r

# Search in a specific directory
audiocon -i "video name" -r -s "/path/to/videos"

# Replace an existing conversion and stored original
audiocon -i "video.mp4" --overwrite
```

By default, converted files and their original videos are stored under:

```text
~/AudioUtils/audiocon/<video name>/
```

A custom parent directory can be specified with `-d`.

## MP3 – Metadata Management

The `mp3` utility can inspect and update MP3 metadata.

By default, MP3 files are read from:

```text
~/AudioUtils/mp3_input/
```

### Inspect metadata

```bash
# Display basic metadata
mp3 -i "song.mp3"

# Display all meaningful metadata
mp3 -i "song.mp3" --details all

# Find multiple files using a glob pattern
mp3 -i "*.mp3" --glob

# Output metadata as JSON
mp3 -i "*.mp3" --glob --format json
```

When multiple files match, metadata inspection processes all of them. Metadata updates require selecting a single file.

### Update metadata

```bash
mp3 -i "song.mp3" --action update \
    --title "Song Title" \
    --artist "Artist" \
    --album "Album" \
    --year 2026 \
    --genre "Rock"
```

The utility displays the proposed changes and asks for confirmation.

Use `--yes` to skip confirmation:

```bash
mp3 -i "song.mp3" --action update --album "New Album" --yes
```

### Extract embedded artwork

```bash
# Extract artwork from one MP3
mp3 -i "song.mp3" --extract-artwork

# Extract artwork from all matching MP3 files
mp3 -i "*.mp3" --glob --extract-artwork
```

Extracted images are saved alongside their MP3 files. When a file contains multiple artwork images, numbered filenames are used.

Existing files are never overwritten. During batch extraction:

- Files without embedded artwork are skipped.
- Extraction continues even if an individual file fails.
- A summary reports successful, skipped, and failed files.
- The command exits with status 1 if any extraction fails.

## Application data

AudioUtils stores its application data in the user's home directory:

```text
~/AudioUtils/
├── audiocon/
│   └── <video name>/
│       ├── <original video>
│       └── <video name>.mp3
└── mp3_input/
    └── <MP3 files>
```

The storage location is independent of the project installation directory.
