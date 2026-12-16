#!/usr/bin/env bash
set -euo pipefail

echo 'ttf-mscorefonts-installer msttcorefonts/accepted-mscorefonts-eula select true' | sudo debconf-set-selections
bash "$(dirname "$0")/ci-apt-update.sh" -y "$@" ttf-mscorefonts-installer
sudo fc-cache
fc-match Arial
