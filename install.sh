#!/usr/bin/env bash
# Run with: bash install.sh
# Install camvert's macOS dependencies and a user-local command.
set -euo pipefail

usage() {
    echo "Usage: bash install.sh [--check] [--force]"
    echo "  --check  Check the environment without installing anything."
    echo "  --force  Replace an existing regular camvert command."
    echo "  CAMVERT_BIN_DIR overrides the install directory (default: ~/.local/bin)."
}
die() { echo "ERROR: $*" >&2; exit 1; }

check_only=0
force=0
for arg in "$@"; do
    case "$arg" in
        --check) check_only=1 ;;
        --force) force=1 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done

[ "$(uname -s)" = Darwin ] || die "camvert requires macOS and Apple AudioToolbox."
[ "$(id -u)" != 0 ] || die "Run this installer as your normal user, not with sudo."

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source_file="$script_dir/camvert.py"
[ -f "$source_file" ] || die "Place install.sh next to camvert.py in the repository."

echo "macOS: $(sw_vers -productVersion)"
echo "Architecture: $(uname -m)"

# Find Homebrew even when its bin directory has not been added to PATH yet.
brew_bin="$(command -v brew || true)"
if [ -z "$brew_bin" ]; then
    if [ "$(uname -m)" = arm64 ] && [ -x /opt/homebrew/bin/brew ]; then
        brew_bin=/opt/homebrew/bin/brew
    elif [ -x /usr/local/bin/brew ]; then
        brew_bin=/usr/local/bin/brew
    elif [ -x /opt/homebrew/bin/brew ]; then
        brew_bin=/opt/homebrew/bin/brew
    fi
fi
if [ -n "$brew_bin" ]; then
    brew_prefix="$("$brew_bin" --prefix)"
    export PATH="$brew_prefix/bin:$brew_prefix/sbin:$PATH"
fi

have_python() {
    command -v python3 >/dev/null 2>&1 &&
        python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'
}
have_ffmpeg() {
    command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1
}
brew_install() {
    [ "$check_only" = 0 ] || die "Missing or incompatible dependency: $1"
    [ -n "$brew_bin" ] || die "Install Homebrew from https://brew.sh and rerun, or install $1 yourself."
    "$brew_bin" install "$1"
}

if ! have_python; then
    brew_install python
fi
have_python || die "Python 3.9 or later is required and must be on PATH."

if ! have_ffmpeg; then
    brew_install ffmpeg
fi
have_ffmpeg || die "FFmpeg and FFprobe must both be on PATH."

# A normal AAC decoder is not enough: the legacy 16 kHz AAC-LD audio requires
# the Apple AudioToolbox decoder. Capture output rather than piping to grep -q
# so that pipefail cannot mistake an early grep exit for an FFmpeg failure.
decoders="$(ffmpeg -hide_banner -decoders 2>&1)"
encoders="$(ffmpeg -hide_banner -encoders 2>&1)"
if ! grep -Eq '[[:space:]]aac_at[[:space:]]' <<< "$decoders"; then
    die "FFmpeg lacks aac_at (Apple AudioToolbox). Use a macOS build with AudioToolbox, such as Homebrew's ffmpeg, and check PATH."
fi
if ! grep -Eq '[[:space:]]libx264[[:space:]]' <<< "$encoders"; then
    die "FFmpeg lacks the libx264 H.264 encoder. Install a compatible build and check PATH."
fi
if ! grep -Eq '[[:space:]]tscc2[[:space:]]' <<< "$decoders"; then
    die "FFmpeg lacks the TSCC2 screen-recording decoder."
fi

echo "Python: $(command -v python3) ($(python3 --version))"
ffmpeg_info="$(ffmpeg -version)"
echo "FFmpeg: $(command -v ffmpeg) (${ffmpeg_info%%$'\n'*})"
ffprobe_info="$(ffprobe -version)"
echo "FFprobe: $(command -v ffprobe) (${ffprobe_info%%$'\n'*})"
echo "Verified decoders: aac_at, tscc2"
echo "Verified encoder: libx264"
python3 "$source_file" --version

if [ "$check_only" = 1 ]; then
    echo "Environment check passed. Nothing installed."
    exit 0
fi

bin_dir="${CAMVERT_BIN_DIR:-$HOME/.local/bin}"
mkdir -p "$bin_dir"
target="$bin_dir/camvert"
if [ -L "$target" ]; then
    die "Refusing to replace a symbolic link: $target"
fi
if [ -e "$target" ]; then
    [ -f "$target" ] || die "Not a regular file: $target"
    if cmp -s "$source_file" "$target"; then
        chmod +x "$target"
        echo "Already installed: $target"
    elif [ "$force" = 1 ]; then
        install -m 755 "$source_file" "$target"
        echo "Updated: $target"
    else
        die "$target already exists with different contents. Use --force to replace it."
    fi
else
    install -m 755 "$source_file" "$target"
    echo "Installed: $target"
fi

echo ""
echo "Make sure the Python and FFmpeg paths reported above are available in your shell."
case ":$PATH:" in
    *":$bin_dir:"*) ;;
    *) echo "Add the command directory to PATH in your shell, e.g.:"
       printf '  export PATH="%s:$PATH"\n' "$bin_dir" ;;
esac
echo "Try: camvert --dry-run Example.cmproj"
echo "You can also run python3 camvert.py directly from the repository."
