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

## Requirements

- macOS (tested on an Apple Silicon M1 Mac running macOS 26 Tahoe)
- Python 3.9 or later
- FFmpeg and FFprobe, with the `libx264` encoder and Apple's AudioToolbox AAC
  decoder (`aac_at`)
- Modern Camtasia for the final upgrade and editing (tested with Camtasia
  2026.0.5)

No old Intel Mac or legacy Camtasia installation is needed to run the converter.

Install FFmpeg with Homebrew if necessary:

```bash
brew install ffmpeg
```

Check that the Apple AudioToolbox decoder is available:

```bash
ffmpeg -decoders 2>/dev/null | grep aac_at
```

If the decoder is missing, use a macOS FFmpeg build that includes AudioToolbox.

The script uses only the Python standard library. There are no additional
Python packages to install.

## Usage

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

### Convert a directory of projects

From a directory containing the original projects:

```bash
mkdir -p ../cam-modern

for p in *.cmproj; do
    case "$p" in
        *-upgraded.cmproj|Converted\ *) continue ;;
    esac
    python3 ~/dev/camvert/camvert.py "$p" "../cam-modern/$p" ||
        echo "FAILED: $p" >&2
done
```

Adjust the path to the script for your installation. This keeps the original
archive and converted projects in separate directories. Conversion errors are
reported, and the loop continues with the next project.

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
                project.xml
                cursorlocation.dat
                cursorImageData.dat
                ...
    media/
        ...
```

A legacy recording may have separate tracks for the screen, camera and audio.
Camtasia's timeline references media using numeric source IDs and track numbers.

The converter:

1. Reads the legacy JSON project and discovers supported CMREC sources.
2. Copies the original project into a temporary output package, excluding the
   obsolete recordings being converted.
3. Converts the screen recording to H.264.
4. Copies the camera video without re-encoding and converts its audio to PCM.
5. Adds the replacement media to the copied package and remaps the source IDs
   and track numbers in its JSON timeline.
6. Preserves the original project schema version and timeline timing values.
7. Publishes the new project package after conversion and validation succeed.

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

### Why not export to Windows first?

Camtasia 3's Windows project export explicitly warns that CMREC recordings
are unsupported and will be omitted from the ZIP file. The project metadata
itself is not the main obstacle; the obsolete recording media is.

## Tested projects

The initial version was developed using actual Camtasia 3.1.7 projects containing
recordings from 2013. Both projects opened successfully in Camtasia 2026.0.5
after conversion.

| Project | Original screen recording | Timeline references remapped | Result |
| --- | ---: | ---: | --- |
| CC-03-DNS | 7:57.6 | 3 | Opened with separate screen and camera clips, audio, original layout and trimmed duration |
| BB-03-Smarr-Jobs | 42:01.2 | 35 | Opened with a nearly 49-minute edited timeline, cuts, callouts and inserted video clips |

These are successful migration examples, not a guarantee that every Camtasia
project or effect will behave identically.

## Limitations

This is an experimental archival migration utility (version 0.1).

- It currently accepts legacy JSON project schema version `0.5` as used by
  Camtasia 3.1.7.
- It supports the observed CMREC layouts: a screen track, or a screen track
  followed by camera video and camera audio. Other recording layouts may be
  rejected.
- Input projects must be standalone packages with their media present. External
  media references are rejected.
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
- **Missing media:** Make sure the original is a complete standalone package.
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
