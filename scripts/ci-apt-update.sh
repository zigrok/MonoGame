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
apt_options=(
    -o "Dir::Etc::SourceList=$apt_sources/sources.list"
    -o "Dir::Etc::SourceParts=$apt_sources/sources.list.d"
    -o Acquire::Retries=3
    -o Acquire::http::No-Cache=true
    -o Acquire::https::No-Cache=true
)

if ! "${elevate[@]}" apt-get "${apt_options[@]}" update; then
    snapshot=$(date -u -d yesterday +%Y%m%dT000000Z)
    printf 'Ubuntu index refresh failed; retrying with signed snapshot %s.\n' "$snapshot" >&2
    find "$apt_sources" -type f -exec sed -Ei \
        "s@https://([[:alnum:].-]*archive\.ubuntu\.com|security\.ubuntu\.com)/ubuntu@https://snapshot.ubuntu.com/ubuntu/$snapshot@g" {} +
    "${elevate[@]}" apt-get "${apt_options[@]}" update
fi

if (( $# > 0 )); then
    "${elevate[@]}" apt-get "${apt_options[@]}" install "$@"
fi
