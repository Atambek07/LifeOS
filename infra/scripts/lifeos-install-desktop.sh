#!/usr/bin/env bash
# Install the LifeOS launcher, settings app, desktop icon and login autostart.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
AUTOSTART="$HOME/.config/autostart"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"

mkdir -p "$APPS" "$ICONS" "$AUTOSTART" "$DESKTOP_DIR"
chmod +x "$ROOT"/infra/scripts/*.sh
install -m 0644 "$ROOT/infra/desktop/lifeos.svg" "$ICONS/lifeos.svg"

cat >"$APPS/lifeos.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=LifeOS
Name[ru]=LifeOS
Comment=Planning, tasks, habits, goals, journal
Comment[ru]=Планирование, задачи, привычки, цели, дневник
Exec="$ROOT/infra/scripts/lifeos-app.sh"
Icon=lifeos
Terminal=false
Categories=Office;ProjectManagement;
StartupNotify=true
StartupWMClass=LifeOS
Keywords=lifeos;planner;tasks;habits;
EOF

cat >"$APPS/lifeos-settings.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=LifeOS Settings
Name[ru]=LifeOS — настройки
Comment=AI provider, API keys, administrator
Comment[ru]=AI-провайдер, API-ключи, администратор
Exec="$ROOT/infra/scripts/lifeos-config.sh"
Icon=lifeos
Terminal=false
Categories=Settings;
StartupNotify=true
EOF

cat >"$APPS/lifeos-admin.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=LifeOS Admin
Name[ru]=LifeOS — админка
Comment=Open the LifeOS admin without a password (one-time link over SSH)
Comment[ru]=Админка LifeOS без пароля (одноразовая ссылка через SSH)
Exec="$ROOT/infra/scripts/lifeos-admin.sh"
Icon=lifeos
Terminal=false
Categories=Office;
StartupNotify=true
StartupWMClass=LifeOSAdmin
EOF

cat >"$AUTOSTART/lifeos.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=LifeOS
Comment=Start the LifeOS stack at login
Exec="$ROOT/infra/scripts/lifeos-start-stack.sh"
Terminal=false
NoDisplay=true
Hidden=false
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=20
EOF

for entry in lifeos.desktop lifeos-admin.desktop; do
  cp "$APPS/$entry" "$DESKTOP_DIR/$entry"
  chmod +x "$DESKTOP_DIR/$entry"
  gio set "$DESKTOP_DIR/$entry" metadata::trusted true 2>/dev/null || true
done

command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -f -t \
  "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true

# Keep LifeOS in the GNOME dock (idempotent).
if command -v gsettings >/dev/null 2>&1; then
  favorites="$(gsettings get org.gnome.shell favorite-apps 2>/dev/null || true)"
  case "$favorites" in
    *"'lifeos.desktop'"*) ;;
    "[]" | "@as []" | "")
      gsettings set org.gnome.shell favorite-apps "['lifeos.desktop']" 2>/dev/null || true
      ;;
    *)
      gsettings set org.gnome.shell favorite-apps "${favorites%]}, 'lifeos.desktop']" 2>/dev/null || true
      ;;
  esac
fi

echo "LifeOS installed:"
echo "  App menu:      LifeOS, LifeOS — настройки, LifeOS — админка"
echo "  Desktop icon:  $DESKTOP_DIR/lifeos.desktop"
echo "  Autostart:     $AUTOSTART/lifeos.desktop"
