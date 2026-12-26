"""Use the existing button input and observer with a manual stop after PX15."""
from unittest.mock import patch

import run_nikon_stream as stream


if __name__ == '__main__':
    with patch.dict(stream.producer.KEYS, two_gops='v@20,r@39,r@40.30'):
        stream.main()
