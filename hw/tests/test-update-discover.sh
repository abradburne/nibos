#!/bin/sh
# Run with the built nibos-update and minisign on PATH. No network or real slots.
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export NIBOS_UPDATE_TEST_ROOT="$tmp"
mkdir -p "$tmp/usr/lib/nibos" "$tmp/bin"
cd "$tmp"
cat > usr/lib/nibos/release <<'RELEASE'
NIBOS_VERSION=1.0
NIBOS_EDITION=dslot
NIBOS_BOARD=rg-ds-plus
NIBOS_IMAGE=rgds-dslot
NIBOS_UPDATE_REPO=example/test
RELEASE
cat > manifest <<'JSON'
{"format":1,"version":"1.1","build":"new","board":"rg-ds-plus","edition":"dslot","channel":"stable","min_from":"1.0","notes":"","payload":{"file":"p","size":0,"sha256":""},"root":{"size":0,"chunk":1,"sha256":"","chunks":[]},"fit":{"a":{"offset":0,"size":0,"sha256":""},"b":{"offset":0,"size":0,"sha256":""}},"migrate":1}
JSON
minisign -G -W -p usr/lib/nibos/update.pub -s key >/dev/null
minisign -S -s key -m manifest
cat > bin/curl <<'CURL'
#!/bin/sh
for url do :; done
case "$url" in
    https://api.github.com/*) cat list ;;
    *) exit 1 ;;
esac
CURL
chmod +x bin/curl
export PATH="$tmp/bin:$PATH"
echo '[]' > list
nibos-update discover > result
test ! -s result
printf '[{"draft":false,"prerelease":false,"assets":[{"name":"test-rgds-dslot.manifest.json","browser_download_url":"%s/manifest"}]}]' "$tmp" > list
nibos-update discover > result
test "$(cat result)" = 1.1
echo ' ' >> manifest
if nibos-update discover > result; then exit 1; fi
test ! -s result
test ! -e var/lib/nibos/state/update
test ! -e run/nibos/update/status.json
