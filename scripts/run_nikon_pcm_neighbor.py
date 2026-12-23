"""One neighboring STOP in the 60-picture early-stop family, no guest changes."""
from run_nikon_active import configure, ddc

NEIGHBOR = 'v@20,r@35,r@39,r@41.95'

if __name__ == '__main__':
    configure('handoff')
    # Preserve the 60-picture schedule family. run.json and key edges
    # identify the actual timing; the checker independently requires both.
    ddc.SCHEDULES['preroll_early'] = ddc.LONG_KEYS['preroll_early'] = NEIGHBOR
    ddc.main()
