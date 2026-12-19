#!/usr/bin/env bash
# Builds dist/nova-macro_<version>_all.deb from this source tree.
set -euo pipefail
umask 022
cd "$(dirname "$0")/.."
VERSION=$(python3 -c "import re;print(re.search(r'__version__ = \"(.+)\"', open('nova/__init__.py').read()).group(1))")
PKG=build/nova-macro_${VERSION}_all
rm -rf build && mkdir -p "$PKG/DEBIAN" dist
install -d "$PKG/usr/lib/nova-macro" "$PKG/usr/bin" "$PKG/usr/share/applications" \
           "$PKG/usr/share/icons/hicolor/scalable/apps" "$PKG/usr/share/doc/nova-macro" "$PKG/usr/lib/udev/rules.d"
rsync -a --chmod=D755,F644 --exclude '__pycache__' --exclude '*.pyc' nova "$PKG/usr/lib/nova-macro/"
cat > "$PKG/usr/bin/nova-macro" <<'SH'
#!/bin/sh
cd /usr/lib/nova-macro && exec /usr/bin/python3 -m nova "$@"
SH
chmod 755 "$PKG/usr/bin/nova-macro"
install -m 644 packaging/io.github.novamacro.Nova.desktop "$PKG/usr/share/applications/"
install -m 644 packaging/io.github.novamacro.Nova.svg "$PKG/usr/share/icons/hicolor/scalable/apps/"
install -m 644 packaging/60-nova-macro-uinput.rules "$PKG/usr/lib/udev/rules.d/"
install -m 644 README.md "$PKG/usr/share/doc/nova-macro/README.md"
cat > "$PKG/usr/share/doc/nova-macro/copyright" <<'TXT'
Nova Macro by TheYoungOven - https://github.com/TheYoungOven/nova-macro
GPL-3.0 with an attribution term under section 7(b) (see NOTICE below).
Includes path files, patterns, images and logic ported from Natro Macro
(https://github.com/NatroTeam/NatroMacro), Copyright Natro Team, GPL-3.0.
On Debian systems the full text of the GNU General Public License version 3
can be found in /usr/share/common-licenses/GPL-3. Natro's license file is also
shipped at /usr/lib/nova-macro/nova/data/natro/LICENSE.md

TXT
cat NOTICE >> "$PKG/usr/share/doc/nova-macro/copyright"
printf "nova-macro (%s) unstable; urgency=low\n\n  * Release %s.\n\n -- Nova Macro <nova-macro@users.noreply.github.com>  %s\n" "$VERSION" "$VERSION" "$(date -R)" | gzip -9n > "$PKG/usr/share/doc/nova-macro/changelog.gz"
SIZE=$(du -sk "$PKG/usr" | cut -f1)
cat > "$PKG/DEBIAN/control" <<CTL
Package: nova-macro
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: all
Installed-Size: ${SIZE}
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.5), gir1.2-gstreamer-1.0, gstreamer1.0-pipewire, gstreamer1.0-plugins-base, python3-numpy, python3-opencv, python3-evdev, tesseract-ocr, tesseract-ocr-eng, xdg-desktop-portal, flatpak
Maintainer: Nova Macro <nova-macro@users.noreply.github.com>
Homepage: https://github.com/NatroTeam/NatroMacro
Description: Linux macro for Roblox Bee Swarm Simulator (runs with Sober)
 Nova Macro gathers honey, does bug runs, collects dispensers, manages
 planters and hunts the Vicious Bee, with Discord Rich Presence and its own
 AI token pickup and smart navigation. Built on Natro Macro's paths and
 patterns. Works on Wayland (screen-share portal + uinput).
CTL
cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules || true
    udevadm trigger --subsystem-match=misc --sysname-match=uinput || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
U="${SUDO_USER:-}"
if [ -n "$U" ] && [ "$U" != "root" ] && ! id -nG "$U" | grep -qw input; then
    usermod -aG input "$U" || true
    echo "Nova Macro: added $U to the 'input' group (for the F1/F2/F3 hotkeys). Log out and back in once."
fi
exit 0
POST
chmod 755 "$PKG/DEBIAN/postinst"
dpkg-deb --root-owner-group --build "$PKG" "dist/nova-macro_${VERSION}_all.deb"
echo "built dist/nova-macro_${VERSION}_all.deb"
