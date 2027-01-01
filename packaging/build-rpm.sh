#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
source packaging/common.sh
require rpmbuild "Debian/Ubuntu/Pop!_OS: sudo apt install rpm. Fedora: sudo dnf install rpm-build."
make_build_dir
export VERSION OUTPUT_DIR

./packaging/build-tarball.sh
mkdir -p "$BUILD_DIR"/{BUILD,BUILDROOT,RPMS,SOURCES,SRPMS}
cp "$OUTPUT_DIR/${PACKAGE}-${VERSION}.tar.gz" "$BUILD_DIR/SOURCES/"

rpmbuild -ba packaging/cava-bar-theme.spec \
  --define "_topdir $BUILD_DIR" \
  --define "_sourcedir $BUILD_DIR/SOURCES" \
  --define "_rpmdir $BUILD_DIR/RPMS" \
  --define "_srcrpmdir $BUILD_DIR/SRPMS" \
  --define "package_version $VERSION" >/dev/null

mkdir -p "$OUTPUT_DIR"
find "$BUILD_DIR/RPMS" -type f -name '*.rpm' -exec cp {} "$OUTPUT_DIR/" \;
echo "Built RPM package(s) in $OUTPUT_DIR"
