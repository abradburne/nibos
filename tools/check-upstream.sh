#!/bin/bash
# Which of the release's pinned sources have moved on upstream: run before every release
# (docs/releasing.md, step 1), then bump, test and commit what should ship.
#
#   tools/check-upstream.sh          (Mac or Linux; needs git and curl, gh for commit counts)
#
# It reads the PKGBUILDs the DSlot edition is built from, as release-build.sh finds them
# (NIBCASE_SRC, DSPERATE_SRC; default: the public trees beside this repository), and compares
# each pin with its upstream:
#   - git+URL#commit=SHA and GitHub archive tarballs: with the upstream's default branch.
#   - git+URL#tag=TAG: with the newest release tag of the same form.
#   - Mesa, PortMaster and Pocket Native: with their newest release.
# It changes nothing. Exit status 0 whatever it finds; 1 when an upstream can't be reached.
set -uo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
parent=$(cd "$root/.." && pwd)
: "${NIBCASE_SRC:=$parent/nibcase-public}" "${DSPERATE_SRC:=$parent/DSperate}"

behind=0 failed=0
row() { printf '%-22s %-15s %-15s %s\n' "$1" "$(short "$2")" "$(short "$3")" "$4"; }
short() { if [[ $1 =~ ^[0-9a-f]{40}$ ]]; then echo "${1:0:12}"; else echo "$1"; fi; }
row PACKAGE PINNED UPSTREAM STATUS

# The upstream's default branch and its head: "branch sha".
head_of() {
    git ls-remote --symref "$1" HEAD 2>/dev/null |
        awk '/^ref:/ { sub("refs/heads/", "", $2); b = $2 } /\tHEAD$/ { print b, $1 }'
}
# The newest tag matching a regex, by version order.
newest_tag() {
    git ls-remote --tags --refs "$1" 2>/dev/null | sed 's|.*refs/tags/||' | grep -E "$2" | sort -V | tail -1
}
# How the upstream branch stands against the pin, when gh can say: "status ahead_by", status
# ahead (the branch has commits the pin lacks), behind (the pin is newer: built from another
# branch, as nibOS's own forks are), diverged or identical.
compare() {
    local slug=$1 pin=$2 branch=$3
    command -v gh >/dev/null && gh api "repos/$slug/compare/$pin...$branch" --jq '"\(.status) \(.ahead_by)"' 2>/dev/null
}
verdict() { # name pinned latest [details]
    if [ -z "$3" ]; then
        row "$1" "$2" '?' "unreachable"; failed=1
    elif [ "$2" = "$3" ]; then
        row "$1" "$2" "$3" current
    else
        row "$1" "$2" "$3" "BEHIND${4:+ $4}"; behind=$((behind + 1))
    fi
}
check_commit() { # name url pin
    local name=$1 url=${2%.git} pin=$3 b h st='' n=''
    read -r b h < <(head_of "$url.git")
    if [ -n "${h:-}" ] && [ "$h" != "$pin" ] && [[ $url == https://github.com/* ]]; then
        read -r st n < <(compare "${url#https://github.com/}" "$pin" "$b")
        if [ "${st:-}" = behind ]; then
            row "$name" "$pin" "$h" "current (the pin is newer than $b: another branch)"
            return
        fi
        [ "$st" = diverged ] && n="$n diverged"
        n="${n:+$n commits }$url/compare/${pin:0:12}...$b"
    fi
    verdict "$name" "$pin" "${h:-}" "$n"
}

# Every source of each PKGBUILD that names a pinned upstream.
pkgbuilds=("$NIBCASE_SRC"/packaging/cores/*/PKGBUILD "$root/rootfs/gba-ds/PKGBUILD" "$DSPERATE_SRC/packaging/arch/PKGBUILD")
for f in "${pkgbuilds[@]}"; do
    [ -f "$f" ] || { echo "missing: $f" >&2; failed=1; continue; }
    pkg=$(basename "$(dirname "$f")")
    [ "$pkg" = arch ] && pkg=DSperate
    while read -r s; do
        s=${s#*::}
        case $s in
        git+*'#commit='*)
            url=${s#git+}; check_commit "$pkg" "${url%%#*}" "${s##*=}" ;;
        git+*'#tag='*)
            url=${s#git+}; url=${url%%#*}; tag=${s##*=}
            # The same form as the pinned tag: vX.Y.Z stays vX.Y.Z, no -rc or the like.
            form='^'$(sed -E 's/[0-9]+/[0-9]+/g; s/\./\\./g' <<<"$tag")'$'
            verdict "$pkg" "$tag" "$(newest_tag "$url" "$form")" "${url%.git}/releases" ;;
        https://github.com/*/archive/*.tar.gz)
            url=${s%/archive/*}; sha=${s##*/}; sha=${sha%.tar.gz}
            name=$pkg; [[ $url == */mgba ]] && name="$pkg (mGBA)"
            check_commit "$name" "$url" "$sha" ;;
        esac
    done < <(cd "$(dirname "$f")" && bash -c 'source ./PKGBUILD >/dev/null 2>&1; printf "%s\n" "${source[@]}"')
done

# Mesa: the newest release, and the newest of the pinned series.
mesa=$(sed -n 's/^pkgver=//p' "$root/rootfs/mesa/PKGBUILD")
releases=$(curl -fsS https://archive.mesa3d.org/ | grep -oE 'mesa-[0-9]+\.[0-9]+\.[0-9]+\.tar\.xz' | sed 's/mesa-//; s/\.tar\.xz//' | sort -uV)
series=$(grep -E "^${mesa%.*}\." <<<"$releases" | tail -1)
newest=$(tail -1 <<<"$releases")
verdict mesa "$mesa" "$series" "(same series)"
[ -z "$newest" ] || [ "$newest" = "$series" ] || row "" "" "$newest" "newer series: a feature release, test the GPU before taking it"

# PortMaster: release names, not its tags.
pm=$(sed -n 's/^pkgver=//p' "$root/rootfs/portmaster/PKGBUILD"); pm=${pm%.*}-${pm##*.}
latest=$(curl -fsS https://api.github.com/repos/PortsMaster/PortMaster-GUI/releases/latest | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')
verdict portmaster "$pm" "$latest" "https://github.com/PortsMaster/PortMaster-GUI/releases"

# Pocket Native: nibOS's fork is built on a release of whovian64's; is there a newer one?
pn=$(sed -n 's/^pkgver=//p' "$root/rootfs/pocket-native/PKGBUILD"); pn=v${pn%%.r*}
verdict pocket-native "$pn" "$(newest_tag https://github.com/whovian64/pocket-native.git '^v[0-9]+\.[0-9]+\.[0-9]+$')" \
    "(rebase the fork's nibos branch) https://github.com/whovian64/pocket-native/releases"

echo
echo "$behind behind. Built from checkouts, not pins, so not checked here: DSlot, nibcase, inkdot, inktick."
exit $failed
