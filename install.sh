#!/bin/sh
# Install amoire from PyPI into ~/.amoire-app, then run `amoire setup`.
# Usage: curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh | sh
# Set AMOIRE_PACKAGE=/path/to/amoire to install from a local checkout instead.
set -eu

APP="${AMOIRE_APP:-$HOME/.amoire-app}"
PKG="${AMOIRE_PACKAGE:-amoire}"

if [ "${1:-}" = "--uninstall" ]; then
  if [ ! -x "$APP/bin/amoire" ]; then
    echo "amoire is not installed in $APP" >&2
    exit 1
  fi
  shift
  exec "$APP/bin/amoire" uninstall "$@"
fi

if ! python3 - <<'PY'
import sys
sys.exit(0 if sys.version_info >= (3, 9) else 1)
PY
then
  echo "amoire needs Python 3.9 or newer (python3 not found or too old)." >&2
  exit 1
fi

if [ ! -x "$APP/bin/python" ]; then
  echo "Creating $APP ..."
  python3 -m venv "$APP"
fi
if ! "$APP/bin/python" -m pip --version >/dev/null 2>&1; then
  "$APP/bin/python" -m ensurepip --upgrade
fi
echo "Installing $PKG ..."
"$APP/bin/python" -m pip install --upgrade --disable-pip-version-check "$PKG"
touch "$APP/.amoire-install"
exec "$APP/bin/amoire" setup "$@"
