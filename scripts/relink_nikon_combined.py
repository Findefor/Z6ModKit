"""Word-domain diagnostic with pre-IIP binding, no AVC address substitution."""
import relink_nikon_handoff as handoff
import relink_nikon_wide as wide

EXPECTED = '7df4a6c0234a90a007d454ea3bb27e3d55ab795a6faa70771093f931ef2e4f0e'


if __name__ == '__main__':
    wide.relink(handoff.relink, EXPECTED)
