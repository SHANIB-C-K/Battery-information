#!/data/data/com.termux/files/usr/bin/env bash
set -euo pipefail

APP_NAME="battery-info"
BIN_DIR="${PREFIX:-/data/data/com.termux/files/usr}/bin"
TARGET="${BIN_DIR}/${APP_NAME}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="${SCRIPT_DIR}/battery_info.py"

if [[ "${1:-}" == "--uninstall" ]]; then
    if [[ -f "${TARGET}" ]]; then
        rm -f "${TARGET}"
        echo "Removed ${TARGET}"
    else
        echo "${APP_NAME} is not installed at ${TARGET}"
    fi
    exit 0
fi

if [[ ! -d "${PREFIX:-}" || "${PREFIX:-}" != *"com.termux"* ]]; then
    echo "Warning: This script is designed for Termux on Android." >&2
    echo "On Linux desktop, use ./install.sh instead." >&2
fi

if [[ ! -f "${SOURCE}" ]]; then
    echo "Error: battery_info.py not found in ${SCRIPT_DIR}" >&2
    exit 1
fi

echo "[1/4] Updating Termux packages..."
pkg update -y

echo "[2/4] Installing python and termux-api..."
pkg install -y python termux-api

echo "[3/4] Installing Python package 'rich'..."
pip install --no-cache-dir --upgrade "rich>=13.0.0"

echo "[4/4] Installing ${APP_NAME} to ${TARGET}..."
mkdir -p "${BIN_DIR}"
cp "${SOURCE}" "${TARGET}"
chmod 755 "${TARGET}"

echo ""
echo "Installed ${APP_NAME} successfully!"
echo ""

# Quick check for Termux:API companion app
if command -v termux-battery-status >/dev/null 2>&1; then
    if timeout 5 termux-battery-status >/dev/null 2>&1; then
        echo "Termux:API battery check: OK"
    else
        echo "Note: termux-battery-status timed out or failed."
        echo "Make sure the Termux:API Android app is installed from the SAME source"
        echo "as Termux (F-Droid recommended):"
        echo "  Termux:     https://f-droid.org/en/packages/com.termux/"
        echo "  Termux:API: https://f-droid.org/en/packages/com.termux.api/"
        echo "Also disable Android Battery Optimization for Termux:API."
    fi
fi

echo ""
echo "Run '${APP_NAME}' to launch the dashboard!"
echo "For live monitoring: '${APP_NAME} --watch'"
