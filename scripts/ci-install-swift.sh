#!/usr/bin/env bash
# Both Linux jobs use the toolchain matching the pinned static SDK.
set -euo pipefail
case "$(uname -m)" in
  x86_64) suffix= ;;
  aarch64) suffix=-aarch64 ;;
  *) echo "unsupported runner architecture" >&2; exit 1 ;;
esac

# Only Ubuntu packages are needed. An unrelated third-party apt feed on
# hosted runners can fail the entire update even when Ubuntu is available.
apt_sources=(-o Dir::Etc::sourcelist=sources.list.d/ubuntu.sources -o Dir::Etc::sourceparts=-)
sudo apt-get "${apt_sources[@]}" update
sudo apt-get "${apt_sources[@]}" install -y binutils libcurl4-openssl-dev libedit2 libgcc-13-dev \
  libpython3-dev libstdc++-13-dev libxml2-dev libncurses-dev libz3-dev \
  pkg-config tzdata zlib1g-dev "$@"

url="https://download.swift.org/swift-6.2.3-release/ubuntu2404$suffix/swift-6.2.3-RELEASE"
curl --retry 3 -fsSL "$url/swift-6.2.3-RELEASE-ubuntu24.04$suffix.tar.gz" -o "$RUNNER_TEMP/swift.tar.gz"
sudo mkdir -p /opt/swift
sudo tar xzf "$RUNNER_TEMP/swift.tar.gz" -C /opt/swift --strip-components=1
echo "/opt/swift/usr/bin" >> "$GITHUB_PATH"
/opt/swift/usr/bin/swift --version
