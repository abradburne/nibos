#!/bin/sh
# Run on a plugged-in RG DS+ after its protected charge has finished.
set -eu
cd /sys/class/power_supply/rk817-battery
[ "$(cat /var/lib/nibos/battery/protect)" = on ]
[ "$(cat ../rk817-charger/online)" = 1 ]
[ "$(cat status)" = 'Not charging' ]
[ "$(cat constant_charge_voltage)" = 4100000 ]
start=$(cat capacity)
[ "$start" -lt 95 ] || { echo "Gauge still reads full at the protected limit"; exit 1; }

restore() { nib battery protect on; }
trap restore EXIT
trap 'exit 1' HUP INT TERM
nib battery protect off
charging=0
for _ in 1 2 3 4 5 6 7 8 9 10; do
    percent=$(cat capacity)
    [ "$percent" -ge "$((start - 2))" ] && [ "$percent" -le "$((start + 2))" ] || exit 1
    [ "$(cat status)" != Full ] || exit 1
    if [ "$(cat status)" = Charging ] && [ "$(cat current_avg)" -gt 100000 ]; then
        charging=1
    fi
    sleep 3
done
[ "$charging" = 1 ]
restore
[ "$(cat /var/lib/nibos/battery/protect)" = on ]
sleep 15
[ "$(cat constant_charge_voltage)" = 4100000 ]
percent=$(cat capacity)
[ "$percent" -ge "$((start - 2))" ]
[ "$percent" -le "$((start + 2))" ]
trap - EXIT
echo "Protected charge stayed near $start% across the toggle ($percent% after)."
