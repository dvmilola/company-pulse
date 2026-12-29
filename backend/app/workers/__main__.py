import logging
import os

from app.workers.runner import run_forever

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logging.getLogger("app.workers").info("starting worker pid %s", os.getpid())
    run_forever()
