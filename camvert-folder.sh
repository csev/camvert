#!/usr/bin/env bash
# Batch convert Camtasia projects into a sibling directory.
# Usage: bash camvert-folder.sh /path/to/cam3
set -uo pipefail

if [ "$#" -ne 1 ] || [ ! -d "$1" ]; then
    echo "Usage: bash camvert-folder.sh /path/to/cam3" >&2
    exit 2
fi

source_dir="$(cd "$1" && pwd -P)" || exit 1
[ "$source_dir" != "/" ] || { echo "Refusing to convert root directory." >&2; exit 2; }
target_dir="${source_dir}-converted"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1

# Prefer the converter in the same repository; otherwise use the installed command.
if [ -f "$script_dir/camvert.py" ]; then
    converter=(python3 "$script_dir/camvert.py")
elif command -v camvert >/dev/null 2>&1; then
    converter=(camvert)
else
    echo "Cannot find camvert.py or the installed camvert command." >&2
    exit 1
fi

if [ -L "$target_dir" ]; then
    echo "Refusing to write through a symlink: $target_dir" >&2
    exit 1
fi
mkdir -p "$target_dir" || exit 1

shopt -s nullglob
converted=0
skipped=0
failed=0

for project in "$source_dir"/*.cmproj; do
    [ -d "$project" ] || continue
    name="${project##*/}"
    case "$name" in
        *-upgraded.cmproj|*-Modern.cmproj|Converted\ *)
            echo "SKIP (previous conversion): $name"
            skipped=$((skipped + 1))
            continue ;;
    esac
    output="$target_dir/$name"
    if [ -e "$output" ] || [ -L "$output" ]; then
        echo "SKIP (output exists): $name"
        skipped=$((skipped + 1))
        continue
    fi

    printf '\n== %s ==\n' "$name"
    if "${converter[@]}" "$project" "$output"; then
        converted=$((converted + 1))
    else
        echo "FAILED: $name" >&2
        failed=$((failed + 1))
    fi
done

printf '\nOutput: %s\nConverted: %s | Skipped: %s | Failed: %s\n' \
    "$target_dir" "$converted" "$skipped" "$failed"

# Leave source and existing output packages untouched.
[ "$failed" -eq 0 ]
