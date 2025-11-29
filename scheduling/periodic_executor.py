# periodic_executor.py
import threading
import time
import queue
import logging

class PeriodicExecutor:
    """
    Executes a function periodically on a separate thread.
    Accounts for function execution time and returns results to the main thread.
    """
    
    def __init__(self, function, interval_ms, logger=None):
        """
        Initialize the executor.
        
        Args:
            function: The function to execute periodically
            interval_ms: The interval in milliseconds between function calls
            logger: Logger instance (if None, a default logger will be created)
        """
        self.function = function
        print(self.function)
        self.interval_sec = interval_ms / 1000.0  # Convert to seconds
        self.results_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.thread = None
        
        # Set up logger
        self.logger = logger or logging.getLogger(__name__)
    
    def _worker(self):
        """Worker thread that executes the function periodically."""
        while not self.stop_event.is_set():
            start_time = time.time()
            
            try:
                # Execute the function and put the result in the queue
                self.logger.debug(f"Executing function {self.function.__name__}")
                result = self.function()
                self.results_queue.put(result)
            except Exception as e:
                # Log the exception and put it in the queue
                self.logger.error(f"Error executing function: {e}", exc_info=True)
                self.results_queue.put(e)
            
            # Calculate how long to sleep (accounting for execution time)
            elapsed_time = time.time() - start_time
            
            # Check if execution took longer than the interval
            if elapsed_time > self.interval_sec:
                self.logger.warning(
                    f"Function execution took {elapsed_time:.3f}s, which exceeds the interval of {self.interval_sec:.3f}s"
                )
            
            sleep_time = max(0, self.interval_sec - elapsed_time)
            
            # Sleep until the next interval or until stopped
            if self.stop_event.wait(sleep_time):
                break
    
    def start(self):
        """Start the periodic execution."""
        if self.thread is not None and self.thread.is_alive():
            self.logger.warning("Executor is already running")
            return False  # Already running
        
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._worker)
        self.thread.daemon = True  # Thread will exit when main program exits
        self.thread.start()
        self.logger.info(f"Started periodic executor with interval {self.interval_sec:.3f}s")
        return True
    
    def stop(self):
        """Stop the periodic execution."""
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join()
            self.logger.info("Stopped periodic executor")
        self.thread = None
    
    def get_result(self, block=True, timeout=None):
        """
        Get the next result from the function.
        
        Args:
            block: Whether to block until a result is available
            timeout: How long to wait for a result (in seconds)
        
        Returns:
            The result from the function
        
        Raises:
            queue.Empty: If timeout is reached without a result
            Exception: If the function raised an exception
        """
        result = self.results_queue.get(block=block, timeout=timeout)
        self.results_queue.task_done()
        
        # If the result is an exception, raise it
        if isinstance(result, Exception):
            raise result
        
        return result