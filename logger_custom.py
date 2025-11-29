import logging
import time


class CustomFormatter(logging.Formatter):

    green = "\x1b[32;20m"
    grey = "\x1b[38;20m"
    yellow = "\x1b[33;20m"
    red = "\x1b[31;20m"
    bold_red = "\x1b[31;1m"
    reset = "\x1b[0m"
    bright_cyan = "\x1b[96;20m"
    dark_gray = "\x1b[90;20m"
    bright_red = "\x1b[91;20m"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.FORMATS = {
            logging.DEBUG: self._prefix_with_color(self.green),
            logging.INFO: self._prefix_with_color(self.bright_cyan),
            logging.WARNING: self._prefix_with_color(self.yellow),
            logging.ERROR: self._prefix_with_color(self.bright_red),
            logging.CRITICAL: self._prefix_with_color(self.red)
        }

    def _prefix_with_color(self, color):
        return f"{self.dark_gray}%(asctime)s - (%(filename)s:%(lineno)d) - {self.reset}{color}[%(levelname)s]{self.reset}: %(message)s"

    def format(self, record):
        log_fmt = self.FORMATS.get(record.levelno)
        formatter = logging.Formatter(log_fmt)
        return formatter.format(record)
