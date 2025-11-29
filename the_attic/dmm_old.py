import minimalmodbus
import serial
import time
import logging
import numpy as np

from colorama import just_fix_windows_console
just_fix_windows_console()


class OWONXDM2041:
    """
    Class to control OWON XDM2041 digital multimeter via SCPI over serial
    """

    sig_figs = 5  # maximum number of sig figs the measurement can have

    # Command registers (write)
    WR_FUNCTION = "FUNC"     # Set measurement function
    WR_RANGE = "RANGE"        # Set range
    WR_RATE = "RATE"         # Set measurement rate
    WR_TRIG = "TRIG"         # Trigger
    WR_AUTO = "AUTO"         # Set auto range
    WR_REL = "REL"           # Set relative mode
    WR_HOLD = "HOLD"         # Set data hold
    WR_SAVE = "*SAV"         # Save settings
    WR_RECALL = "*RCL"       # Recall settings
    WR_RESET = "*RST"        # Reset device
    WR_RATE = "RATE"         # Meaure rate

    # Query registers (read)
    RD_IDN = "*IDN?"         # Get device ID
    RD_FUNCTION = "FUNC?"    # Get current function
    RD_RANGE = "RANGE?"       # Get current range
    RD_MEASURE = "MEAS?"     # Measure with current settings
    RD_FETCH = "FETC?"       # Fetch latest measurement
    RD_VALUE = "VAL?"        # Get displayed value
    RD_RATE = "RATE?"         # Get meaure rate

    # Measurement functions
    FUNC_VDC = "VOLT:DC"     # DC Voltage
    FUNC_VAC = "VOLT:AC"     # AC Voltage
    FUNC_IDC = "CURR:DC"     # DC Current
    FUNC_IAC = "CURR:AC"     # AC Current
    FUNC_RES = "RES"         # Resistance
    FUNC_CONT = "CONT"       # Continuity
    FUNC_DIODE = "DIOD"      # Diode
    FUNC_CAP = "CAP"         # Capacitance
    FUNC_FREQ = "FREQ"       # Frequency
    FUNC_TEMP = "TEMP"       # Temperature

    # Device limits and ranges
    RATES = {"4Hz": "L", "16Hz": "M", "65Hz": "F"}  # Sample rate
    VOLT_DC_RANGES = ["None", "0.05", "0.5", "5", "50", "500", "1000"]  # V
    VOLT_AC_RANGES = ["None", "0.05", "0.5", "5", "50", "500", "750"]  # V
    CURR_DC_RANGES = ["AUTO", "0.01", "0.1", "1", "10"]         # A #TODO fix per https://files.owon.com.cn/software/Application/XDM1000_Digital_Multimeter_Programming_Manual.pdf
    CURR_AC_RANGES = ["AUTO", "0.01", "0.1", "1", "10"]         # A #TODO fix per https://files.owon.com.cn/software/Application/XDM1000_Digital_Multimeter_Programming_Manual.pdf
    RES_RANGES = ["AUTO", "100", "1000", "10000", "100000", "1000000", "10000000"]  # Ohm #TODO fix per https://files.owon.com.cn/software/Application/XDM1000_Digital_Multimeter_Programming_Manual.pdf
    CAP_RANGES = ["AUTO", "1E-9", "10E-9", "100E-9", "1E-6", "10E-6", "100E-6", "1E-3"]  # F #TODO fix per https://files.owon.com.cn/software/Application/XDM1000_Digital_Multimeter_Programming_Manual.pdf

    current_range = None
    current_rate = None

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
    
    def _round_sig_figs_format(self, num, range_val, sig_figs):
        if num == 0:
            return 0
        
        # Calculate decimal places based on the range value
        if range_val == 0:
            raise ValueError("Range value cannot be zero")
        
        # Determine the order of magnitude of the range value
        range_magnitude = int(np.floor(np.log10(abs(range_val))))
        
        # Calculate decimal places needed for 5 sig figs based on the range
        decimal_places = sig_figs - 1 - range_magnitude
        
        # Format the number with the calculated decimal places
        return float(f"{num:.{decimal_places}f}")

    # ===== Raw SCPI communication methods =====

    def send_command(self, cmd):
        """
        Send SCPI command to the multimeter

        Args:
            cmd (str): SCPI command string
        """
        cmd = cmd.strip() + "\n"
        self.instrument.serial.write(cmd.encode())
        time.sleep(0.1)  # Allow device to process command
        self.logger.debug(f"Sent command: {cmd.strip()}")

    def query(self, cmd):
        """
        Send query and return response

        Args:
            cmd (str): SCPI query command string

        Returns:
            str: Response from device
        """
        self.send_command(cmd)
        time.sleep(0.1)  # Allow device to respond
        response = self.instrument.serial.read(self.instrument.serial.in_waiting or 1)

        if not response:
            time.sleep(0.2)  # Try again with longer wait
            response = self.instrument.serial.read(self.instrument.serial.in_waiting or 1)

        response_str = response.decode('utf-8').strip()
        self.logger.debug(f"Query: {cmd.strip()}, Response: {response_str}")
        return response_str

    # ===== Device information =====

    def get_identity(self):
        """
        Get device identification string

        Returns:
            str: Device identification string
        """
        return self.query(self.RD_IDN)

    # ===== Function settings =====

    def set_function(self, function_type):
        """
        Set the measurement function

        Args:
            function_type (str): Measurement function (use FUNC_* constants)

        Returns:
            bool: True if successful
        """
        self.send_command(f"{self.WR_FUNCTION} {function_type}")
        self.logger.info(f"Set function: {function_type}")
        return True

    def get_function(self):
        """
        Get current measurement function

        Returns:
            str: Current function
        """
        return self.query(self.RD_FUNCTION)

    # TODO might want to validate that the range was actually set. Might want to do this for all setters
    def set_range(self, range_value):
        """
        Set the measurement range

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            bool: True if successful
        """
        if isinstance(range_value, str):
            range_int = self.VOLT_DC_RANGES.index(range_value)
        else:
            raise TypeError

        self.current_range = float(range_value)
        self.send_command(f"{self.WR_RANGE} {range_int}")
        self.logger.info(f"Set range: {range_value}")
        return True

    def set_rate(self, rate_value):
        """
        Set the measurement range

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            bool: True if successful
        """
        rate_hz = None
        for key, value in self.RATES.items():
            if value == rate_value:
                rate_hz = key
                break
        self.send_command(f"{self.WR_RATE} {rate_value}")
        self.logger.info(f"Set rate to: {rate_value} ({rate_hz})")
        return True

    def set_autorange(self, enable=True):
        """
        Enable or disable autorange

        Args:
            enable (bool): True to enable autorange, False to disable

        Returns:
            bool: True if successful
        """
        self.send_command(f"{self.WR_AUTO} {'ON' if enable else 'OFF'}")
        self.logger.info(f"Set autorange: {'ON' if enable else 'OFF'}")
        return True

    def get_range(self):
        """
        Get current range setting

        Returns:
            str: Current range setting
        """
        range = self.query(self.RD_RANGE)
        multiplier = 1
        if 'm' in range:
            multiplier = 0.001
        self.current_range = float(range.split()[0])*multiplier
        return self.current_range

    def get_rate(self):
        """
        Get current rate setting

        Returns:
            str: Current rate setting
        """
        rate = self.query(self.RD_RATE)
        self.current_rate = rate
        return rate

    # ===== Measurement methods =====

    def measure(self):
        """
        Perform a measurement with current settings

        Returns:
            float: Measured value
        """
        response = self.query(self.RD_MEASURE)

        try:
            raw_value = float(response)
            adjusted_value = self._round_sig_figs_format(num=raw_value, range_val=self.current_range, sig_figs=self.sig_figs)
            self.logger.debug(f"Range: {self.current_range}, Raw measurement: {raw_value}, Precision-limited measurement: {adjusted_value}")
            return adjusted_value
        except ValueError:
            self.logger.error(f"Invalid measurement range or response: {self.current_range}, {response}")
            return None

    def fetch(self):
        """
        Fetch the latest measurement without triggering a new one

        Returns:
            float: Latest measured value
        """
        response = self.query(self.RD_FETCH)
        try:
            return float(response)
        except ValueError:
            self.logger.error(f"Invalid fetch response: {response}")
            return None

    def get_value(self):
        """
        Get the value currently displayed on the multimeter

        Returns:
            float: Current displayed value
        """
        response = self.query(self.RD_VALUE)
        try:
            return float(response)
        except ValueError:
            self.logger.error(f"Invalid value response: {response}")
            return None

    # ===== Convenience measurement methods =====

    def measure_voltage_dc(self, range_value="AUTO"):
        """
        Measure DC voltage

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            float: Measured DC voltage in volts
        """
        self.set_function(self.FUNC_VDC)
        self.set_range(range_value)
        time.sleep(1)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Measured DC Voltage: {value}V")
        return value

    def measure_voltage_ac(self, range_value="AUTO"):
        """
        Measure AC voltage

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            float: Measured AC voltage in volts
        """
        self.set_function(self.FUNC_VAC)
        self.set_range(range_value)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Measured AC Voltage: {value}V")
        return value

    def measure_current_dc(self, range_value="AUTO"):
        """
        Measure DC current

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            float: Measured DC current in amperes
        """
        self.set_function(self.FUNC_IDC)
        self.set_range(range_value)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Measured DC Current: {value}A")
        return value

    def measure_current_ac(self, range_value="AUTO"):
        """
        Measure AC current

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            float: Measured AC current in amperes
        """
        self.set_function(self.FUNC_IAC)
        self.set_range(range_value)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Measured AC Current: {value}A")
        return value

    def measure_resistance(self, range_value="AUTO"):
        """
        Measure resistance

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            float: Measured resistance in ohms
        """
        self.set_function(self.FUNC_RES)
        self.set_range(range_value)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Measured Resistance: {value}Ω")
        return value

    def measure_continuity(self):
        """
        Perform continuity test

        Returns:
            bool: True if continuity detected, False otherwise
        """
        self.set_function(self.FUNC_CONT)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        is_continuous = value < 50  # Typically continuity is detected below 50 ohms
        self.logger.info(f"Continuity test: {'Continuous' if is_continuous else 'Open'}")
        return is_continuous

    def measure_diode(self):
        """
        Perform diode test

        Returns:
            float: Diode forward voltage in volts
        """
        self.set_function(self.FUNC_DIODE)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Diode test: {value}V")
        return value

    def measure_capacitance(self, range_value="AUTO"):
        """
        Measure capacitance

        Args:
            range_value (str): Range value or "AUTO" for autorange

        Returns:
            float: Measured capacitance in farads
        """
        self.set_function(self.FUNC_CAP)
        self.set_range(range_value)
        time.sleep(0.5)  # Capacitance measurement needs more time
        value = self.measure()
        self.logger.info(f"Measured Capacitance: {value}F")
        return value

    def measure_frequency(self):
        """
        Measure frequency

        Returns:
            float: Measured frequency in hertz
        """
        self.set_function(self.FUNC_FREQ)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Measured Frequency: {value}Hz")
        return value

    def measure_temperature(self):
        """
        Measure temperature

        Returns:
            float: Measured temperature in degrees Celsius
        """
        self.set_function(self.FUNC_TEMP)
        time.sleep(0.2)  # Allow for settling
        value = self.measure()
        self.logger.info(f"Measured Temperature: {value}°C")
        return value

    # ===== Device settings =====

    def reset(self):
        """
        Reset multimeter to default settings

        Returns:
            bool: True if successful
        """
        self.send_command(self.WR_RESET)
        time.sleep(1)  # Give device time to reset
        self.logger.info("Device reset to default settings")
        return True

    def set_relative_mode(self, enable=True):
        """
        Enable or disable relative mode

        Args:
            enable (bool): True to enable relative mode, False to disable

        Returns:
            bool: True if successful
        """
        self.send_command(f"{self.WR_REL} {'ON' if enable else 'OFF'}")
        self.logger.info(f"Set relative mode: {'ON' if enable else 'OFF'}")
        return True

    def set_hold_mode(self, enable=True):
        """
        Enable or disable data hold mode

        Args:
            enable (bool): True to enable hold mode, False to disable

        Returns:
            bool: True if successful
        """
        self.send_command(f"{self.WR_HOLD} {'ON' if enable else 'OFF'}")
        self.logger.info(f"Set hold mode: {'ON' if enable else 'OFF'}")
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
    logger = logging.getLogger("multimeter_test")
    logger.setLevel(logging.DEBUG)
    handler = logging.StreamHandler()
    handler.setFormatter(CustomFormatter())
    logger.addHandler(handler)

    # Scan for device
    port_scanner = PortScan()
    port_scanner.scan()
    multimeter_device_path = port_scanner.get_device_by_pid(24577)  # Replace with actual PID for XDM2041

    # Create multimeter object
    try:
        dmm = OWONXDM2041(multimeter_device_path, logger)

        # Print device information
        print(f"Connected to: {dmm.identity}")

        # Set rate
        dmm.set_rate(dmm.RATES["65Hz"])
        dmm.set_range(range_value="5")

        # Measure DC voltage
        voltage = dmm.measure_voltage_dc(range_value="5")
        print(f"DC Voltage: {voltage}V")
        dmm.get_range()
        dmm.get_rate()

        # # Measure resistance
        # resistance = dmm.measure_resistance()
        # print(f"Resistance: {resistance}Ω")

        # # Measure continuity
        # continuity = dmm.measure_continuity()
        # print(f"Continuity: {'Present' if continuity else 'Not present'}")

        # # Measure temperature
        # temperature = dmm.measure_temperature()
        # print(f"Temperature: {temperature}°C")

    except Exception as e:
        print(f"Error: {str(e)}")
