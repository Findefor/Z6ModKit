#!/bin/sh
# Private Linux trace launcher. Record the ELF and plugin hashes separately;
# run_nikon_ddc.py fingerprints this launcher when QEMU points to it.
set -eu
args="${LAB_ROW_PLUGIN:?set path to TCG plugin},build=${LAB_ROW_BUILD:?set build}"
if [ -n "${LAB_ROW_WATCH:-}" ]; then
    args="$args,watch=$LAB_ROW_WATCH"
fi
exec "${LAB_ROW_ELF:?set path to rebuilt QEMU}" -plugin "$args" "$@"
