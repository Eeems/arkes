# syntax=docker/dockerfile:1.4
# x-name=Atomic
# x-depends=graphical
# x-templates=nvidia
ARG HASH

FROM arkes:graphical

RUN <<EOT
  set -e
  /usr/lib/system/package_layer \
    adw-gtk-theme \
    awww \
    bluez-utils \
    bootvine \
    brightnessctl \
    cups \
    cups-pdf \
    dex \
    flatpak-xdg-utils \
    fuzzel \
    fwupd \
    fprintd \
    gamescope \
    ghostty \
    gnome-disk-utility \
    gnome-keyring \
    gnome-power-manager \
    gnome-software \
    greetd-tuigreet \
    hypridle \
    hyprlock \
    libnotify \
    nautilus \
    networkmanager-dmenu \
    niri \
    nm-connection-editor \
    noto-fonts-cjk \
    noto-fonts-emoji \
    nwg-clipman \
    pipewire-audio \
    pipewire-pulse \
    polkit-gnome \
    power-profiles-daemon \
    python-numpy \
    swaync \
    system-config-printer \
    ttf-dejavu-nerd \
    ttf-roboto-mono-nerd \
    waybar \
    xdg-desktop-portal-gnome \
    xwayland-satellite \
    wtype \
    gnome-control-center \
    --aur \
    python-imageio-ffmpeg \
    python-screeninfo \
    waypaper \
    syshud \
    overskride \
    distroshelf \
    pwvucontrol \
    wego \
    prelockd \
    --rm \
    distroshelf-debug \
    pwvucontrol-debug \
    overskride-debug \
    syshud-debug \
    wego-debug
  echo "[system] Removing gnome/plasma sessions"
  rm \
    /usr/share/wayland-sessions/gnome.desktop \
    /usr/share/wayland-sessions/plasma.desktop \
    /usr/bin/gnome-session \
    /usr/bin/startplasma-wayland
  rm -r \
    /usr/share/plasma/wallpapers \
    /usr/share/plasma/plasmoids \
    /usr/share/plasma/avatars
 EOT

RUN <<EOT
  set -e
  echo "[system] Symlinking awww -> swww"
  ln -s /usr/bin/awww /usr/bin/swww
  ln -s /usr/bin/awww-daemon /usr/bin/swww-daemon
EOT

RUN <<EOT
  set -e
  curl -L https://github.com/Eeems/niricfg/releases/download/0.0.3/niricfg.tar.gz -o /tmp/niricfg.tar.gz
  echo "d95f43152b68b4edc46c3b8c5fc0ac4c17f4a6b4e287d44cb37d897ca431929b  /tmp/niricfg.tar.gz" | sha256sum -c
  mkdir -p /opt/niricfg
  tar xf /tmp/niricfg.tar.gz -C /opt/niricfg
  rm /tmp/niricfg.tar.gz
  chmod +x /opt/niricfg/niricfg
  echo "[Desktop Entry]" > /usr/share/applications/niricfg.desktop
  echo "Name=Display Settings" >> /usr/share/applications/niricfg.desktop
  echo "Exec=/opt/niricfg/niricfg" >> /usr/share/applications/niricfg.desktop
  echo "Terminal=false" >> /usr/share/applications/niricfg.desktop
  echo "Type=Application" >> /usr/share/applications/niricfg.desktop
  echo "Categories=System;Settings;HardwareSettings;GTK;" >> /usr/share/applications/niricfg.desktop
EOT

RUN systemctl enable \
  greetd.service \
  udisks2.service \
  cups.socket

COPY overlay/atomic /

RUN systemctl enable \
  dconf.service \
  prelockd.service