#!/usr/bin/env bash
# Run as your normal SSH user: bash setup-linux.sh
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ ${1:-} == --help ]]; then
    echo 'Usage: bash setup-linux.sh [--use-installed]'
    echo 'Default: install Ubuntu/Debian build dependencies and build pinned Panda3D/Astron.'
    echo 'Reuse runtime: PYTHON=/path/to/python ASTRON=/path/to/astrond bash setup-linux.sh --use-installed'
    exit 0
fi
[[ $(uname -s) == Linux ]] || { echo 'Run this on the Linux server.' >&2; exit 1; }
[[ $EUID != 0 ]] || { echo 'Run as your normal SSH user, without sudo. Setup uses sudo when needed.' >&2; exit 1; }
[[ $# == 0 || ( $# == 1 && $1 == --use-installed ) ]] || { echo 'Unknown option; use --help.' >&2; exit 1; }
for shortcut in run stop; do
    home_shortcut="$HOME/$shortcut"
    if [[ -e $home_shortcut || -L $home_shortcut ]]; then
        if [[ ! -L $home_shortcut || $(readlink -f -- "$home_shortcut") != "$PWD/$shortcut" ]]; then
            echo "$home_shortcut already exists and is not this server's shortcut. Move it before setup." >&2
            exit 1
        fi
    fi
done
command -v systemctl >/dev/null || { echo 'This setup requires systemd.' >&2; exit 1; }
systemctl --user show-environment >/dev/null || { echo 'Log in through a normal SSH session with a systemd user session.' >&2; exit 1; }
service_state=$(systemctl --user show opentt.service --property=ActiveState --value)
if [[ $service_state != inactive && $service_state != failed ]]; then
    echo 'Stop the server with ./stop before running setup.' >&2
    exit 1
fi
mkdir -p .linux-server
exec 9>.linux-server/setup.lock
flock -n 9 || { echo 'Another setup is already running.' >&2; exit 1; }
trap 'echo "Setup failed. Fix the error above and rerun the same command; player data was not reset." >&2' ERR

if [[ ${1:-} != --use-installed ]]; then
    command -v apt-get >/dev/null || { echo 'Automatic builds support Ubuntu/Debian (apt). Use --use-installed elsewhere.' >&2; exit 1; }
    sudo apt-get update
    sudo apt-get install -y build-essential cmake git pkg-config patchelf python3-dev python3-venv \
        libyaml-cpp-dev libuv1-dev libboost-dev libode-dev libssl-dev zlib1g-dev \
        libpng-dev libjpeg-dev libtiff-dev libfreetype6-dev libeigen3-dev \
        libx11-dev libgl1-mesa-dev libxrandr-dev libxxf86dga-dev libxcursor-dev \
        libvorbis-dev libopenal-dev bison flex
    python3 -m venv .linux-server/venv
    PYTHON="$PWD/.linux-server/venv/bin/python"
    "$PYTHON" -m pip install --upgrade pip setuptools wheel
    jobs=${BUILD_JOBS:-2}
    [[ $jobs =~ ^[1-9][0-9]*$ ]] || { echo 'BUILD_JOBS must be a positive integer.' >&2; exit 1; }
    # Pin builds; rerunning setup never follows a moving upstream branch.
    panda_rev=06615744481946654610833679a0893589114504
    astron_rev=c1436f90c94d916778f35db419b1d1fe658e2366
    checkout_source() {
        local name=$1 url=$2 revision=$3
        local destination="$PWD/.linux-server/$name"
        if [[ ! -d $destination/.git ]]; then
            git clone --no-checkout "$url" "$destination"
            git -C "$destination" checkout --detach "$revision"
        fi
        [[ $(git -C "$destination" rev-parse HEAD) == "$revision" ]] || {
            echo "Unexpected revision in $destination; keeping it untouched." >&2; return 1;
        }
        local change
        while IFS= read -r change; do
            [[ -z $change ]] && continue
            # Astron's build regenerates these tracked Flex/Bison outputs in
            # its source tree. Preserve them, but reject every other edit.
            if [[ $name == astron ]]; then
                case $change in
                    ' M src/dclass/file/lexer.cpp'|\
                    ' M src/dclass/file/parser.cpp'|\
                    ' M src/dclass/file/parser.h') continue ;;
                esac
            fi
            echo "Modified source in $destination ($change); keeping it untouched." >&2
            return 1
        done < <(git -C "$destination" status --porcelain --untracked-files=no)
    }
    checkout_source panda3d https://github.com/open-toontown/panda3d.git "$panda_rev"
    if [[ ! -f .linux-server/panda-installed ]] || ! "$PYTHON" -c 'import panda3d.otp, panda3d.toontown, panda3d.ode' >/dev/null 2>&1; then
        (
            cd .linux-server/panda3d
            "$PYTHON" makepanda/makepanda.py --everything --wheel --threads="$jobs" \
                --no-egl --no-gles --no-gles2 --no-opencv
            shopt -s nullglob
            wheels=(panda3d*.whl)
            [[ ${#wheels[@]} == 1 ]] || { echo 'Expected one Panda3D wheel.' >&2; exit 1; }
            "$PYTHON" -m pip install --force-reinstall "${wheels[0]}"
        )
        "$PYTHON" -c 'import panda3d.otp, panda3d.toontown, panda3d.ode'
        printf '%s\n' "$panda_rev" > .linux-server/panda-installed
    fi
    checkout_source astron https://github.com/Astron/Astron.git "$astron_rev"
    cmake -S .linux-server/astron -B .linux-server/astron-build -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5
    cmake --build .linux-server/astron-build --parallel "$jobs"
    ASTRON="$PWD/.linux-server/astron-build/astrond"
else
    PYTHON=$(command -v "${PYTHON:-python3}")
    ASTRON=${ASTRON:-$PWD/astron/linux/astrond}
fi
"$PYTHON" -m pip install -r requirements.txt
"$PYTHON" linux/server_control.py install "$PYTHON" "$ASTRON"
sudo loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
chmod +x run stop
for shortcut in run stop; do
    if [[ ! -L $HOME/$shortcut ]]; then
        ln -s "$PWD/$shortcut" "$HOME/$shortcut"
    fi
done
echo 'Setup complete. From your login home directory: ./run, ./stop, ./run status, ./run logs'
echo 'Nothing has been started. The server will stay running after SSH logout once you start it.'
