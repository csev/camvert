#!/usr/bin/env python3
"""Experimental Camtasia Mac 3 (.cmproj) media migration, v0.1.

Requires Python 3, ffmpeg/ffprobe and Apple's aac_at decoder for legacy audio.
Keeps the original timeline schema; open the resulting copy in newer Camtasia.
Supported input: schema 0.5; CMREC directory with screen.mov and optionally
camera.mov (video + audio), in the track order found in CC-03-DNS.
No cursor data conversion. Never changes the source project.
"""
import argparse
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction

VERSION = "0.1"


def run(args, capture=False):
    args = [str(a) for a in args]
    return subprocess.run(args, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams",
                           "-show_format", "-of", "json", path], capture=True))


def seconds(track):
    return Fraction(track["range"][1], 1) / Fraction(str(track["editRate"]))


def stream_duration(stream):
    if stream.get("duration_ts") is not None and stream.get("time_base"):
        return Fraction(int(stream["duration_ts"])) * Fraction(stream["time_base"])
    return Fraction(str(stream["duration"]))


def nodes(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from nodes(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from nodes(value)


def contained(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Media is outside the standalone project: {name}")
    return path


def make_plan(project, root):
    if project.get("version") != "0.5":
        raise ValueError("Only original Camtasia schema 0.5 has been tested.")
    ids = [n["id"] for n in nodes(project) if type(n.get("id")) is int]
    next_id = max(ids, default=0) + 1
    plans = []
    for source in project["sourceBin"]:
        path = contained(root, source["src"])
        if not path.exists():
            raise ValueError(f"Referenced media does not exist: {path}")
        if path.suffix.lower() != ".cmrec":
            continue
        tracks = source["sourceTracks"]
        types = [t["type"] for t in tracks]
        if types not in ([0], [0, 0, 2]):
            raise ValueError(f"Unsupported track layout {types}: {path}")
        if any(t["range"][0] != 0 for t in tracks):
            raise ValueError(f"Nonzero source range start: {path}")
        if not (path / "screen.mov").is_file():
            raise ValueError(f"Missing screen.mov: {path}")
        if len(tracks) == 3 and not (path / "camera.mov").is_file():
            raise ValueError(f"Missing camera.mov: {path}")
        # Preserve original IDs for screens; allocate a collision-free ID for camera.
        camera_id = next_id if len(tracks) == 3 else None
        if camera_id is not None:
            next_id += 1
        folder = f"./media/cmupgrade-{source['id']}"
        screen = f"{folder}/screen-modern.mp4"
        camera = f"{folder}/camera-modern.mov"
        if contained(root, folder).exists():
            raise ValueError(f"Output media folder already exists: {folder}")
        plans.append(dict(old=source, path=path, camera_id=camera_id,
                          screen=screen, camera=camera))
    return plans


def rewrite(project, plans):
    """Modify legacy JSON only; leave all timeline time units unchanged."""
    by_id = {p["old"]["id"]: p for p in plans}
    old_bin = project["sourceBin"]
    mapping = {}
    result = []
    for source in old_bin:
        sid = source["id"]
        if sid not in by_id:
            result.append(source)
            continue
        p = by_id[sid]
        original_tracks = source["sourceTracks"]
        screen = copy.deepcopy(source)
        screen["src"] = p["screen"]
        screen["sourceTracks"] = [copy.deepcopy(original_tracks[0])]
        screen["sourceTracks"][0]["metaData"] = ""
        result.append(screen)
        mapping[(sid, 0)] = (sid, 0)
        if p["camera_id"] is not None:
            cid = p["camera_id"]
            camera = copy.deepcopy(source)
            camera["id"] = cid
            camera["src"] = p["camera"]
            camera["rect"] = [0, 0, *original_tracks[1]["trackRect"][2:]]
            camera["sourceTracks"] = copy.deepcopy(original_tracks[1:])
            for track in camera["sourceTracks"]:
                track["metaData"] = ""
            camera["sourceTracks"][1]["bitDepth"] = 16
            result.append(camera)
            mapping[(sid, 1)] = (cid, 0)
            mapping[(sid, 2)] = (cid, 1)
    # Check references before changing anything. Unknown reference types fail closed.
    refs = []
    for node in nodes(project["timeline"]):
        sid = node.get("src")
        if type(sid) is not int or sid not in by_id:
            continue
        key = (sid, node.get("trackNumber"))
        kind = node.get("_type")
        if key not in mapping or kind not in ("VMFile", "ScreenVMFile", "AMFile"):
            raise ValueError(f"Unsupported timeline reference: {kind} {key}")
        expected = "AMFile" if key[1] == 2 else "video"
        if (kind == "AMFile") != (expected == "AMFile"):
            raise ValueError(f"Unexpected track type: {kind} {key}")
        if kind == "ScreenVMFile" and key[1] != 0:
            raise ValueError(f"Unexpected screen track: {key}")
        refs.append((node, mapping[key]))
    for node, (sid, track) in refs:
        node["src"] = sid
        node["trackNumber"] = track
        if node["_type"] == "ScreenVMFile":
            node["_type"] = "VMFile"
            params = node.get("parameters", {})
            for key in list(params):
                if key.lower().startswith("cursor"):
                    del params[key]
            if node.get("effects"):
                print("WARNING: screen clip has effects; verify them in Camtasia.",
                      file=sys.stderr)
        elif node["_type"] == "AMFile":
            node.setdefault("attributes", {})["bitDepth"] = 16
    project["sourceBin"] = result
    return len(refs)


def duration_check(stream, expected, label, exact=False):
    observed = stream_duration(stream)
    tolerance = Fraction(1, 30)
    if observed < expected - tolerance or (exact and observed != expected):
        raise ValueError(f"{label}: duration {float(observed):.6f}s, "
                         f"expected {float(expected):.6f}s")
    print(f"  {label}: {float(observed):.6f}s (legacy {float(expected):.6f}s)")


def convert(p, stage):
    tracks = p["old"]["sourceTracks"]
    screen_in = p["path"] / "screen.mov"
    screen_out = stage / p["screen"]
    screen_out.parent.mkdir(parents=True, exist_ok=False)
    source_stream = probe(screen_in)["streams"][0]
    duration = seconds(tracks[0])
    duration_check(source_stream, duration, "Original screen")
    frames = duration * 30
    if frames.denominator != 1:
        raise ValueError("Screen duration is not aligned to 30 fps.")
    run(["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "warning", "-n",
         "-i", screen_in, "-map", "0:v:0",
         "-vf", "fps=30,tpad=stop_mode=clone:stop=-1",
         "-frames:v", str(frames.numerator), "-c:v", "libx264",
         "-crf", "16", "-pix_fmt", "yuv420p", screen_out])
    data = probe(screen_out)["streams"][0]
    duration_check(data, duration, "Converted screen", exact=True)
    if (data.get("width"), data.get("height")) != tuple(tracks[0]["trackRect"][2:]):
        raise ValueError("Screen resolution changed.")
    if p["camera_id"] is None:
        return
    camera_out = stage / p["camera"]
    run(["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "warning", "-n",
         "-c:a", "aac_at", "-i", p["path"] / "camera.mov", "-map", "0:v:0",
         "-map", "0:a:0", "-c:v", "copy", "-c:a", "pcm_s16le", camera_out])
    streams = probe(camera_out)["streams"]
    if [s["codec_type"] for s in streams] != ["video", "audio"]:
        raise ValueError("Converted camera has unexpected stream layout.")
    duration_check(streams[0], seconds(tracks[1]), "Converted camera")
    duration_check(streams[1], seconds(tracks[2]), "Converted audio")
    if (streams[0].get("width"), streams[0].get("height")) != tuple(tracks[1]["trackRect"][2:]):
        raise ValueError("Camera resolution changed.")
    if (int(streams[1]["sample_rate"]) != tracks[2]["sampleRate"]
            or streams[1]["channels"] != tracks[2]["numChannels"]):
        raise ValueError("Audio channel count or sample rate changed.")


def upgrade(root, output, dry=False):
    if not root.is_dir() or root.suffix.lower() != ".cmproj":
        raise ValueError("Input must be a standalone .cmproj directory.")
    if output.suffix.lower() != ".cmproj":
        raise ValueError("Output must end in .cmproj.")
    if output.exists() or output.is_symlink() or output.is_relative_to(root):
        raise ValueError(f"Refusing to overwrite or write inside input: {output}")
    project = json.loads((root / "project.tscproj").read_text(encoding="utf-8"))
    plans = make_plan(project, root)
    if not plans:
        raise ValueError("No legacy CMREC recordings found.")
    refs = rewrite(project, plans)
    for p in plans:
        print(f"Recording {p['old']['id']}: {p['path'].name}")
        print(f"  screen -> {p['screen']}")
        if p["camera_id"] is not None:
            print(f"  camera/audio -> {p['camera']} (source {p['camera_id']})")
    print(f"{len(plans)} recording(s), {refs} timeline reference(s) to migrate.")
    print("WARNING: editable cursor data will not be carried over.")
    if dry:
        print("Dry run only; no files written.")
        return
    for cmd in ("ffmpeg", "ffprobe"):
        if shutil.which(cmd) is None:
            raise ValueError(f"{cmd} not found on PATH.")
    if any(p["camera_id"] is not None for p in plans):
        if "aac_at" not in run(["ffmpeg", "-hide_banner", "-decoders"], capture=True):
            raise ValueError("FFmpeg must include Apple's aac_at decoder.")
    skip = {p["path"] for p in plans}
    # Omit converted recordings and stale autosave, leaving other assets untouched.
    def ignore(directory, names):
        base = Path(directory)
        return [n for n in names if (base / n).resolve() in skip
                or (base == root and n == "~project.tscproj")]
    with tempfile.TemporaryDirectory(prefix=".cmupgrade-", dir=output.parent) as td:
        stage = Path(td) / "project.cmproj"
        shutil.copytree(root, stage, ignore=ignore)
        for p in plans:
            convert(p, stage)
        (stage / "project.tscproj").write_text(
            json.dumps(project, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if output.exists() or output.is_symlink():
            raise ValueError(f"Output appeared during conversion: {output}")
        stage.rename(output)
    print(f"Created: {output}")
    print("Open the new package in modern Camtasia and choose Convert.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args()
    root = args.project.expanduser().resolve()
    output = (args.output.expanduser().absolute() if args.output else
              root.with_name(root.stem + "-upgraded.cmproj"))
    # Resolve parent, but don't resolve the final component (could be a symlink).
    output = output.parent.resolve() / output.name
    try:
        upgrade(root, output, args.dry_run)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
