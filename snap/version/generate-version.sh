#!/bin/sh
set -eu

project_file="${1:?Usage: generate-version.sh path/to/pyproject.toml}"
base_version="$(awk '
  /^\[project\][[:space:]]*$/ { in_project = 1; next }
  /^\[/ { in_project = 0 }
  in_project && /^[[:space:]]*version[[:space:]]*=/ {
    sub(/^[^"]*"/, "")
    sub(/".*$/, "")
    print
    exit
  }
' "$project_file")"

if [ -z "$base_version" ]; then
  printf '%s\n' "Could not read the project version from $project_file" >&2
  exit 1
fi

timestamp="$(date -u +%Y%m%d%H%M%S)"
random_suffix="$(od -An -N3 -tx1 /dev/urandom | tr -d '[:space:]')"
version="${base_version}+${timestamp}.${random_suffix}"

if [ "${#version}" -gt 32 ]; then
  printf '%s\n' "Generated Snap version exceeds Snapcraft's 32-character limit: $version" >&2
  exit 1
fi

printf '%s\n' "$version"
