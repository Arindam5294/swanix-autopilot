#!/usr/bin/env bash
# Official Blender 4.3.2 (x64 Linux, includes OIDN) for the opt-in Motion Human workflow + OpenGL libs for previews.
set -euo pipefail
if [ ! -x ~/blender/blender ]; then
  mkdir -p ~/blender; F=blender-4.3.2-linux-x64.tar.xz; SHA=4da1c956673c0485e63054e563ee69198cc8f80d8157dd7592dffc8a6a5592e6
  for M in https://download.blender.org/release https://mirrors.ocf.berkeley.edu/blender/release \
           https://ftp.halifax.rwth-aachen.de/blender/release https://ftp.nluug.nl/pub/graphics/blender/release; do
    curl -sSfL -A "Mozilla/5.0 (motionstudio CI)" --retry 2 -o /tmp/$F "$M/Blender4.3/$F" \
      && echo "$SHA  /tmp/$F" | sha256sum -c - && break
    echo "::warning::mirror $M failed"; rm -f /tmp/$F
  done
  tar xJf /tmp/$F -C ~/blender --strip-components=1 && rm /tmp/$F
fi
[ -n "${GITHUB_ENV:-}" ] && echo "MS_BLENDER=$HOME/blender/blender" >> "$GITHUB_ENV"
sudo apt-get update -qq
sudo apt-get install -y -qq ffmpeg xvfb libgl1 libegl1 libegl-mesa0 libgl1-mesa-dri libopengl0 libxkbcommon0 libsm6 libxi6 libxxf86vm1 libxfixes3 libxrender1
python3 -m pip install -q pillow
~/blender/blender --version | head -1
