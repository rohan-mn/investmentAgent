#!/usr/bin/env bash
set -euo pipefail

PROFILE="${1:-news-researcher}"
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${HOME}/.hermes/profiles/${PROFILE}/skills/news-finder"

mkdir -p "$(dirname "$TARGET")"
rm -rf "$TARGET"
cp -R "${PROJECT_ROOT}/hermes/skills/news-finder" "$TARGET"

echo "Installed news-finder skill at: $TARGET"
echo "Set the skill project path with:"
echo "  hermes -p ${PROFILE} config set skills.config.investment_research_council.project_root ${PROJECT_ROOT}"
