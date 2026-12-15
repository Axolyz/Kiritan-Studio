#!/bin/zsh
set -eu
cd "${0:A:h}"
export CGO_ENABLED=0
mkdir -p bin

go test ./...
for target in windows/amd64 darwin/arm64 darwin/amd64; do
  export GOOS="${target%/*}" GOARCH="${target#*/}"
  output="bin/$GOOS-$GOARCH"
  [[ "$GOOS" != windows ]] || output=bin/KiritanSettings.exe
  go build -buildvcs=false -mod=readonly -trimpath -ldflags='-s -w -buildid=' -o "$output" .
done
lipo -create bin/darwin-arm64 bin/darwin-amd64 -output bin/KiritanSettings-macOS
codesign --force -s - bin/KiritanSettings-macOS
codesign --verify --all-architectures bin/KiritanSettings-macOS
file bin/KiritanSettings*
