"""Optional register-only supplement; same qemu-system-arm and guest as nef48."""
from unittest.mock import patch
import relink_nikon_nef48 as monitor

# No extra guest reads. For a copy, R0 identifies the object and R1 the
# record; a later load from that record, not R0 alone, identifies the Y.
EXTRA = (
    ('fill48', 0x102ce48a, 0x102ce0d6),
    ('pop48', 0x102ce492, 0x102ce0de),
    ('got48', 0x102ce496, 0x102ce0e2),
    ('copy48', 0x102ce4a0, 0x102ce0ec),
    ('mem48', 0x102cd758, 0x102cd3a4),
    ('base48', 0x10308ce4, 0x103084ac),
    ('uv48', 0x10308d04, 0x103084cc),
    ('adjust48', 0x10308e54, 0x1030861c),
    ('slotout48', 0x102bf7a6, 0x102bf3f2),
)

if __name__ == '__main__':
    with patch.object(monitor, 'SITES', monitor.SITES + EXTRA), \
         patch.object(monitor.preview, 'build', lambda: None):
        monitor.build()
