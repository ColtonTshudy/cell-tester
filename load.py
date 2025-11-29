import minimalmodbus
import serial
import time
import logging

from colorama import just_fix_windows_console
just_fix_windows_console()


class SOUSIM500:
    # HOLDING REGISTERS
    FC_HLD_READ = 0x3        # Read holding registers
    FC_HLD_WRITE = 0x6  # Write single holding register

    HLD_SLAVE_ADDRESS = 0x0000
    HLD_MODE = 0x0001
    HLD_OUTPUT_ENABLE = 0x0002
    HLD_VOLTAGE_VALUE = 0x0003
    HLD_CURRENT_VALUE = 0x0004
    HLD_CONSTANT_POWER_VALUE = 0x0005
    HLD_RESISTANCE_VALUE = 0x0006
    HLD_UTILITY = 0x0007
    HLD_BAUD_RATE = 0x0008
    HLD_CALIBRATION_MEASURED_VOLTAGE = 0x0009
    HLD_CALIBRATION_TEST_VOLTAGE = 0x0010
    HLD_CALIBRATION_TEST_CURRENT = 0x0011
    HLD_CALIBRATION_OUTPUT_CURRENT = 0x0012

    # INPUT REGISTERS
    FC_INP = 0x4        # Read input registers
    INP_SLAVE_ADDRESS = 0x0000
    INP_MODE = 0x0001
    INP_OUTPUT_ENABLED = 0x0002
    INP_TEMPERATURE_PROBE = 0x0003
    INP_CPU_TEMPERATURE = 0x0004
    INP_DVM_VOLTAGE = 0x0005
    INP_TEST_VOLTAGE = 0x0006
    INP_TEST_CURRENT = 0x0007
    INP_TEST_POWER = 0x0008
    INP_TEST_RESISTANCE = 0x0009
    INP_TEST_CAPACITY = 0x0010
    INP_TEST_WATT_HOUR = 0x0011
    INP_RUNNING_TIME = 0x0012

    # Simplified mode mapping - index matches the mode number
    MODE_MAP = ["CV", "CC", "CW", "CR", "CV+CC", "Dynamic"]

    def __init__(self, device_path, logger=None):
        '''Initialize load tester with auto baud rate detection'''
        self.device_path = device_path
        self.slave_address = 1  # Fixed to address 1

        # Set up logger
        self.logger = logger or logging.getLogger(__name__)

        self.instrument = self._scan_baudrates()

    def _scan_baudrates(self):
        '''Auto-detect instrument by trying common baud rates using fixed address 1'''
        instr = None
        baud_rates = [19200, 9600, 4800, 115200, 38400]  # Most common first

        for baud_rate in baud_rates:
            self.logger.info(f"Trying {baud_rate} baud...")

            try:
                # Create and configure instrument with fixed address 1
                instr = minimalmodbus.Instrument(self.device_path, self.slave_address)
                instr.serial.baudrate = baud_rate
                instr.serial.bytesize = 8
                instr.serial.parity = serial.PARITY_NONE
                instr.serial.stopbits = 1
                instr.serial.timeout = 0.3  # Short timeout for scanning
                instr.mode = minimalmodbus.MODE_RTU

                # Try reading slave address (input register first)
                try:
                    instr.read_register(self.INP_SLAVE_ADDRESS, 0, self.FC_INP)  # try communicating
                    self.logger.info(f"Success! Connected at {baud_rate} baud")
                    instr.serial.timeout = 1.0  # Longer timeout for normal operation
                    return instr
                except Exception:
                    # Try holding registers if input registers failed
                    try:
                        instr.read_register(self.HLD_SLAVE_ADDRESS, 0, self.FC_HLD_READ)  # try communicating
                        self.logger.info(f"Success! Connected at {baud_rate} baud")
                        instr.serial.timeout = 1.0  # Longer timeout for normal operation
                        return instr
                    except Exception:
                        continue
            except Exception:
                continue

        self.logger.warning("Auto-detection failed.")
        return instr

    def get_mode(self):
        '''Get the current measurement mode as a string (CV, CC, etc.)'''
        mode_num = self.instrument.read_register(self.INP_MODE, 0, self.FC_INP, False)
        if 0 <= mode_num < len(self.MODE_MAP):
            return self.MODE_MAP[mode_num]
        else:
            self.logger.warning(f"Unknown mode number: {mode_num}")
            return f"Unknown mode ({mode_num})"

    def get_setpoint(self):
        '''
        Get the current setpoint value based on the active mode

        Returns:
            tuple: (mode_string, setpoint_value)
        '''
        # Get the current mode
        mode_num = self.instrument.read_register(self.INP_MODE, 0, self.FC_INP, False)

        # Get mode string
        if 0 <= mode_num < len(self.MODE_MAP):
            mode_str = self.MODE_MAP[mode_num]
        else:
            self.logger.warning(f"Unknown mode number: {mode_num}")
            mode_str = f"Unknown mode ({mode_num})"

        # Based on the mode, read the corresponding setpoint
        if mode_num == 0:  # CV
            setpoint = self.instrument.read_register(self.HLD_VOLTAGE_VALUE, 2, self.FC_HLD_READ)
            unit = "V"
        elif mode_num == 1:  # CC
            setpoint = self.instrument.read_register(self.HLD_CURRENT_VALUE, 3, self.FC_HLD_READ)
            unit = "A"
        elif mode_num == 2:  # CW
            setpoint = self.instrument.read_register(self.HLD_CONSTANT_POWER_VALUE, 2, self.FC_HLD_READ)
            unit = "W"
        elif mode_num == 3:  # CR
            setpoint = self.instrument.read_register(self.HLD_RESISTANCE_VALUE, 1, self.FC_HLD_READ)
            unit = "Ω"
        elif mode_num == 4:  # CV+CC
            voltage = self.instrument.read_register(self.HLD_VOLTAGE_VALUE, 2, self.FC_HLD_READ)
            current = self.instrument.read_register(self.HLD_CURRENT_VALUE, 3, self.FC_HLD_READ)
            return dict(mode_num=mode_num, mode_str=mode_str, voltage=voltage, current=current)
        else:
            setpoint = 0
            unit = ""

        if mode_num != 4:  # For all modes except CV+CC
            return dict(mode_num=mode_num, mode_str=mode_str, setpoint=setpoint, unit=unit)

    def set_mode(self, mode_str, setpoint):
        '''
        Set the measurement mode and its associated setpoint

        Args:
            mode_str (str): Mode as string ("CV", "CC", "CW", "CR", "CV+CC")
            setpoint (float or tuple): For CV+CC, provide (voltage, current) tuple
        '''
        # Normalize mode string to uppercase
        mode_str = mode_str.upper()

        # Convert mode string to mode number
        try:
            mode_num = self.MODE_MAP.index(mode_str)
        except ValueError:
            self.logger.error(f"Invalid mode: {mode_str}. Valid modes: {', '.join(self.MODE_MAP)}")
            return

        # Set the mode using function code 0x6 for writing
        self.instrument.write_register(self.HLD_MODE, mode_num, 0, self.FC_HLD_WRITE, False)

        # Set the appropriate setpoint based on mode
        if mode_str == "CV":
            self.instrument.write_register(self.HLD_VOLTAGE_VALUE, setpoint, 2, self.FC_HLD_WRITE)
            self.logger.info(f"Mode set to CV with voltage setpoint: {setpoint}V")

        elif mode_str == "CC":
            self.instrument.write_register(self.HLD_CURRENT_VALUE, setpoint, 3, self.FC_HLD_WRITE)
            self.logger.info(f"Mode set to CC with current setpoint: {setpoint}A")

        elif mode_str == "CW":
            self.instrument.write_register(self.HLD_CONSTANT_POWER_VALUE, setpoint, 2, self.FC_HLD_WRITE)
            self.logger.info(f"Mode set to CW with power setpoint: {setpoint}W")

        elif mode_str == "CR":
            self.instrument.write_register(self.HLD_RESISTANCE_VALUE, setpoint, 1, self.FC_HLD_WRITE)
            self.logger.info(f"Mode set to CR with resistance setpoint: {setpoint}Ω")

        elif mode_str == "CV+CC":
            if isinstance(setpoint, tuple) and len(setpoint) == 2:
                voltage, current = setpoint
                self.instrument.write_register(self.HLD_VOLTAGE_VALUE, voltage, 2, self.FC_HLD_WRITE)
                self.instrument.write_register(self.HLD_CURRENT_VALUE, current, 3, self.FC_HLD_WRITE)
                self.logger.info(f"Mode set to CV+CC with voltage: {voltage}V, current: {current}A")
            else:
                self.logger.error("CV+CC mode requires a tuple of (voltage, current)")

    def get_measured_values(self):
        '''
        Get the actual measured values (voltage, current, power, resistance)

        Returns:
            dict: Dictionary of measured values
        '''
        self.logger.debug(f"Started measurement...")
        
        entry_time = time.time()
        voltage = self.instrument.read_register(self.INP_TEST_VOLTAGE, 2, self.FC_INP)
        self.logger.debug(f"Got reply in {time.time() - entry_time} seconds")
        
        entry_time = time.time()
        current = self.instrument.read_register(self.INP_TEST_CURRENT, 3, self.FC_INP)
        self.logger.debug(f"Got reply in {time.time() - entry_time} seconds")

        entry_time = time.time()
        power = self.instrument.read_register(self.INP_TEST_POWER, 2, self.FC_INP)
        self.logger.debug(f"Got reply in {time.time() - entry_time} seconds")

        entry_time = time.time()
        resistance = self.instrument.read_register(self.INP_TEST_RESISTANCE, 1, self.FC_INP)
        self.logger.debug(f"Got reply in {time.time() - entry_time} seconds")
        
        measurements = {
            "voltage": voltage,
            "current": current,
            "power": power,
            "resistance": resistance
        }

        self.logger.info(f"Measured: {measurements}")

        return measurements

    def set_output(self, state):
        '''Turn output on/off (True=ON, False=OFF)'''
        state_val = 1 if state else 0
        self.instrument.write_register(self.HLD_OUTPUT_ENABLE, state_val, 0, self.FC_HLD_WRITE, False)
        self.instrument.write_register(self.HLD_UTILITY, state_val, 0, self.FC_HLD_WRITE, False)
        self.logger.info(f"Output {'enabled' if state else 'disabled'}")

    # def save_settings(self):
    #     '''Save calibrations settings to device memory'''
    #     self.instrument.write_register(self.HLD_UTILITY, 120, 0, self.FC_HLD_WRITE, False)
    #     failed = self.instrument.read_register(self.HLD_UTILITY, 0, self.FC_HLD_READ, False)
    #     if not failed:
    #         self.logger.info("Settings saved to device memory (UTILITY register = {failed})")
    #     else:
    #         self.logger.error("Settings failed to save! (UTILITY register = {failed})")

    def set_dynamic_mode(self, rise_time, fall_time):
        '''Sets rise and fall time in mA/us'''

        # Housekeeping (disable output, then set mode to dynamic)
        self.set_output(0)
        self.instrument.write_register(self.HLD_MODE, 5, 0, self.FC_HLD_WRITE, False)

        # Set parameters
        self.instrument.write_register(self.HLD_OUTPUT_ENABLE, rise_time, 0, self.FC_HLD_WRITE, False)
        self.instrument.write_register(self.HLD_UTILITY, 65529, 0, self.FC_HLD_WRITE, False)
        self.instrument.write_register(self.HLD_OUTPUT_ENABLE, fall_time, 0, self.FC_HLD_WRITE, False)
        self.instrument.write_register(self.HLD_UTILITY, 65530, 0, self.FC_HLD_WRITE, False)
        self.logger.info(f"Set current rise time to ")

    # TODO broken. does not save baudrate for some reason
    def set_baudrate(self, new_baud_rate):
        '''
        Set the communication baud rate.
        ALlowed values: 600, 1200, 2400, 4800, 7200, 9600, 14400, 19200, 38400, 43000, 56000, 57600, 76800, 115200, 128000, 256000
        '''
        self.instrument.write_register(self.HLD_BAUD_RATE, new_baud_rate, 0, self.FC_HLD_WRITE, False)
        self.get_baud_rate()

        self.logger.info(f"Baud rate set to {new_baud_rate} at next save")

        self.instrument.write_register(self.HLD_UTILITY, 120, 0, self.FC_HLD_WRITE, False)
        time.sleep(1)
        self.instrument = self._scan_baudrates()
        self.get_baud_rate()

    def get_baud_rate(self):
        '''Read the new baud rate value register. Will read 0 unless explicitely set and after saving.'''
        baud_rate = self.instrument.read_register(0x0008, 0, self.FC_HLD_READ, False)
        self.logger.info(f"Baud rate is currently {baud_rate}")
        return baud_rate


if __name__ == "__main__":
    from utilities.serial_scan import PortScan
    from logger_custom import CustomFormatter

    port_scanner = PortScan()
    port_scanner.scan()
    load_device_path = port_scanner.get_device_by_pid(8963)

    # Set up a logger
    logger = logging.getLogger("load_test")
    logger.setLevel(logging.DEBUG)
    handler = logging.StreamHandler()
    handler.setFormatter(CustomFormatter())
    logger.addHandler(handler)

    # Initialize the load object
    load = SOUSIM500(load_device_path, logger)

    # load.set_baudrate(19200) # doesn't work

    # SET TO CURRENT MODE
    mode = load.get_setpoint()
    print(mode)
    # print(f"Current mode: {mode.mode_str}, Setpoint: {1}")

    # MEASURE BEFORE ENABLE
    measurements = load.get_measured_values()
    print()

    load.set_mode("CC", 1.5)
    load.set_output(True)

    time.sleep(1)

    measurements = load.get_measured_values()
    print()

    # Turn off output
    load.set_output(False)

    time.sleep(1)

    measurements = load.get_measured_values()
    print()
