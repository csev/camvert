# camvert

Convert legacy Camtasia for Mac projects into projects that can be opened and
edited in modern Camtasia.

Camtasia 3 can still open many older Mac projects, but newer versions no longer
support the legacy `.cmrec` recording format. Simply opening and saving a
project in an older version of Camtasia does not necessarily convert the
recordings inside it.

`camvert.py` converts the obsolete media and rewrites the corresponding source
references in the project. It does **not** attempt to upgrade the entire
Camtasia project format. Modern Camtasia performs that last step using its own
project converter.

The original project is never modified.

**Archive migration result:** All 16 projects in Dr. Chuck's Internet History,
Technology, and Security (IHTS) Camtasia archive successfully completed media
conversion and project preparation. The initial batch converted 14 projects;
the two remaining projects required support for a separate audio track and an
external recording reference.

## Requirements and tested environment

| Component | Requirement / tested version |
| --- | --- |
| Operating system | macOS; tested on macOS 26 Tahoe |
| Hardware | Apple Silicon M1; Intel Macs have not been tested |
| Python | Python 3.9 or later |
| FFmpeg and FFprobe | Tested with Homebrew FFmpeg 9.0.2 |
| FFmpeg decoders | TSCC2 (screen video) and `aac_at` (Apple AudioToolbox) |
| FFmpeg encoder | `libx264` (H.264 screen output) |
| Camtasia | Original project from Mac 3.1.7; final upgrade tested in 2026.0.5 |

The **Apple AudioToolbox AAC decoder (`aac_at`) is critical**. The ordinary
FFmpeg AAC decoder cannot decode the older 16 kHz AAC-LD audio used in the
tested recordings. A generic Linux or Windows FFmpeg installation is not
sufficient for this migration path.

The script uses only the Python standard library. No virtual environment,
pip packages, old Intel Mac, or legacy Camtasia installation is required.
Modern Camtasia is required for the final project upgrade and editing.

Use complete project packages on local storage with enough free space for a
temporary copy, converted media, and the final Camtasia upgrade. Standalone
packages are preferred; camvert also consolidates accessible external media
by default. Use `--no-allow-external` to reject external references.
Keep the original archives.

## Installation

Place `install.sh` next to `camvert.py` in the repository, then run:

```bash
bash install.sh
```

The installer is invoked with Bash, so it does not need executable permissions.

The installer checks the macOS environment, uses Homebrew to install missing
Python or FFmpeg dependencies, verifies the required FFmpeg decoders and
encoder, and installs the Python script as `~/.local/bin/camvert`.
It uses no sudo and installs no Python packages.

Homebrew is needed only if dependencies are missing. If you do not already have
it, follow the instructions at <https://brew.sh/>. The installer does not
download or execute the Homebrew installer on your behalf.

Run a read-only environment check with:

```bash
bash install.sh --check
```

If you already have a different copy of the command installed, the installer
will not overwrite it unless you explicitly run:

```bash
bash install.sh --force
```

The command install location can be overridden using `CAMVERT_BIN_DIR`.

### PATH and manual setup

Make sure the Homebrew and user-local executable directories are available in
your shell. On an Apple Silicon Mac with default Homebrew installation:

```bash
eval "$(/opt/homebrew/bin/brew shellenv)"
export PATH="$HOME/.local/bin:$PATH"
```

On an Intel Mac with a default Homebrew installation, use
`/usr/local/bin/brew` instead. Add the appropriate lines to your shell's startup
file if you want them to persist.

Alternatively, install dependencies manually and run the script directly
without installing the `camvert` command:

```bash
brew install python ffmpeg
python3 --version
ffmpeg -version
ffprobe -version
ffmpeg -hide_banner -decoders 2>/dev/null | grep -E 'aac_at|tscc2'
ffmpeg -hide_banner -encoders 2>/dev/null | grep libx264
python3 camvert.py --version
```

If a codec check fails, confirm which FFmpeg is being used with
`command -v ffmpeg`. Use a macOS build that includes the required decoders
and encoder.

## Usage

If you ran the installer, you can use `camvert` in place of
`python3 camvert.py` in the examples below.

Start with a standalone Camtasia 3 project package (`.cmproj`) that contains its
source media. Run a dry run to check the recording layout and source references:

```bash
python3 camvert.py --dry-run CC-03-DNS.cmproj
```

Convert the project:

```bash
python3 camvert.py CC-03-DNS.cmproj
```

This creates a new project alongside the original:

```text
CC-03-DNS.cmproj
CC-03-DNS-upgraded.cmproj
```

Open the upgraded package in modern Camtasia:

