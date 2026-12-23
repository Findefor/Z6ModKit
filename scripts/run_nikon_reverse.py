"""Late plug control with six seconds of HPD before the explicit STOP key."""
import run_nikon_ddc as ddc

if __name__ == '__main__':
    ddc.LONG_KEYS['reverse_long'] = ddc.SCHEDULES['reverse_long'] = 'v@20,r@35,r@42'
    ddc.main()
