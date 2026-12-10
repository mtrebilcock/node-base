#!/bin/sh
# Smoke test a freshly built node-base image: right Node major, the packages the
# apps rely on, and telemetry off. Usage: tests/smoke.sh <image> <node major>
set -eu
image="$1"; major="$2"
out=$(docker run --rm --entrypoint sh "$image" -c '
  node -p "process.versions.node.split(\".\")[0]"
  test -x /sbin/tini && echo tini
  wget --version 2>/dev/null | head -1 | grep -q "GNU Wget" && echo wget
  openssl version >/dev/null && echo openssl
  test -e /lib/libgcompat.so.0 && echo libc6-compat
  echo "telemetry=$NEXT_TELEMETRY_DISABLED"
')
expected=$(printf '%s\n' "$major" tini wget openssl libc6-compat "telemetry=1")
if [ "$out" != "$expected" ]; then
  echo "smoke test failed"; echo "--- expected"; echo "$expected"; echo "--- got"; echo "$out"
  exit 1
fi
echo "smoke test passed: Node $major, tini, wget, openssl, libc6-compat, telemetry off"
