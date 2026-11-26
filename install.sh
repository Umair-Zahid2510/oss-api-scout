#!/usr/bin/env sh
set -eu

SRC_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SKILL_NAME="oss-api-scout"

install_to() {
  dest="$1/$SKILL_NAME"
  mkdir -p "$dest/scripts" "$dest/references"
  cp "$SRC_DIR/SKILL.md" "$SRC_DIR/LICENSE" "$dest/"
  cp "$SRC_DIR/scripts/"*.py "$dest/scripts/"
  cp "$SRC_DIR/references/"*.md "$dest/references/"
  echo "Installed $SKILL_NAME -> $dest"
}

case "${1:-}" in
  --claude)
    install_to ".claude/skills"
    ;;
  --global)
    install_to "$HOME/.gemini/config/skills"
    install_to "$HOME/.claude/skills"
    install_to "$HOME/.agents/skills"
    ;;
  "")
    install_to ".agents/skills"
    ;;
  *)
    echo "Usage: $0 [--claude | --global]" >&2
    exit 1
    ;;
esac