```bash
open CC-03-DNS-upgraded.cmproj
```

If Finder opens the wrong installed version, use **Open With** to select modern
Camtasia. When Camtasia offers to convert the older project, click **Convert**.
Camtasia may create another project with a name beginning with `Converted`.
That is the final upgraded project.

Check the converted timeline, screen and camera layout, transitions, annotations,
and audio synchronization before archiving or replacing any existing files.

### Specify the output location

An optional second argument is the output project path. Its parent directory
must already exist:

```bash
mkdir -p ../cam-modern

python3 camvert.py CC-03-DNS.cmproj \
    ../cam-modern/CC-03-DNS.cmproj
```

The converter refuses to overwrite an existing project or write an output
inside the input package.

### Projects with external media

Some older Camtasia projects reference recordings or other media in another
project package rather than containing their own copies.

Version 0.2 introduced external media consolidation using `--allow-external`.
Starting with version 0.3, this is enabled by default, including when running
the batch conversion script.

Preview the operation and inspect the reported external paths:

```bash
python3 camvert.py --dry-run BB-04-Mosaic-99.cmproj
```

Then convert the project normally:

```bash
python3 camvert.py BB-04-Mosaic-99.cmproj
```

Referenced external CMREC recordings are converted directly from their original
location. Other referenced external media files are copied into the output
package with relative source paths. The converter checks that all resulting
source references resolve to files inside the new package before publishing it.

The original project and external media are not modified. All referenced media
must still be accessible at their recorded paths, including absolute paths.
The converter does not locate missing media or repair paths after an archive
has been moved.

Convert only trusted projects, since external consolidation permits reading
and copying files outside the original package. To require standalone input
and reject all external references, use:

```bash
python3 camvert.py --no-allow-external BB-04-Mosaic-99.cmproj
```

The original `--allow-external` flag remains accepted for compatibility, but
is no longer necessary.

### Convert a directory of projects

Use the included `camvert-folder.sh` batch command. From the directory
containing your original `cam3` folder, run:

```bash
bash ~/dev/camvert/camvert-folder.sh cam3
```

Adjust the repository path as needed. You can also pass an absolute path,
including a folder on a removable drive:

```bash
bash ~/dev/camvert/camvert-folder.sh "/Volumes/ARCHIVE/cam3"
```

The script creates a sibling folder named `cam3-converted`, keeping the
original project filenames. It uses `camvert.py` in the same repository
as the batch script, or the installed `camvert` command on PATH.

The batch command:

- Processes `.cmproj` directories immediately inside the source folder.
- Leaves original projects unchanged.
- Skips intermediate or previously generated projects whose names end in
  `-upgraded.cmproj` or `-Modern.cmproj`, or begin with `Converted `.
- Skips outputs that already exist, so the batch can be rerun.
- Continues after individual conversion failures.
- Reports converted, skipped and failed counts, and exits nonzero if any
  conversion failed.

An existing output is skipped, not revalidated. Inspect the batch summary
and review any failed projects before proceeding.

External media is consolidated automatically in version 0.3. If an individual
project fails, review its error and retry it directly. For example, from the
directory containing the `cam3` and `cam3-converted` folders:

```bash
python3 ~/dev/camvert/camvert.py \
    cam3/BB-04-Mosaic-99.cmproj \
    cam3-converted/BB-04-Mosaic-99.cmproj
```

### Final migration and archiving

The recommended three-folder workflow is:

```text
cam3/              Original Camtasia 3 archives
cam3-converted/    Intermediate packages created by camvert-folder.sh
cam26/             Final standalone projects saved by Camtasia 2026
```

1. Run the batch command to create the `cam3-converted` sibling.
2. Open each intermediate project in Camtasia 2026 and accept the conversion
   prompt.
3. Save As a standalone project into your separate `cam26` folder,
   preferably on your internal drive or other permanent storage.
4. Verify the timeline, audio synchronization, and all referenced media.
5. Retain the original archives and final modern projects. Discard
   intermediates only after confirming that the final projects work without
   them.

A removable SSD makes a useful conversion workspace: place the originals
and intermediate packages on the SSD, then Save As to a permanent
`cam26` folder on another volume. Close Camtasia, eject the SSD, and
reopen the final project. Successful playback with the SSD disconnected
is a practical check that there are no accidental dependencies on the
intermediate files.

Camtasia may use hard links to share media when saving projects on the same
volume. As a result, a single `du -s *` command can make later packages
appear much smaller than expected. On macOS, use `du -slh *.cmproj` to count
hard-linked files in each package, or measure each package separately.
Hard links cannot cross filesystems, which is another useful reason to
save the final standalone archive on a different volume.

