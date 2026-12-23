#!/usr/bin/env bash
set -euo pipefail

APP_NAME="battery-info"
INSTALL_DIR="${HOME}/.local/bin"
TARGET="${INSTALL_DIR}/${APP_NAME}"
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

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required but not installed." >&2
    exit 1
fi

if [[ ! -f "${SOURCE}" ]]; then
    echo "Error: battery_info.py not found in ${SCRIPT_DIR}" >&2
    exit 1
fi

if ! command -v upower >/dev/null 2>&1; then
    echo "Warning: upower is not installed. Install it before running ${APP_NAME}." >&2
    echo "  Debian/Ubuntu: sudo apt install upower" >&2
    echo "  Fedora:        sudo dnf install upower" >&2
    echo "  Arch Linux:    sudo pacman -S upower" >&2
fi

if ! python3 -c "import rich" >/dev/null 2>&1; then
    echo "Warning: Python package 'rich' is not installed." >&2
    echo "  Install with: sudo apt install python3-rich" >&2
    echo "            or: pip install -r \"${SCRIPT_DIR}/requirements.txt\"" >&2
fi

mkdir -p "${INSTALL_DIR}"
install -m 755 "${SOURCE}" "${TARGET}"
echo "Installed ${APP_NAME} to ${TARGET}"

case ":${PATH}:" in
    *":${INSTALL_DIR}:"*) ;;
    *)
        echo ""
        echo "Note: ${INSTALL_DIR} is not in your PATH."
        echo "Add this line to your shell config (~/.bashrc or ~/.zshrc):"
        echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
        ;;
esac

echo "Run '${APP_NAME}' to launch the dashboard."
