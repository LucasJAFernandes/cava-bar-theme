#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
source packaging/common.sh

ARCHIVE="$OUTPUT_DIR/${PACKAGE}-${VERSION}.tar.gz"

mkdir -p "$OUTPUT_DIR"
tar --exclude='__pycache__' \
    --transform="s,^,${PACKAGE}-${VERSION}/," \
    -czf "$ARCHIVE" "${PAYLOAD[@]}" packaging tests
echo "Built $ARCHIVE"