Optionally inspect final media references with `jq` (not required by camvert):

```bash
cd cam26/CC-03-DNS.cmproj
jq -r '.sourceBin[].src' project.tscproj
```

For a standalone project, the media paths should resolve inside the project
package. Check that the files exist, and verify actual playback with the
conversion drive disconnected before deleting intermediate copies.

## How it works

A Camtasia project on macOS is a directory package. A typical legacy project
contains an editable timeline in JSON format and one or more legacy recording
directories:

```text
Example.cmproj/
    project.tscproj
    recordings/
        <recording-id>/
            Recording.cmrec/
                screen.mov
                camera.mov
                audiotrack0.mov     (optional separate audio)
                project.xml
                cursorlocation.dat
                cursorImageData.dat
                ...
    media/
        ...
```

A legacy recording may have separate tracks for the screen, camera, camera
audio, and an additional independent audio source.
Camtasia's timeline references media using numeric source IDs and track numbers.

The converter:

1. Reads the legacy JSON project and discovers supported CMREC sources.
2. Copies the original project into a temporary output package, excluding the
   obsolete recordings being converted.
3. Converts the screen recording to H.264.
4. Copies the camera video without re-encoding and converts its audio to PCM.
5. Remuxes supported separate 32-bit floating-point PCM audio into a WAV file
   without re-encoding.
6. Adds the replacement media to the copied package and remaps the source IDs
   and track numbers in its JSON timeline.
7. Preserves the original project schema version and timeline timing values.
8. Consolidates referenced external media by default, verifies that
   all output source references stay within the package, and publishes the new
   package after conversion and validation succeed.

Modern Camtasia then upgrades the original timeline schema to its current
format. This avoids the need to reverse-engineer years of project-format
changes.

### Screen recording: TSCC2

Older screen recordings may use the TechSmith TSCC2 codec. FFmpeg can decode it,
but unchanged screen frames may be represented by tiny packets that do not
produce a new decoded image. A straightforward conversion can therefore
produce a shorter recording if the screen remains unchanged at the end.

For example, a recording with an original duration of 477.6 seconds initially
converted to only 470.4 seconds at a constant frame rate. We verified that its
remaining packets represented the unchanged final screen image.

The converter uses a constant 30 fps output, clones the last frame as necessary,
and limits the output to the original source-track duration. This preserves
timeline synchronization without stretching the recording.

The screen is encoded as H.264 using CRF 16 and a compatible YUV 4:2:0 pixel
format. This is a high-quality lossy conversion, not a bit-for-bit copy.

### Camera and audio: Motion JPEG and AAC-LD

The tested camera recordings contain Motion JPEG video and legacy 16 kHz
AAC Low Delay audio. FFmpeg's native AAC decoder rejects this sampling-rate
configuration, but Apple's AudioToolbox decoder (`aac_at`) handles it.

For example:

```bash
ffmpeg -c:a aac_at -i camera.mov \
    -map 0:v:0 -map 0:a:0 \
    -c:v copy -c:a pcm_s16le camera-modern.mov
```

This preserves the camera's compressed video and decodes the audio to
uncompressed PCM without further lossy audio encoding.

### Additional independent audio track

Some legacy CMREC recordings also contain `audiotrack0.mov`, commonly a
separate system-audio recording. Version 0.2 supports the observed four-track
layout `[0, 0, 2, 2]` (two video and two audio tracks).

In the Bletchley project, the legacy source track mapping is:

| Original track | Contents | Replacement media | New track |
| --- | --- | --- | ---: |
| 0 | Screen video | `screen-modern.mp4` | 0 |
| 1 | Camera video | `camera-modern.mov` | 0 |
| 2 | Separate stereo audio, 44.1 kHz, 32-bit float | `system-audio.wav` | 0 |
| 3 | Camera audio, 44.1 kHz, mono | `camera-modern.mov` | 1 |

The extra audio is uncompressed `pcm_f32le` and can be copied into a WAV
container without any additional audio encoding:

```bash
ffmpeg -i audiotrack0.mov -map 0:a:0 -c:a copy system-audio.wav
```

The converter uses the 32-bit source-track metadata to identify the additional
PCM audio and validates the output codec, duration, sample rate and channel
count. The independently editable audio references and their timing are
preserved rather than mixing the two audio sources together. Ambiguous
four-track layouts and other extra audio codecs are rejected.

### Why not export to Windows first?

Camtasia 3's Windows project export explicitly warns that CMREC recordings
are unsupported and will be omitted from the ZIP file. The project metadata
itself is not the main obstacle; the obsolete recording media is.

