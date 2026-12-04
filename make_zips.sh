#!/bin/sh
# Rebuilds downloads/<skill>.zip for every folder in skills/. Run after adding or updating a skill.
cd "$(dirname "$0")/skills" || exit 1
for d in */; do
  n="${d%/}"; rm -f "../downloads/$n.zip"
  zip -qr -X "../downloads/$n.zip" "$n" -x "*.DS_Store" "*__pycache__*" && echo "made downloads/$n.zip"
done
