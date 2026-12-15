#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x ./Import-macOS ]]; then
    chmod u+x ./Import-macOS
fi
exec ./Import-macOS "$@"
