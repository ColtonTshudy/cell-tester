import time
import logging
from logger_custom import CustomFormatter
from scheduling.periodic_executor import PeriodicExecutor
from load import SOUSIM500
from supply import OWONSPE6102
from phidget import Phidget
from utilities.serial_scan import PortScan
from dmm2 import OWONXDM2041
import concurrent.futures
import os

class cell_tester():
    
    # Externally accessable variables
    measurements = 0 # number of measures... measured
    begin_timestamp = -1 # timestamp of when the test started
    initialized_timestamp = -1 # timestamp of when this class was initialized

    # Internally accessable variables
    _measure_timestep = 1 # seconds
    _last_measurement_time = 0 # holds the last time a measurement completed
    
    def __init__(self):
        # Stamp the time
        timestamp = time.localtime(time.time())
        self.initialized_timestamp = time.strftime("%Y-%m-%d_%H-%M-%S", timestamp) 

        # Device setups
        self.port_scanner = PortScan()
        self.logger = self._setup_logger()
        self.load = self.initialize_load()
        self.supply = self.initialize_supply()
        self.dmm = self.initialize_dmm()
        self.phidget = self.initialize_phidget()

        pass

    def _setup_logger(self):
        '''
        Makes a logger object to... log
        '''
        # Initialize logger
        logger = logging.getLogger("cell_tester")
        logger.setLevel(logging.DEBUG)

        # Console logger
        ch = logging.StreamHandler()
        ch.setLevel(logging.DEBUG)  
        ch.setFormatter(CustomFormatter())        

        # File logger
        file_path = os.path.dirname(os.path.realpath(__file__))
        try:
            os.mkdir(f"{file_path}/logs")
        except FileExistsError:
            pass
        fh = logging.FileHandler(f"{file_path}/logs/celltest_{self.initialized_timestamp}.log")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(CustomFormatter())

        # Add handlers to logger
        logger.addHandler(ch)
        logger.addHandler(fh)

        return logger

    def initialize_load(self):
        '''
        Connects to the load (at a measely 9600 baud :[)
        '''
        self.port_scanner.scan()
        load_device_path = self.port_scanner.get_device_by_pid(8963)

        # Initialize the load object
        load = SOUSIM500(load_device_path, self.logger)
        return load

    def initialize_supply(self):
        '''
        Connects to the supply
        '''
        self.port_scanner.scan()
        supply_device_path = self.port_scanner.get_device_by_pid(29987)

        # Initialize the supply object
        supply = OWONSPE6102(supply_device_path, self.logger)
        return supply
    
    def initialize_dmm(self):
        '''
        Connects to the DMM, asks for DC voltage mode, 0-5V range, fast (65Hz) sample rate
        '''
        self.port_scanner.scan()
        dmm_device_path = self.port_scanner.get_device_by_pid(24577)

        # Initialize the dmm object
        dmm = OWONXDM2041(dmm_device_path, self.logger)

        # Set up for high-speed DC Voltage measurements
        dmm.set_mode(mode="VOLT:DC", range=3, rate="F")

        return dmm
    
    def initialize_phidget(self):
        '''
        Connects to Phidget
        '''
        phidget = Phidget(self.logger)
        return phidget
    
    def measure(self):
        '''
        Measures all devices
        '''
        if time.time() - self._last_measurement_time > self._measure_timestep:
            self._last_measurement_time = time.time() # reset the timer here, so we don't lose time

            with concurrent.futures.ThreadPoolExecutor() as executor:

                task_measure_temperature = executor.submit(self.phidget.measure_thermocouples)
                task_measure_load = executor.submit(self.load.get_measured_values)
                task_measure_supply = executor.submit(self.supply.get_measured_values) 
                task_measure_dmm = executor.submit(self.dmm.measure)
                
                # Wait for all to complete and get results
                temperature_measurement = task_measure_temperature.result()
                load_measurement = task_measure_load.result()
                supply_measurement = task_measure_supply.result()
                dmm_measurement = task_measure_dmm.result()
                
                print(f"DMM:    {dmm_measurement}")
                print(f"Supply: {supply_measurement}")
                print(f"Load:   {load_measurement}")
                print(f"Phidget: {temperature_measurement}")
            
            self.measurements += 1

            return {"load": load_measurement, "supply": supply_measurement, "dmm": dmm_measurement}

        return None
    
    def begin(self):
        '''
        Starts the test
        '''
        self.supply.set_voltage(4.2)
        self.supply.set_current(10)
        self.supply.output_on()
        # eventually enable relay here
        self.begin_timestamp = time.time()
        
    def conclude(self):
        '''
        Stops the test
        '''
        self.supply.output_off()
        self.load.set_output(False)
        old_measurements = self.measurements
        while(old_measurements + 1 >= self.measurements):
            test.measure()

if __name__ == "__main__":
    test = cell_tester()

    try:
        test.begin()
        # while(test.measurements < 10):
        while(1):
            test.measure()
    finally:
        test.conclude()
