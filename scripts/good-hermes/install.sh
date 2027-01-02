#!/usr/bin/env bash
set -euo pipefail
fail() { printf 'GOOD-HERMES: %s\n' "$*" >&2; exit 1; }

version=latest
archive=
while [[ $# -gt 0 ]]; do
    case "$1" in
        --version) [[ $# -ge 2 ]] || fail 'Missing release tag'; version=$2; shift 2 ;;
        --archive) [[ $# -ge 2 ]] || fail 'Missing archive path'; archive=$2; shift 2 ;;
        --help) printf '%s\n' 'Usage: install.sh [--version good-hermes-vX.Y.Z | --archive FILE]'; exit 0 ;;
        *) fail "Unknown argument $1" ;;
    esac
done
[[ "$version" == latest || "$version" =~ ^good-hermes-v[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail 'Invalid release tag'
[[ "$(uname -s)" == Linux ]] || fail 'Use the PowerShell installer on Windows.'
case "$(uname -m)" in
    x86_64) arch=x64 ;;
    aarch64|arm64) arch=arm64 ;;
    *) fail 'This processor has no portable package.' ;;
esac
getconf GNU_LIBC_VERSION >/dev/null 2>&1 || fail 'Portable packages require glibc Linux. Alpine/musl is unsupported.'
root="${XDG_DATA_HOME:-$HOME/.local/share}/good-hermes"
bin="$HOME/.local/bin"
mkdir -p "$root/releases" "$bin"
stage="$(mktemp -d "$root/.install.XXXXXXXX")"
tmp_launcher=
cleanup() {
    rm -rf -- "$stage"
    if [[ -n "$tmp_launcher" ]]; then rm -f -- "$tmp_launcher"; fi
}
trap cleanup EXIT
name="good-hermes-linux-$arch.tar.gz"
fetch_asset() {
    local suffix=$1 dest=$2
    if [[ -n "$archive" ]]; then
        cp -- "$archive$suffix" "$dest"
    else
        curl -fsSL --retry 3 -o "$dest" "$base/$name$suffix"
    fi
}
if [[ -z "$archive" ]]; then
    base='https://github.com/Sigit-AP/GOOD-HERMES/releases'
    if [[ "$version" == latest ]]; then base="$base/latest/download"; else base="$base/download/$version"; fi
fi
fetch_asset .sha256 "$stage/$name.sha256"
parts=0
if [[ -z "$archive" || -f "$archive.parts" ]]; then
    fetch_asset .parts "$stage/parts"
    parts="$(tr -d '\r\n' < "$stage/parts")"
fi
[[ "$parts" =~ ^(0|[1-9][0-9]?)$ && "$parts" -le 64 ]] || fail 'Invalid release parts file'
if (( parts == 0 )); then
    fetch_asset '' "$stage/$name"
else
    for (( part = 1; part <= parts; part++ )); do
        printf -v suffix '.part%03d' "$part"
        fetch_asset "$suffix" "$stage/part"
        cat "$stage/part" >> "$stage/$name"
    done
    rm -f -- "$stage/part"
fi
digest="$(tr -d '\r\n' < "$stage/$name.sha256")"
[[ "$digest" =~ ^[a-fA-F0-9]{64}$ ]] || fail 'Invalid SHA-256 sidecar'
digest="${digest,,}"
actual="$(sha256sum "$stage/$name")"
[[ "${actual%% *}" == "$digest" ]] || fail 'Archive SHA-256 mismatch'

mkdir "$stage/payload"
tar -xzf "$stage/$name" --no-same-owner -C "$stage/payload"
[[ -x "$stage/payload/bin/hermes" && -f "$stage/payload/hermes-agent/hermes_cli/tui_dist/entry.js" ]] || fail 'Incomplete payload'
release="$root/releases/$digest"
if [[ ! -d "$release" ]]; then mv -T -- "$stage/payload" "$release"; fi
[[ -x "$release/bin/hermes" && -f "$release/hermes-agent/hermes_cli/tui_dist/entry.js" ]] || fail 'Existing release is incomplete'
tmp_launcher="$(mktemp "$bin/.hermes.XXXXXXXX")"
printf '#!/usr/bin/env bash\nexport HERMES_HOME=%q\nunset HERMES_TUI_DIR\nexec %q "$@"\n' \
    "$root/profiles/default" "$release/bin/hermes" > "$tmp_launcher"
chmod 755 "$tmp_launcher"
mv -fT -- "$tmp_launcher" "$bin/hermes"
if [[ -f "$bin/good-hermes" ]] && grep -qF 'unset HERMES_TUI_DIR' "$bin/good-hermes" 2>/dev/null \
    && grep -qE '/releases/[0-9a-f]{64}/bin/hermes' "$bin/good-hermes" 2>/dev/null; then
    rm -f -- "$bin/good-hermes"
fi
printf 'Installed %s\n' "$bin/hermes"
if [[ ":$PATH:" != *":$bin:"* ]]; then printf 'For this shell: export PATH="$HOME/.local/bin:$PATH"\n'; fi
printf '%s\n' 'First run: hermes setup'
