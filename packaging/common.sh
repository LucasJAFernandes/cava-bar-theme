# shellcheck shell=bash
# Shared by the build scripts, which source it from the root of the project.
# shellcheck disable=SC2034  # used by the scripts

PACKAGE="cava-bar-theme"
VERSION="${VERSION:-1.0.0}"
OUTPUT_DIR="${OUTPUT_DIR:-dist}"
# Files that install.sh needs (also listed in PKGBUILD and cava-bar-theme.spec)
PAYLOAD=(bin lib config gnome-extension templates README.md LICENSE install.sh)

require() { # require COMMAND HINT
  command -v "$1" >/dev/null 2>&1 || {
    echo "Error: $1 is required to build the package. $2" >&2
    exit 1
  }
}

make_build_dir() { # sets BUILD_DIR, removed on exit
  BUILD_DIR="$(mktemp -d)"
  trap 'rm -rf -- "${BUILD_DIR:?}"' EXIT
}

copy_payload() { # copy_payload DESTINATION
  mkdir -p "$1"
  tar --exclude='__pycache__' -cf - "${PAYLOAD[@]}" | tar -xf - -C "$1"
}
