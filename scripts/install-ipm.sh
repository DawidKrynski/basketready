#!/usr/bin/env bash
# Install the official package manager in %SYS, then expose it in SC.
set -euo pipefail
cd "$(dirname "$0")/.."
version=${BR_IPM_VERSION:-0.10.10}
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'BR_IPM_VERSION must be a version such as 0.10.10.' >&2; exit 2; }
installer=$(mktemp)
trap 'rm -f "$installer"' EXIT
curl --fail --show-error --silent --location --proto '=https' --proto-redir '=https' \
    --connect-timeout 15 --max-time 120 \
    "https://pm.community.intersystems.com/packages/zpm/${version}/installer" -o "$installer"
# docker compose cp preserves permissions; the public XML must be readable by irisowner.
chmod 644 "$installer"
docker compose cp "$installer" sco:/tmp/basketready-ipm.xml
output=$(docker compose exec -T sco iris session IRIS -U %SYS <<'OS'
 set sc=$system.OBJ.Load("/tmp/basketready-ipm.xml","ck")
 write !,"BASKETREADY_IPM_OK=",$system.Status.IsOK(sc),!
 if sc { set sc=##class(%IPM.Main).Shell("enable -map -namespaces SC") }
 write !,"BASKETREADY_IPM_MAP_OK=",$system.Status.IsOK(sc),!
 zpm "version"
 halt
OS
)
printf '%s\n' "$output"
if [[ "$output" != *BASKETREADY_IPM_OK=1* || "$output" != *BASKETREADY_IPM_MAP_OK=1* || "$output" == *'<ZSYNTAX>'* ]]; then
    echo 'IPM installation failed; inspect the output above.' >&2
    exit 1
fi
echo 'IPM installed in %SYS. Next: docker compose exec sco iris session IRIS -U SC'
echo 'Then enter: zpm "load /home/irisowner/basketready -DNoTransaction=1"'
