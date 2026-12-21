#!/bin/sh
# Links each skill of skills/ into ~/.claude/skills, so Claude Code reads it from this repository.
# An edit here is live at once. A name already taken there by something else is reported, not replaced.
cd "$(dirname "$0")/skills" || exit 1
to="$HOME/.claude/skills"; mkdir -p "$to"; status=0
for s in *; do
  [ -d "$s" ] || continue
  here="$(pwd)/$s"
  if [ -L "$to/$s" ] && [ "$(readlink "$to/$s")" = "$here" ]; then continue; fi
  if [ -e "$to/$s" ] || [ -L "$to/$s" ]; then echo "taken, not linked: $to/$s"; status=1; continue; fi
  ln -s "$here" "$to/$s" && echo "linked $s"
done
exit $status
