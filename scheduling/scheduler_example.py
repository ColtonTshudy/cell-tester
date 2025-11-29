# example_usage.py
import time
import logging
from periodic_executor import PeriodicExecutor


def setup_logging():
    """Set up logging configuration."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    return logging.getLogger("periodic_executor_example")


def my_function():
    """Example function that takes some time to execute."""
    # Simulate work with variable execution time
    sleep_time = 0.5
    time.sleep(sleep_time)
    return f"Result after {sleep_time:.1f}s at {time.time()}"


def slow_function():
    """Example function that takes longer than the interval."""
    time.sleep(2.0)  # This will exceed our 1000ms interval
    return "Slow result"


def main():
    # Set up logging
    logger = setup_logging()

    # Create and start the executor with 1000 ms (1 second) interval
    executor = PeriodicExecutor(my_function, 1000, logger=logger)
    executor.start()

    # Main thread gets results
    try:
        logger.info("Testing with normal speed function...")
        for _ in range(5):  # Get 5 results
            result = executor.get_result(timeout=1.5)
            logger.info(f"Main thread received: {result}")

        # Test warning by temporarily making function slower than interval
        logger.info("Testing with a slow function (longer than interval)...")

        executor.stop()
        executor = PeriodicExecutor(slow_function, 1000, logger=logger)
        executor.start()

        # Get a couple of results from the slow function
        for _ in range(2):
            result = executor.get_result()
            logger.info(f"Main thread received: {result}")
    finally:
        executor.stop()  # Ensure the worker thread is stopped


if __name__ == "__main__":
    main()
