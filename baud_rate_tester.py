import os
import time
import glob
import serial

# Common baud rates to test
BAUD_RATES = [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200]

# Test data to send (simple request that might get a response on many devices)
TEST_DATA = b'\r\n'  # Carriage return and line feed

def test_baud_rate(port, baud_rate, timeout=0.5):
    """Test if a port responds at a specific baud rate."""
    try:
        # Open the port with the current baud rate
        ser = serial.Serial(
            port=port,
            baudrate=baud_rate,
            bytesize=8,
            parity='E',
            stopbits=1,
            timeout=timeout
        )
        
        # Clear any existing data
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        
        # Write test data
        ser.write(TEST_DATA)
        time.sleep(0.1)  # Give device time to respond
        
        # Read response
        response = ser.read(32)  # Read up to 32 bytes
        
        # Close the port
        ser.close()
        
        # Check if we got any response
        if response:
            return True, response
        return False, None
        
    except (serial.SerialException, OSError) as e:
        return False, str(e)

def find_usb_serial_ports():
    """Find all /dev/ttyUSB* devices."""
    return glob.glob('/dev/ttyUSB*')

def baud_rate_detector():
    """Detect baud rates for all USB serial devices."""
    ports = find_usb_serial_ports()
    
    if not ports:
        print("No USB serial devices found.")
        return
    
    print(f"Found {len(ports)} USB serial device(s).")
    
    for port in ports:
        print(f"\nTesting port: {port}")
        
        # Check if we have permission to access this port
        if not os.access(port, os.R_OK | os.W_OK):
            print(f"  Error: No permission to access {port}")
            print("  Try running with sudo or add your user to the dialout group:")
            print("  sudo usermod -a -G dialout $USER")
            continue
            
        successful_bauds = []
        
        for baud in BAUD_RATES:
            print(f"  Testing baud rate {baud}...", end="", flush=True)
            success, response = test_baud_rate(port, baud)
            
            if success:
                print(" SUCCESS")
                if isinstance(response, bytes):
                    response_hex = response.hex()
                    response_str = response.decode('ascii', errors='replace')
                    print(f"  Response: {response_str}")
                    print(f"  Response (hex): {response_hex}")
                successful_bauds.append(baud)
            else:
                print(" No response")
        
        if successful_bauds:
            print(f"\n  {port} responded at these baud rates: {successful_bauds}")
            print(f"  Most likely baud rate: {successful_bauds[0]}")
        else:
            print(f"\n  {port} did not respond to any tested baud rates")

if __name__ == "__main__":
    print("USB Serial Port Baud Rate Detector")
    print("==================================")
    baud_rate_detector()