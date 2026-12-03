# First-boot data probe

`data-probe` is the read-only format gate used by
[`firstboot-data`](../image/files/usr/lib/nibos/firstboot-data). It opens one explicit
partition without following a symlink and prints `blank`, `own` (exFAT labelled
`NIBOS-DATA`) or `foreign`. Open, read and ambiguous-signature errors fail without a result.
Partition-table signatures also count as foreign.

It calls libblkid's low-level safe probe. `blkid -p` exit 2 combines no identification
with some open/read failures; accepting it as permission to format loses that distinction.
`blank` means no supported signature was found successfully, not that every byte is zero or
that arbitrary unsupported data can be identified. The first-boot progress marker and the
selected card's `nibos-data` partition remain the authority for where initialization belongs.

[`tools/make-image.sh`](../../tools/make-image.sh) builds it with the native Arch Linux ARM
builder's C compiler and libblkid (util-linux-libs), and installs it in both image editions.
It does not add a daemon or run on subsequent boots once initialization is complete.

The rootless regression tests require Linux, a C compiler, libblkid headers, exfatprogs and
e2fsprogs. They exercise the actual initializer with guarded mutation commands and real
regular-file probes, including inode-specific injected read failures:

```sh
python3 -m unittest discover -s tools -p test_firstboot_data.py -v
```

[`tools/test-image.sh`](../../tools/test-image.sh) checks actual partition creation, formatting,
mounting and retention on disposable loop-backed image copies. Neither test uses a physical
card. A readable existing own filesystem is never reformatted on retry. If it cannot mount,
initialization fails and remains pending: repairing that filesystem is a recovery decision,
not permission to erase saves.
