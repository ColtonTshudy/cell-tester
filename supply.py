import minimalmodbus
import serial
import time
import logging

from colorama import just_fix_windows_console
just_fix_windows_console()


class OWONSPE6102:
    """
    Class to control OWON SPE6102 (60V, 10A) power supply via SCPI over serial
    """

    # Internal class variables
    reply_timeout = 2  # (seconds) maximum time to wait for a reply to complete (return /r/n)

    # Command registers (write)
    WR_VOLTAGE = "VOLT"
    WR_CURRENT = "CURR"
    WR_OUTPUT = "OUTP"
    WR_SAVE = "*SAV"
    WR_RECALL = "*RCL"
    WR_RESET = "*RST"

    # Query registers (read)
    RD_IDN = "*IDN?"
    RD_VOLTAGE = "VOLT?"
    RD_CURRENT = "CURR?"
    RD_OUTPUT = "OUTP?"
    RD_MEASURE_VOLTAGE = "MEAS:VOLT?"
    RD_MEASURE_CURRENT = "MEAS:CURR?"
    RD_MEASURE_POWER = "MEAS:POW?"

    # Device limits
    MAX_VOLTAGE = 60.0  # 60V
    MAX_CURRENT = 10.0  # 10A

    def __init__(self, device_path, logger=None):
        """
        Initialize OWON SPE6102 power supply with auto baud rate detection

        Args:
            device_path (str): Serial port path (/dev/ttyUSB0, COM1, etc.)
            log_level (int): Logging level (default: logging.INFO)
        """
        self.device_path = device_path

        # Set up logger
        self.logger = logger or logging.getLogger(__name__)

        # Connect using auto-detection
        self.instrument = self._auto_connect()

        if not self.instrument:
            raise ConnectionError(f"Could not establish connection to power supply at {device_path}")

        # Get identity to confirm connection
        self.identity = self.get_identity()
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

    # ===== Raw SCPI communication methods =====

    def send_command(self, command):
        """
        Send SCPI command to the power supply

        Args:
            cmd (str): SCPI command string
        """
        # Write the command to the unit
        self.instrument.serial.write(f"{command}\r\n".encode())
        self.logger.debug(f"Command sent without checking: {command.strip()}")

    def query(self, command):
        """
        Send query and return response

        Args:
            cmd (str): SCPI query command string

        Returns:
            str: Response from device
        """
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

    # ===== Device information =====

    def get_identity(self):
        """
        Get device identification string

        Returns:
            str: Device identification string
        """
        return self.query(self.RD_IDN)

    # ===== Voltage and current settings =====

    def set_voltage(self, voltage):
        """
        Set voltage setpoint

        Args:
            voltage (float): Voltage setpoint (0-60V)

        Returns:
            bool: True if successful
        """
        if not 0 <= voltage <= self.MAX_VOLTAGE:
            raise ValueError(f"Voltage must be between 0 and {self.MAX_VOLTAGE}V")

        self.send_command(f"{self.WR_VOLTAGE} {voltage:.3f}")
        self.logger.info(f"Set voltage: {voltage:.3f}V")
        return True

    def set_current(self, current):
        """
        Set current limit

        Args:
            current (float): Current limit (0-10A)

        Returns:
            bool: True if successful
        """
        if not 0 <= current <= self.MAX_CURRENT:
            raise ValueError(f"Current must be between 0 and {self.MAX_CURRENT}A")

        self.send_command(f"{self.WR_CURRENT} {current:.3f}")
        self.logger.info(f"Set current limit: {current:.3f}A")
        return True

    def get_voltage_setpoint(self):
        """
        Get voltage setpoint

        Returns:
            float: Voltage setpoint in volts
        """
        response = self.query(self.RD_VOLTAGE)
        try:
            return float(response)
        except ValueError:
            self.logger.error(f"Invalid voltage response: {response}")
            return None

    def get_current_setpoint(self):
        """
        Get current limit setpoint

        Returns:
            float: Current limit in amps
        """
        response = self.query(self.RD_CURRENT)
        try:
            return float(response)
        except ValueError:
            self.logger.error(f"Invalid current response: {response}")
            return None

    # ===== Output control =====

    def output_on(self):
        """
        Enable power supply output

        Returns:
            bool: True if successful
        """
        self.send_command(f"{self.WR_OUTPUT} ON")
        self.logger.info("Output enabled")
        return True

    def output_off(self):
        """
        Disable power supply output

        Returns:
            bool: True if successful
        """
        self.send_command(f"{self.WR_OUTPUT} OFF")
        self.logger.info("Output disabled")
        return True

    def get_output_state(self):
        """
        Check if output is enabled

        Returns:
            bool: True if output is enabled, False otherwise
        """
        response = self.query(self.RD_OUTPUT)
        is_on = response.strip() == "ON"
        self.logger.debug(f"Output state: {'ON' if is_on else 'OFF'}")
        return is_on

    # ===== Measurements =====

    def get_measured_values(self):
        """
        Get all measured values (voltage, current, power)

        Returns:
            dict: Dictionary of measured values
        """
        self.logger.debug(f"Started measurement...")

        voltage = self.measure_voltage()
        current = self.measure_current()
        power = voltage * current if voltage is not None and current is not None else 0
        measurements = {
            "voltage": voltage,
            "current": current,
            "power": power
        }

        self.logger.info(f"Measured: {measurements}")

        return measurements

    def measure_voltage(self):
        """
        Measure actual output voltage

        Returns:
            float: Measured voltage in volts
        """
        response = self.query(self.RD_MEASURE_VOLTAGE)
        try:
            return float(response)
        except ValueError:
            self.logger.error(f"Invalid voltage measurement: {response}")
            return None

    def measure_current(self):
        """
        Measure actual output current

        Returns:
            float: Measured current in amps
        """
        response = self.query(self.RD_MEASURE_CURRENT)
        try:
            return float(response)
        except ValueError:
            self.logger.error(f"Invalid current measurement: {response}")
            return None

    # ===== Device settings =====

    def reset(self):
        """
        Reset power supply to default settings

        Returns:
            bool: True if successful
        """
        self.send_command(self.WR_RESET)
        time.sleep(1)  # Give device time to reset
        self.logger.info("Device reset to default settings")
        return True

    def save_settings(self, memory_location=1):
        """
        Save current settings to memory location

        Args:
            memory_location (int): Memory location (1-5)

        Returns:
            bool: True if successful
        """
        if not 1 <= memory_location <= 5:
            raise ValueError("Memory location must be between 1 and 5")

        self.send_command(f"{self.WR_SAVE} {memory_location}")
        self.logger.info(f"Settings saved to memory location {memory_location}")
        return True

    def recall_settings(self, memory_location=1):
        """
        Recall settings from memory location

        Args:
            memory_location (int): Memory location (1-5)

        Returns:
            bool: True if successful
        """
        if not 1 <= memory_location <= 5:
            raise ValueError("Memory location must be between 1 and 5")

        self.send_command(f"{self.WR_RECALL} {memory_location}")
        self.logger.info(f"Settings recalled from memory location {memory_location}")
        return True


# Example usage
if __name__ == "__main__":
    from utilities.serial_scan import PortScan
    from logger_custom import CustomFormatter

    # Set up a logger
    logger = logging.getLogger("supply_test")
    logger.setLevel(logging.DEBUG)
    handler = logging.StreamHandler()
    handler.setFormatter(CustomFormatter())
    logger.addHandler(handler)

    # Scan for device
    port_scanner = PortScan()
    port_scanner.scan()
    psu_device_path = port_scanner.get_device_by_pid(29987)  # Replace with actual PID for OWON SPE6102

    # Create power supply object
    try:
        psu = OWONSPE6102(psu_device_path, logger)

        # Print device information
        print(f"Connected to: {psu.identity}")

        # Configure output
        psu.set_voltage(12.0)  # Set 12V
        psu.set_current(1.0)   # Limit to 1A

        # Turn on output
        psu.output_on()

        # Measure actual values
        for i in range(1, 5):
            time.sleep(1)  # Wait for stabilization
            measurements = psu.get_measured_values()

        # Turn off output
        psu.output_off()

    except Exception as e:
        print(f"Error: {str(e)}")
