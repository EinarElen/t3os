# shellcheck shell=bash disable=SC2034
# Fedora 45 packages installed on first boot.
base_packages=(git gh git-lfs curl wget2-wget jq ripgrep fd-find tmux btop gcc gcc-c++ make
  tar gzip bzip2 xz zstd zip which procps-ng psmisc rsync patch openssl git-delta just tokei cloc pnpm
  python3 python3-pip python-unversioned-command unzip bc file util-linux bind-utils time
  xorg-x11-server-Xvfb xorg-x11-xauth hyperfine ImageMagick sqlite golang avahi
  iw python3-pillow ffmpeg-free tig nodejs nodejs-npm dnf5-plugin-automatic pciutils)
screen_packages=(tigervnc-x11-server tigervnc-server-common tigervnc openbox lxpanel feh
  xterm xdotool xrdb xprop xwininfo xrandr xdpyinfo xset xmodmap setxkbmap xkbcomp
  dbus-x11 at-spi2-core python3-pyatspi google-noto-sans-fonts google-noto-sans-mono-fonts
  google-noto-color-emoji-fonts liberation-fonts-all dejavu-sans-fonts dejavu-sans-mono-fonts
  mesa-demos vulkan-tools mesa-dri-drivers mesa-vulkan-drivers gtk3 nss alsa-lib
  libXcomposite libXdamage libXrandr libXfixes libxkbcommon libXScrnSaver cups-libs)
electron_packages=(libsecret-devel pkgconf-pkg-config)
rust_packages=(cargo rust)
