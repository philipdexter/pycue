#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
go build -o ../cue/_golibcue.so -buildmode=c-shared .
