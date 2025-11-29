from Phidget22.Phidget import *
from Phidget22.Devices.TemperatureSensor import *
import time
import logging

from colorama import just_fix_windows_console
just_fix_windows_console()

class Phidget:
	"""
	Class to control Phidget devices connected to USB VINT hub 
	"""

	hub_serial_number = 745906
	thermocouple_port = 4
	thermocouple_channel_settings = {
		0: "aluminum",
		1: "ambient",
		2: "cell",
		# 4: "phidget"
	}

	def __init__(self, logger=None):
		self.logger = logger or logging.getLogger(__name__)
		self.thermocouple_channels = self._setup_thermocouples()
		self._set_max_rate_thermocouples()

	def _setup_thermocouples(self):
		'''
		Initialize channels based on settings defined in class variable above
		'''
		timeout = 1000 # ms timeout for connecting to channels

		channels = {}
		for channel_index, channel_name in self.thermocouple_channel_settings.items():
			ch = TemperatureSensor() # Create channel object
			ch.setHubPort(self.thermocouple_port) # Set which hub port the phidget is connected to
			ch.setDeviceSerialNumber(self.hub_serial_number) # Set hub serial number
			ch.setChannel(channel_index) # Set addressing parameters to specify which channel to open
			ch.openWaitForAttachment(timeout) # Establish connection to thermocouple channels

			channels.update({channel_name: ch}) # Add channel to dictionary of channels
			self.logger.debug(f"Opened thermocouple: {channel_index}, {channel_name}")

		self.logger.info(f"Connected to {len(channels)} thermocouples on Hub {self.hub_serial_number}, port {self.thermocouple_port}")


		return channels
	
	def _set_max_rate_thermocouples(self):
		'''
		Set the thermocouples channels to their maximum data rate
		'''
		# Ask for data rates
		rates_str = ""
		rates = {}
		for name, channel in self.thermocouple_channels.items():
			rate = channel.getMaxDataRate()
			rates.update({name: rate})
			channel.setDataRate(rate)
			rates_str += f"{rate} Hz, " 
		self.logger.info(f"Thermocouple data rates set to: {rates}")

	def measure_thermocouples(self):
		'''
		Return a dictionary of the most recently measured thermocouple values
		'''
		self.logger.debug(f"Measuring all {len(self.thermocouple_channels)} thermocouples...")
		temperature_str = ""
		temperatures = {}
		for name, channel in self.thermocouple_channels.items():
			temperature = channel.getTemperature()
			temperatures.update({name: temperature})
			temperature_str += f"{name}: {temperature} °C, " 

		self.logger.info(f"Measured thermocouples: {temperatures}")
		return temperatures

	def _close_thermocouples(self):
		'''
		Close thermocouple channels
		'''
		for _, channel in self.thermocouple_channels.items():
			channel.close()
		self.logger.info(f"Closed {len(self.thermocouple_channels)} thermocouples on Hub {self.hub_serial_number}, port {self.thermocouple_port}")

	def close(self):
		'''
		Close all open phidgets, should be executed on exit
		'''
		self._close_thermocouples()
		

if __name__ == "__main__":
	from utilities.serial_scan import PortScan
	from logger_custom import CustomFormatter
	
	# Set up a logger
	logger = logging.getLogger("multimeter_test")
	logger.setLevel(logging.DEBUG)
	handler = logging.StreamHandler()
	handler.setFormatter(CustomFormatter())
	logger.addHandler(handler)

	phidget = Phidget(logger)

	try:
		while(1):
			phidget.measure_thermocouples()
			time.sleep(1)
	finally:
		phidget.close()