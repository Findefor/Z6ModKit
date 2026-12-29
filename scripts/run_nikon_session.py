"""One serial, networkless z6ii observation with the ordinary stage-42 schedule."""
import os
import run_nikon_stream as stream


if __name__ == '__main__':
    if os.getenv('LAB_SESSION43') == 'M2':
        schedule = 'v@20,r@35,r@38,r@42,r@45'
        stream.producer.ddc.SCHEDULES['after_wide'] = schedule
        stream.producer.ddc.LONG_KEYS['after_wide'] = schedule
    stream.main()
