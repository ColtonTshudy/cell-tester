#!/usr/bin/env python3
import serial
import serial.tools.list_ports
import minimalmodbus
import time
import sys

def scan_usb_ports_for_modbus():
    """
    Scan all USB serial ports for Modbus RTU devices.
    """
    print("Scanning USB ports for Modbus RTU devices...")
    
    # Get list of available serial ports
    available_ports = list(serial.tools.list_ports.comports())
    
    if not available_ports:
        print("No serial ports found. Please check your USB connections.")
        return
    
    print(f"Found {len(available_ports)} serial ports:")
    
    # Display found ports
    for i, port in enumerate(available_ports):
        print(f"{i+1}. {port.device} - {port.description}")
    
    results = []
    
    # Test each port for Modbus RTU devices
    for port in available_ports:
        port_name = port.device
        print(f"\nScanning {port_name} ({port.description})...")
        
        # Try common Modbus settings
        baudrates = [9600, 19200, 38400, 57600, 115200]
        parities = ['N', 'E', 'O']
        
        for baudrate in baudrates:
            for parity in parities:
                print(f"  Testing: {baudrate} baud, {parity} parity...", end="")
                sys.stdout.flush()
                
                # Scan for devices with addresses 1-10
                for device_address in range(1, 11):
                    try:
                        # Configure minimal modbus for RTU
                        instrument = minimalmodbus.Instrument(port_name, device_address)
                        instrument.serial.baudrate = baudrate
                        instrument.serial.parity = parity
                        instrument.serial.bytesize = 8
                        instrument.serial.stopbits = 1
                        instrument.serial.timeout = 0.2  # Short timeout for quick scanning
                        instrument.mode = minimalmodbus.MODE_RTU
                        
                        # Try to read a register (common Modbus function)
                        try:
                            # Try to read holding register 0
                            value = instrument.read_register(0)
                            
                            # If successful, we've found a device
                            device_info = {
                                'port': port_name,
                                'description': port.description,
                                'baudrate': baudrate,
                                'parity': parity,
                                'address': device_address,
                                'register_0': value
                            }
                            results.append(device_info)
                            
                            print(f" FOUND DEVICE! Address: {device_address}, Register 0: {value}")
                            
                        except minimalmodbus.ModbusException:
                            # No response from this address
                            continue
                            
                    except Exception as e:
                        # Port might be busy or wrong settings
                        print(f" Error: {str(e)}")
                        break
                
                print(" Done")
    
    # Display results summary
    print("\n=== SCAN RESULTS ===")
    if results:
        print(f"Found {len(results)} Modbus RTU device(s):")
        for i, device in enumerate(results):
            print(f"\nDevice {i+1}:")
            print(f"  Port: {device['port']} ({device['description']})")
            print(f"  Settings: {device['baudrate']} baud, {device['parity']} parity")
            print(f"  Modbus Address: {device['address']}")
            print(f"  Register 0 Value: {device['register_0']}")
    else:
        print("No Modbus RTU devices found.")
    
    return results

if __name__ == "__main__":
    try:
        scan_usb_ports_for_modbus()
    except KeyboardInterrupt:
        print("\nScan aborted by user.")
    except Exception as e:
        print(f"\nError during scan: {str(e)}")