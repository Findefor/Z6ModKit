"""Private stage-50 recorder control. Only the diagnostic witness ring changes."""
import argparse
from pathlib import Path
import nikon_movie49 as movie
from nikon_route47_model import sub


def source(root):
    guest = movie.source(root)
    guest = sub(guest, '        if(counter>=100){stop_stream(BACKLOG);mark(31);return;}\n', '')
    # One 256-byte header and 110 rows in 0x6f00. Never claim an
    # entire run from a wrapped journal. A real queue BACKLOG remains.
    return sub(guest, 'out=STATE+64*(counter+1);', 'out=STATE+64*((counter%110u)+1);')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plugin', type=Path)
    print(source(parser.parse_args().plugin))
