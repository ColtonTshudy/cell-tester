#!/usr/bin/env python3
import serial
import glob
import time

def scan_for_scpi_devices():
    """
    Scan /dev/ttyUSB* devices for SCPI-compatible instruments by
    sending the *IDN? command and checking for valid responses.
    """
    # Find all ttyUSB devices
    usb_devices = sorted(glob.glob('/dev/ttyUSB*'))
    
    if not usb_devices:
        print("No /dev/ttyUSB devices found. Check USB connections.")
        return
    
    print(f"Found {len(usb_devices)} USB devices to scan: {', '.join(usb_devices)}")
    
    # Common serial parameters for SCPI devices
    # Note: Some devices may use different settings
    baud_rates = [9600, 115200, 19200, 38400, 57600]
    
    scpi_devices = []
    
    # Try each device with different baud rates
    for device in usb_devices:
        print(f"\nTesting {device}...")
        device_found = False
        
        for baud in baud_rates:
            print(f"  Trying baud rate {baud}...", end=" ")
            
            try:
                # Open serial connection with a short timeout
                with serial.Serial(device, baud, timeout=1) as ser:
                    # Clear any pending data
                    ser.reset_input_buffer()
                    ser.reset_output_buffer()
                    
                    # Send SCPI identification query with proper termination
                    ser.write(b"*IDN?\n")
                    
                    # Wait a moment for device to respond
                    time.sleep(0.2)
                    
                    # Read response
                    response = ser.read(ser.in_waiting or 1)
                    
                    # Try reading more if needed (some devices are slow)
                    if not response:
                        time.sleep(0.5)
                        response = ser.read(ser.in_waiting or 1)
                    
                    # Process response
                    if response:
                        try:
                            response_str = response.decode('utf-8').strip()
                            if response_str and not response_str.startswith("ERROR"):
                                print(f"SUCCESS! SCPI device found!")
                                print(f"  Response: {response_str}")
                                scpi_devices.append((device, baud, response_str))
                                device_found = True
                                break
                            else:
                                print("No valid response")
                        except UnicodeDecodeError:
                            print("Received non-text response")
                    else:
                        print("No response")
                        
            except serial.SerialException as e:
                print(f"Error: {str(e)}")
            except Exception as e:
                print(f"Unexpected error: {str(e)}")
        
        if not device_found:
            print(f"  No SCPI device detected at {device}")
    
    # Summary of findings
    if scpi_devices:
        print("\n=== SCPI Devices Found ===")
        for device, baud, response in scpi_devices:
            print(f"Device: {device}, Baud Rate: {baud}")
            print(f"Identification: {response}")
    else:
        print("\nNo SCPI devices were found.")
        print("Troubleshooting tips:")
        print("1. Ensure devices are properly connected and powered on")
        print("2. Check if devices require different baud rates or communication parameters")
        print("3. Some devices might need specific initialization commands before responding")
        print("4. Verify that you have permission to access the serial ports (try running as sudo)")

if __name__ == "__main__":
    scan_for_scpi_devices()