## Tested projects: 16 out of 16

The converter was developed using actual Camtasia 3.1.7 projects from the
Internet History, Technology, and Security (IHTS) course, including recordings
from 2013.

On December 29, 2026, the entire 16-project IHTS archive successfully completed
conversion and output package validation on an Apple Silicon M1 Mac.

| Conversion stage | Projects converted |
| --- | ---: |
| Initial v0.1 batch | 14 of 16 |
| v0.2 edge cases | 2 of 2 |
| Total | **16 of 16** |

Two initial projects were opened in Camtasia 2026.0.5 with their editable
layouts and timelines intact:

| Project | Original screen recording | Timeline references remapped | Result |
| --- | ---: | ---: | --- |
| CC-03-DNS | 7:57.6 | 3 | Opened with separate screen and camera clips, audio, original layout and trimmed duration |
| BB-03-Smarr-Jobs | 42:01.2 | 35 | Opened with a nearly 49-minute edited timeline, cuts, callouts and inserted video clips |

Version 0.2 resolved the two remaining edge cases. Both successfully
converted their actual media, remapped their JSON timeline references, and
passed output package validation:

| Project | Edge case | Timeline references remapped | Result |
| --- | --- | ---: | --- |
| BB-01-Bletchley-TTY33 | Four-track CMREC with separate 32-bit PCM audio | 20 | Converted screen, camera, microphone, and separate audio; original screen duration preserved exactly |
| BB-04-Mosaic-99 | External CMREC reference to another project | 20 | Converted and consolidated the referenced recording into its own output package |

Version 0.3 changes the default to consolidate external media, so the batch
command no longer requires a separate retry with `--allow-external` for that
edge case.

The 16-of-16 result refers to successful camvert media conversion and package
validation. Each final project should still be opened, reviewed and saved as
a standalone project in modern Camtasia; not every timeline effect or audio
and video segment has been independently playback-verified.

## Limitations

This is an experimental archival migration utility (version 0.3).

- It currently accepts legacy JSON project schema version `0.5` as used by
  Camtasia 3.1.7.
- Supported legacy track layouts are `[0]`, `[0, 0, 2]`, and
  `[0, 0, 2, 2]` when exactly one audio track has 32-bit metadata and
  `audiotrack0.mov` contains `pcm_f32le` audio. Other recording layouts
  and extra audio codecs are rejected.
- External media is consolidated by default for trusted projects. Use
  `--no-allow-external` to reject references outside the source package.
  External references must resolve to an accessible file or recording.
- Editable cursor movement, clicks, and cursor appearance metadata are not
  converted. Screen-specific cursor parameters are removed when converting the
  screen clip to an ordinary video clip. Specialized effects may not survive.
- Timeline references, transforms, existing timing values and unaffected media
  are preserved in the JSON. Visual and audio behavior still needs to be
  checked in modern Camtasia.
- The camera and audio may have small differences in end duration because the
  original project describes tracks at a different time resolution. The
  converter rejects materially short replacement tracks.
- There is no support for legacy Windows `.camproj` or `.camrec` files, nor
  does the tool generate proprietary TREC recordings.
- The macOS AudioToolbox decoder is required for the tested legacy audio.
  Linux and Windows have not been tested.

The original project is the authoritative archival copy. Keep it even after
the converted project opens successfully.

## Troubleshooting

- **Unsupported project version or track layout:** Retain the original package.
  A new recording layout may need to be investigated and supported.
- **Missing media:** Make sure the original contains all referenced media or
  that the external paths are still accessible.
- **Media outside the standalone project:** If using `--no-allow-external`,
  remove that option only when the external references are expected and trusted.
  Use a dry run to inspect the paths.
- **Ambiguous additional audio track:** Do not guess or mix audio tracks.
  Inspect the CMREC `project.xml`, `project.tscproj`, and audio codec
  information to identify the layout.
- **Missing AAC decoder:** Use an FFmpeg build with `aac_at` support.
- **FFmpeg reports queued buffers:** This warning was observed during both
  successful test conversions. Check the final duration validation and exit
  status rather than assuming the warning is fatal.
- **The converted project opens but looks wrong:** Compare it with the original
  in legacy Camtasia or with a known-good rendered video. Pay particular
  attention to cursor-dependent effects and annotations.

## Project philosophy

Preserve the original. Convert only what is obsolete. Let Camtasia upgrade its
own project format.

The goal is not merely to recover a rendered video, but to recover the work
that went into editing it.

---

`camvert` is an independent utility and is not affiliated with TechSmith.
