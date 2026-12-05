#!/usr/bin/env bash
# Re-fetch every pinned source into DIR (default ./_pins) with shallow clones, so that
# `python3 -I verify.py --src DIR` can check the vendored copies in pinned/ against upstream.
set -euo pipefail
DIR=${1:-_pins}
mkdir -p "$DIR" && cd "$DIR"
clone() {  # dir url commit
  [ -d "$1/.git" ] && return 0
  mkdir -p "$1" && git -C "$1" init -q && git -C "$1" remote add origin "$2"
  git -C "$1" fetch -q --depth 1 origin "$3" && git -C "$1" checkout -q FETCH_HEAD
}
clone genlayer-js-main-1b7f50a       https://github.com/genlayerlabs/genlayer-js.git                1b7f50a3a3f2963ea857941b0fb386081dd5c326
clone genlayer-js-2.2.0              https://github.com/genlayerlabs/genlayer-js.git                87ddb682946f09e8824774d293e1c12796012ce7
clone genlayer-py-0.19.2             https://github.com/genlayerlabs/genlayer-py.git                0a87db36f6e2e95535eb15b328991917d358715e
clone genlayer-py-0.20-dev-38dc2be   https://github.com/genlayerlabs/genlayer-py.git                38dc2bec7d739f546f25a9b9d31959dc5c61b435
clone genlayer-studio-v0.123.6       https://github.com/genlayerlabs/genlayer-studio.git            41c7366b4384e6d2f50133d51b3c242bf50282af
clone genlayer-testing-suite-aa8f27f https://github.com/genlayerlabs/genlayer-testing-suite.git    aa8f27fa87e76702a8b62aa6445b4b49320ca93c
clone genlayer-project-boilerplate-e685f1f https://github.com/genlayerlabs/genlayer-project-boilerplate.git e685f1f12c4c357787d48390692a654baf576f03
if [ ! -d genlayer-js-1.2.0-npm ]; then
  npm pack genlayer-js@1.2.0 --silent >/dev/null
  echo "d6c57bc96304bc64cb51306f67379d58cfdd04bc3a6a303303bbd51c776e6e26  genlayer-js-1.2.0.tgz" | sha256sum -c -
  mkdir -p _t && tar xzf genlayer-js-1.2.0.tgz -C _t && mv _t/package genlayer-js-1.2.0-npm && rm -rf _t genlayer-js-1.2.0.tgz
fi
echo "pins in $(pwd)"
