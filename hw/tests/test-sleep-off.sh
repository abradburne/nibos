#!/bin/sh
# Exercise the installed hook logic against a private RTC and a recording systemctl.
set -eu
cd "$(dirname "$0")/.."
testdir=$(mktemp -d)
trap 'rm -rf "$testdir"' EXIT
hook=files/usr/lib/systemd/system-sleep/nibos-sleep-off
unit=files/usr/lib/systemd/system/systemd-suspend.service.d/50-nibos.conf
grep -Fxq 'ConditionPathExists=!/run/nibos-sleep-off-pending' "$unit"
grep -Fxq 'ExecStartPost=/usr/lib/systemd/system-sleep/nibos-sleep-off after-thaw' "$unit"
sed -e "s|/run/nibos|$testdir/run/nibos|g" -e "s|/sys/class/rtc/rtc0|$testdir/rtc|g" "$hook" > "$testdir/hook"
cd "$testdir"
mkdir -p run/nibos/charger rtc bin
export PATH="$PWD/bin:$PATH"
cat > bin/systemctl <<'SH'
#!/bin/sh
echo "$*" >> calls
exit "${QUEUE_STATUS:-0}"
SH
chmod +x bin/systemctl
echo 0 > run/nibos/charger/online
echo 100 > run/nibos/sleep-off-alarm
echo 100 > rtc/since_epoch
: > rtc/wakealarm
sh hook post
test -f run/nibos-sleep-off-pending
test ! -e calls
sh hook after-thaw
grep -Fxq 'start --no-block --job-mode=replace-irreversibly poweroff.target' calls
test -f run/nibos-sleep-off-pending
QUEUE_STATUS=1 sh hook after-thaw
test ! -e run/nibos-sleep-off-pending
touch run/nibos-sleep-off-pending
echo 1 > run/nibos/charger/online
sh hook after-thaw
test ! -e run/nibos-sleep-off-pending
test "$(wc -l < calls | tr -d ' ')" = 2
touch run/nibos-sleep-off-pending
SERVICE_RESULT=exit-code sh hook cleanup
test ! -e run/nibos-sleep-off-pending
