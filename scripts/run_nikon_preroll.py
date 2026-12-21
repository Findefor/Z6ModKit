"""One offline cold arm: denied REC at 35, disconnect at 36, REC 39/42."""
import run_nikon_ddc as ddc

KEYS = dict(preroll='v@20,r@35,r@39,r@42', preroll_early='v@20,r@35,r@39,r@41.96')

if __name__ == '__main__':
    ddc.SCHEDULES.update(KEYS)
    ddc.LONG_KEYS.update(KEYS)
    ddc.main()
