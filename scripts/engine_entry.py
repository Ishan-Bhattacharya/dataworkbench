"""Start the engine from its packaged form."""

import multiprocessing
import runpy

if __name__ == "__main__":
    multiprocessing.freeze_support()
    _ = runpy.run_module("dataworkbench", run_name="__main__")
