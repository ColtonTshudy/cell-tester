# SCPI commands per https://github.com/TheHWcave/OWON-XDM1041/blob/main/SCPI/XDM1041-SCPI.pdf
# Outdated? SCPI commands per https://files.owon.com.cn/software/Application/XDM1000_Digital_Multimeter_Programming_Manual.pdf

import minimalmodbus
import serial
import time
import logging
import numpy as np
from utilities.two_way_dict import TwoWayDict
import re

from colorama import just_fix_windows_console
just_fix_windows_console()


class OWONXDM2041:
    """
    Class to control OWON XDM2041 digital multimeter via SCPI over serial
    """

    # Interal class variables
    reply_timeout = 2  # (seconds) maximum time to wait for a reply to complete (return /r/n)
    mode_setpoint = None
    range_setpoint = None
    rate_setpoint = None

    # Lookup tables for translation
    VOLT_DC_RANGES = ["None", "50 mV", "500 mV", "5 V", "50 V", "500 V", "1000 V"]
    MODES = TwoWayDict()
    MODES["VOLT:DC"] = "\"VOLT\""
    MODES["VOLT:AC"] = "\"VOLT AC\""
    RATES = {"S": 4, "M": 16,"F": 65} # Related set sample rate to sample frequency

    def __init__(self, device_path, logger=None):
        """
        Initialize OWON XDM2041 digital multimeter with auto baud rate detection

        Args:
            device_path (str): Serial port path (/dev/ttyUSB0, COM1, etc.)
            logger: Logger instance (optional)
        """
        self.device_path = device_path

        # Set up logger
        self.logger = logger or logging.getLogger(__name__)

        # Connect using auto-detection
        self.instrument = self._auto_connect()

        if not self.instrument:
            raise ConnectionError(f"Could not establish connection to multimeter at {device_path}")

        # Get identity to confirm connection
        self.identity = self.send_query("*IDN?")
        self.logger.info(f"Connected to: {self.identity}")

    def _auto_connect(self):
        """Auto-detect instrument by trying common baud rates"""
        baud_rates = [115200, 9600, 19200, 38400, 57600]  # Most common first

        for baud_rate in baud_rates:
            self.logger.info(f"Trying {baud_rate} baud...")

            try:
                # Create instrument (minimalmodbus treats SCPI devices as Modbus with address 1)
                instr = minimalmodbus.Instrument(self.device_path, 1)
                instr.serial.baudrate = baud_rate
                instr.serial.bytesize = 8
                instr.serial.parity = serial.PARITY_NONE
                instr.serial.stopbits = 1
                instr.serial.timeout = 0.5
                instr.mode = minimalmodbus.MODE_ASCII  # Use ASCII mode for SCPI

                # Try to communicate by sending *IDN? command
                try:
                    # Need to override minimalmodbus's communication methods
                    # to use direct SCPI commands instead of Modbus protocol
                    instr.serial.write(b"*IDN?\n")
                    time.sleep(0.2)
                    response = instr.serial.read(instr.serial.in_waiting or 1)

                    if response:
                        self.logger.info(f"Success! Connected at {baud_rate} baud")
                        instr.serial.timeout = 1.0  # Longer timeout for normal operation

                        return instr
                except Exception as e:
                    self.logger.debug(f"Failed with {baud_rate} baud: {str(e)}")
            except Exception as e:
                self.logger.debug(f"Connection error with {baud_rate} baud: {str(e)}")

        self.logger.warning("Auto-detection failed. No connection established.")
        return None

    def send_command_verify(self, command: str):
        # Write the command to the unit
        command_parts = command.split(' ')
        instruction = command_parts[0]
        setpoint = command_parts[1]

        self.instrument.serial.write(f"{command}\r\n".encode())
        self.logger.debug(f"Command sent: {command.strip()}. Reading back to verify...")

        reply = self.send_query(f"{instruction}?")
        if reply != setpoint:
            self.logger.error(f"Attempt to send command: {command}, but was read back as: {reply}")
            raise RuntimeError(f"Command setpoint ({command}) did not match readback ({reply}).")
        else:
            self.logger.debug(f"Validated: {command.strip()} --> {reply}")

    def send_command(self, command: str):
        # Write the command to the unit
        self.instrument.serial.write(f"{command}\r\n".encode())
        self.logger.debug(f"Command sent without checking: {command.strip()}")

    def send_query(self, command: str):
        # Write the command to the unit
        self.instrument.serial.write(f"{command}\r\n".encode())

        # Variables for tracking reply status
        entry_time = time.time()
        response = ""
        response_bytes = bytearray()
        timed_out = False

        # Try to read serial until a "\r\n" is seen, indicating end of transmission
        while not timed_out:
            number_of_bytes_to_read = self.instrument.serial.in_waiting
            if number_of_bytes_to_read:
                response_raw = self.instrument.serial.read(number_of_bytes_to_read)
                response_bytes.extend(response_raw)
                response += response_raw.decode('utf-8')
                if "\r\n" in response:
                    break
            timed_out = time.time() - self.reply_timeout > entry_time

        # Post-reply processing
        reply_time = time.time() - entry_time
        response = response.strip()

        # Report any timeout errors to the console
        if timed_out:
            self.logger.error(f"Timed out while waiting for reply! (took {reply_time} seconds)")
            self.logger.error(f"Query: {command}, Response: {response} ({response_bytes})")
        else:
            self.logger.debug(f"Query: {command}, Response: {response} ({response_bytes}) - Got reply in {reply_time} seconds")

        return response

    def set_mode(self, mode: str, range: int, rate: str = "F"):
        # Set and check mode
        command = f"CONF:{mode}"
        self.send_command(command)
        mode_comparison_string = self.MODES[mode]
        reply = self.send_query("FUNC?")
        if reply != mode_comparison_string:
            self.logger.error(f"Attempt to set mode: {mode_comparison_string}, but was read back as: {reply}")
            raise RuntimeError(f"Mode setpoint ({mode_comparison_string}) did not match readback ({reply}).")

        # Set and check rate
        self.send_command_verify(f"RATE {rate}")
        rate_as_frequency = self.RATES[rate]

        # Set and check range (unique per-mode)
        range_comparison_str = ""
        if mode == "VOLT:DC":
            command = f"RANGE {range}"
            self.send_command(command)
            range_comparison_str = self.VOLT_DC_RANGES[range]
            reply = self.send_query("RANGE?")
            if reply != range_comparison_str:
                self.logger.error(f"Attempt to set range: {range_comparison_str}, but was read back as: {reply}")
                raise RuntimeError(f"Range setpoint ({range_comparison_str}) did not match readback ({reply}).")
        else:
            raise RuntimeError(f"Unrecognized mode: {mode}, cannot verify range.")
        
        self.logger.info(f"Set mode to: {mode} ({mode_comparison_string}), at range: {range} ({range_comparison_str}), at rate: {rate} ({rate_as_frequency})")
        self.mode_setpoint = mode_comparison_string
        self.range_setpoint = range_comparison_str
        self.rate_setpoint = rate

    def measure(self):
        '''
        Request the currently displayed value

        Returns:
            dict: Dictionary of measured values
        '''
        # Get the measurement
        self.logger.debug(f"Started measurement...")
        raw_measurement = self.send_query("MEAS:SHOW?")
        self.logger.info(f"Measured: {raw_measurement}")

        # Figure out how to title the measurement, based on the current mode
        if self.mode_setpoint == "\"VOLT\"":
            title = "voltage"
        else:
            title = "unknown"

        clipped_measurement = re.sub("[^0-9&.]","",raw_measurement)
        return {f"{title}":float(clipped_measurement)}

if __name__ == "__main__":
    from utilities.serial_scan import PortScan
    from logger_custom import CustomFormatter

    # Set up a logger
    logger = logging.getLogger("multimeter_test")
    logger.setLevel(logging.DEBUG)
    handler = logging.StreamHandler()
    handler.setFormatter(CustomFormatter())
    logger.addHandler(handler)

    # Scan for device
    port_scanner = PortScan()
    port_scanner.scan()
    multimeter_device_path = port_scanner.get_device_by_pid(24577)

    dmm = OWONXDM2041(multimeter_device_path, logger)

    # Print device information
    print(f"Connected to: {dmm.identity}")

    # Setup for DC measurements
    dmm.set_mode("VOLT:DC", 3, "F")

    # Measure
    print(f"Float of measured value: {dmm.measure()}")

    # # Measure DC voltage
    # voltage = dmm.measure_voltage_dc(range_value="5")
    # print(f"DC Voltage: {voltage}V")
    # dmm.get_range()
    # dmm.get_rate()
