#!/usr/bin/env bash
set -euo pipefail

# Some mirrors cache HTTP indexes across a release refresh. Use HTTPS for
# Ubuntu sources without modifying the runner's configuration or trust store.
apt_sources=$(mktemp -d)
trap 'rm -rf "$apt_sources"' EXIT
chmod 755 "$apt_sources"
mkdir "$apt_sources/sources.list.d"
: > "$apt_sources/sources.list"

use_https() {
    sed -E 's@http://([[:alnum:].-]*archive\.ubuntu\.com|security\.ubuntu\.com)/ubuntu@https://\1/ubuntu@g' "$1"
}

if [[ -f /etc/apt/sources.list ]]; then
    use_https /etc/apt/sources.list > "$apt_sources/sources.list"
fi
for source in /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do
    [[ -f "$source" ]] || continue
    use_https "$source" > "$apt_sources/sources.list.d/${source##*/}"
done

elevate=()
if [[ "$EUID" != 0 ]]; then
    elevate=(sudo)
fi
"${elevate[@]}" apt-get \
    -o "Dir::Etc::SourceList=$apt_sources/sources.list" \
    -o "Dir::Etc::SourceParts=$apt_sources/sources.list.d" \
    -o Acquire::Retries=3 update
