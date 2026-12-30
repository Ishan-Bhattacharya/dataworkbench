"""Start the engine from its packaged form."""

import multiprocessing
import sys

from dataworkbench.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main(sys.argv[1:])
