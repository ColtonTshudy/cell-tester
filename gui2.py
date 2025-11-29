import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import logging
from load import SOUSIM500
from utilities.serial_scan import PortScan
from logger_custom import CustomFormatter


class SOUSIM500GUI:
    def __init__(self, root):
        self.root = root
        self.root.title("SOUSIM500 Electronic Load Controller")
        self.root.geometry("800x600")
        self.root.resizable(True, True)
        
        # Initialize variables
        self.load_device = None
        self.is_connected = False
        self.is_monitoring = False
        self.monitor_thread = None
        
        # Status dots variables
        self.current_dot_index = 0  # Current dot position (0-7)
        self.dot_objects = []  # Canvas objects for the dots
        self.num_dots = 8
        
        # Refresh rate variable (in seconds)
        self.refresh_rate = 1.0  # Default 1 second
        
        # Set up logger
        self.logger = logging.getLogger("SOUSIM500_GUI")
        self.logger.setLevel(logging.INFO)
        handler = logging.StreamHandler()
        handler.setFormatter(CustomFormatter())
        self.logger.addHandler(handler)
        
        # Create GUI elements
        self.setup_gui()
        
        # Initialize status dots after GUI is created
        self.root.after(100, self.init_status_dots)  # Delay to ensure canvas is ready
        
        # Set initial SCPI controls state
        self.scpi_entry.config(state="disabled")
        self.scpi_send_btn.config(state="disabled")
        
        # Try to auto-connect on startup
        self.auto_connect()
    
    def setup_gui(self):
        """Create the main GUI layout"""
        # Main container with padding
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure grid weights for resizing
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        
        # Connection section
        self.create_connection_section(main_frame, 0)
        
        # Measurements section
        self.create_measurements_section(main_frame, 1)
        
        # Control section
        self.create_control_section(main_frame, 2)
        
        # Status section
        self.create_status_section(main_frame, 3)
        
    def create_connection_section(self, parent, row):
        """Create connection controls"""
        conn_frame = ttk.LabelFrame(parent, text="Connection", padding="5")
        conn_frame.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        
        # First row - Connection status and buttons
        status_frame = ttk.Frame(conn_frame)
        status_frame.grid(row=0, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 5))
        
        # Connection status
        self.conn_status_label = ttk.Label(status_frame, text="Status: Disconnected", foreground="red")
        self.conn_status_label.grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        
        # Connect/Disconnect buttons
        self.connect_btn = ttk.Button(status_frame, text="Connect", command=self.connect_device)
        self.connect_btn.grid(row=0, column=1, padx=5)
        
        self.disconnect_btn = ttk.Button(status_frame, text="Disconnect", command=self.disconnect_device, state="disabled")
        self.disconnect_btn.grid(row=0, column=2, padx=5)
        
        # Second row - Auto-refresh controls
        refresh_frame = ttk.Frame(conn_frame)
        refresh_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(5, 0))
        
        # Auto-refresh checkbox
        self.auto_refresh_var = tk.BooleanVar(value=True)
        self.auto_refresh_cb = ttk.Checkbutton(refresh_frame, text="Auto Refresh", 
                                             variable=self.auto_refresh_var,
                                             command=self.toggle_monitoring)
        self.auto_refresh_cb.grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        
        # Refresh rate setting
        ttk.Label(refresh_frame, text="Rate (s):").grid(row=0, column=1, sticky=tk.W, padx=(0, 5))
        
        self.refresh_rate_var = tk.StringVar(value="1.0")
        self.refresh_rate_entry = ttk.Entry(refresh_frame, textvariable=self.refresh_rate_var, width=6)
        self.refresh_rate_entry.grid(row=0, column=2, sticky=tk.W, padx=(0, 5))
        self.refresh_rate_entry.bind('<Return>', self.on_refresh_rate_change)
        self.refresh_rate_entry.bind('<FocusOut>', self.on_refresh_rate_change)
        
        # Apply rate button
        self.apply_rate_btn = ttk.Button(refresh_frame, text="Apply", command=self.on_refresh_rate_change)
        self.apply_rate_btn.grid(row=0, column=3, padx=5)
        
    def create_measurements_section(self, parent, row):
        """Create live measurements display"""
        # Create container frame for both measurements and status
        container_frame = ttk.Frame(parent)
        container_frame.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        container_frame.columnconfigure(0, weight=2)  # Measurements get more space
        container_frame.columnconfigure(1, weight=1)  # Status gets less space
        
        # Live measurements frame (left side)
        meas_frame = ttk.LabelFrame(container_frame, text="Live Measurements", padding="5")
        meas_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 5))
        meas_frame.columnconfigure(1, weight=1)
        meas_frame.columnconfigure(3, weight=1)
        
        # Device Status indicators (top row in measurements)
        device_status_frame = ttk.Frame(meas_frame)
        device_status_frame.grid(row=0, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(0, 10))
        device_status_frame.columnconfigure(1, weight=1)
        device_status_frame.columnconfigure(3, weight=1)
        device_status_frame.columnconfigure(5, weight=1)
        device_status_frame.columnconfigure(7, weight=1)
        
        # Mode status
        ttk.Label(device_status_frame, text="Mode:").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
        self.mode_status_var = tk.StringVar(value="--")
        self.mode_status_label = ttk.Label(device_status_frame, textvariable=self.mode_status_var, font=("Arial", 10, "bold"), foreground="blue")
        self.mode_status_label.grid(row=0, column=1, sticky=tk.W)
        
        # Output status
        ttk.Label(device_status_frame, text="Output:").grid(row=0, column=2, sticky=tk.W, padx=(20, 5))
        self.output_status_var = tk.StringVar(value="--")
        self.output_status_label = ttk.Label(device_status_frame, textvariable=self.output_status_var, font=("Arial", 10, "bold"))
        self.output_status_label.grid(row=0, column=3, sticky=tk.W)
        
        # CPU Temperature
        ttk.Label(device_status_frame, text="CPU Temp:").grid(row=0, column=4, sticky=tk.W, padx=(20, 5))
        self.cpu_temp_var = tk.StringVar(value="-- °C")
        self.cpu_temp_label = ttk.Label(device_status_frame, textvariable=self.cpu_temp_var, font=("Arial", 10, "bold"))
        self.cpu_temp_label.grid(row=0, column=5, sticky=tk.W)
        
        # Temperature Probe
        ttk.Label(device_status_frame, text="Probe Temp:").grid(row=0, column=6, sticky=tk.W, padx=(20, 5))
        self.probe_temp_var = tk.StringVar(value="-- °C")
        self.probe_temp_label = ttk.Label(device_status_frame, textvariable=self.probe_temp_var, font=("Arial", 10, "bold"))
        self.probe_temp_label.grid(row=0, column=7, sticky=tk.W)
        
        # Voltage
        ttk.Label(meas_frame, text="Voltage:").grid(row=1, column=0, sticky=tk.W, padx=(0, 5))
        self.voltage_var = tk.StringVar(value="-- V")
        self.voltage_label = ttk.Label(meas_frame, textvariable=self.voltage_var, font=("Arial", 12, "bold"))
        self.voltage_label.grid(row=1, column=1, sticky=tk.W)
        
        # Current
        ttk.Label(meas_frame, text="Current:").grid(row=1, column=2, sticky=tk.W, padx=(20, 5))
        self.current_var = tk.StringVar(value="-- A")
        self.current_label = ttk.Label(meas_frame, textvariable=self.current_var, font=("Arial", 12, "bold"))
        self.current_label.grid(row=1, column=3, sticky=tk.W)
        
        # Power
        ttk.Label(meas_frame, text="Power:").grid(row=2, column=0, sticky=tk.W, padx=(0, 5), pady=(5, 0))
        self.power_var = tk.StringVar(value="-- W")
        self.power_label = ttk.Label(meas_frame, textvariable=self.power_var, font=("Arial", 12, "bold"))
        self.power_label.grid(row=2, column=1, sticky=tk.W, pady=(5, 0))
        
        # Resistance
        ttk.Label(meas_frame, text="Resistance:").grid(row=2, column=2, sticky=tk.W, padx=(20, 5), pady=(5, 0))
        self.resistance_var = tk.StringVar(value="-- Ω")
        self.resistance_label = ttk.Label(meas_frame, textvariable=self.resistance_var, font=("Arial", 12, "bold"))
        self.resistance_label.grid(row=2, column=3, sticky=tk.W, pady=(5, 0))
        
        # Manual refresh button
        self.refresh_btn = ttk.Button(meas_frame, text="Refresh Now", command=self.manual_refresh)
        self.refresh_btn.grid(row=3, column=0, columnspan=4, pady=(10, 0))
        
        # Measurement Status frame (right side)
        status_frame = ttk.LabelFrame(container_frame, text="Measurement Status", padding="5")
        status_frame.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(5, 0))
        
        # Create canvas for status dots
        canvas_frame = ttk.Frame(status_frame)
        canvas_frame.grid(row=0, column=0, pady=(0, 10))
        
        self.status_canvas = tk.Canvas(canvas_frame, width=100, height=100, bg="white", highlightthickness=1, highlightbackground="gray")
        self.status_canvas.grid(row=0, column=0)
        
        # Initialize status dots
        self.init_status_dots()
        
        # Legend
        legend_frame = ttk.Frame(status_frame)
        legend_frame.grid(row=1, column=0, sticky=tk.W)
        ttk.Label(legend_frame, text="● Grey: Pending", foreground="grey", font=("Arial", 8)).grid(row=0, column=0, sticky=tk.W, pady=1)
        ttk.Label(legend_frame, text="● Black: Success", foreground="black", font=("Arial", 8)).grid(row=1, column=0, sticky=tk.W, pady=1)
        ttk.Label(legend_frame, text="● Red: Error", foreground="red", font=("Arial", 8)).grid(row=2, column=0, sticky=tk.W, pady=1)
        
    def create_control_section(self, parent, row):
        """Create device control section"""
        control_frame = ttk.LabelFrame(parent, text="Device Control", padding="5")
        control_frame.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        control_frame.columnconfigure(1, weight=1)
        
        # Output enable/disable
        output_frame = ttk.Frame(control_frame)
        output_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        
        ttk.Label(output_frame, text="Output:").grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        self.output_btn = ttk.Button(output_frame, text="Enable Output", command=self.toggle_output)
        self.output_btn.grid(row=0, column=1, padx=5)
        self.output_enabled = False
        
        # Mode selection
        ttk.Label(control_frame, text="Mode:").grid(row=1, column=0, sticky=tk.W, pady=(0, 5))
        self.mode_var = tk.StringVar(value="CC")
        self.mode_combo = ttk.Combobox(control_frame, textvariable=self.mode_var, 
                                      values=["CV", "CC", "CW", "CR", "CV+CC"], 
                                      state="readonly", width=10)
        self.mode_combo.grid(row=1, column=1, sticky=tk.W, pady=(0, 5))
        self.mode_combo.bind('<<ComboboxSelected>>', self.on_mode_change)
        
        # Current mode display
        ttk.Label(control_frame, text="Current Mode:").grid(row=2, column=0, sticky=tk.W, pady=(0, 10))
        self.current_mode_var = tk.StringVar(value="Unknown")
        ttk.Label(control_frame, textvariable=self.current_mode_var, font=("Arial", 10, "bold")).grid(row=2, column=1, sticky=tk.W, pady=(0, 10))
        
        # Setpoint inputs (dynamic based on mode)
        self.setpoint_frame = ttk.Frame(control_frame)
        self.setpoint_frame.grid(row=3, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        self.setpoint_frame.columnconfigure(1, weight=1)
        
        self.create_setpoint_inputs()
        
        # Apply button
        self.apply_btn = ttk.Button(control_frame, text="Apply Settings", command=self.apply_settings)
        self.apply_btn.grid(row=4, column=0, columnspan=2, pady=(10, 0))
        
    def create_setpoint_inputs(self):
        """Create setpoint input fields based on selected mode"""
        # Clear existing widgets
        for widget in self.setpoint_frame.winfo_children():
            widget.destroy()
            
        mode = self.mode_var.get()
        
        if mode == "CV":
            ttk.Label(self.setpoint_frame, text="Voltage (V):").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
            self.voltage_setpoint = tk.StringVar(value="0.0")
            voltage_entry = ttk.Entry(self.setpoint_frame, textvariable=self.voltage_setpoint, width=15)
            voltage_entry.grid(row=0, column=1, sticky=tk.W)
            voltage_entry.bind('<Return>', self.on_enter_pressed)
            
        elif mode == "CC":
            ttk.Label(self.setpoint_frame, text="Current (A):").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
            self.current_setpoint = tk.StringVar(value="0.0")
            current_entry = ttk.Entry(self.setpoint_frame, textvariable=self.current_setpoint, width=15)
            current_entry.grid(row=0, column=1, sticky=tk.W)
            current_entry.bind('<Return>', self.on_enter_pressed)
            
        elif mode == "CW":
            ttk.Label(self.setpoint_frame, text="Power (W):").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
            self.power_setpoint = tk.StringVar(value="0.0")
            power_entry = ttk.Entry(self.setpoint_frame, textvariable=self.power_setpoint, width=15)
            power_entry.grid(row=0, column=1, sticky=tk.W)
            power_entry.bind('<Return>', self.on_enter_pressed)
            
        elif mode == "CR":
            ttk.Label(self.setpoint_frame, text="Resistance (Ω):").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
            self.resistance_setpoint = tk.StringVar(value="0.0")
            resistance_entry = ttk.Entry(self.setpoint_frame, textvariable=self.resistance_setpoint, width=15)
            resistance_entry.grid(row=0, column=1, sticky=tk.W)
            resistance_entry.bind('<Return>', self.on_enter_pressed)
            
        elif mode == "CV+CC":
            ttk.Label(self.setpoint_frame, text="Voltage (V):").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
            self.voltage_setpoint = tk.StringVar(value="0.0")
            voltage_entry = ttk.Entry(self.setpoint_frame, textvariable=self.voltage_setpoint, width=15)
            voltage_entry.grid(row=0, column=1, sticky=tk.W)
            voltage_entry.bind('<Return>', self.on_enter_pressed)
            
            ttk.Label(self.setpoint_frame, text="Current (A):").grid(row=1, column=0, sticky=tk.W, padx=(0, 5), pady=(5, 0))
            self.current_setpoint = tk.StringVar(value="0.0")
            current_entry = ttk.Entry(self.setpoint_frame, textvariable=self.current_setpoint, width=15)
            current_entry.grid(row=1, column=1, sticky=tk.W, pady=(5, 0))
            current_entry.bind('<Return>', self.on_enter_pressed)
    
    def create_status_section(self, parent, row):
        """Create status and log section"""
        status_frame = ttk.LabelFrame(parent, text="Status & Log", padding="5")
        status_frame.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 0))
        status_frame.columnconfigure(0, weight=1)
        status_frame.rowconfigure(1, weight=1)
        
        # Status text
        self.status_var = tk.StringVar(value="Ready - Click Connect to start")
        status_label = ttk.Label(status_frame, textvariable=self.status_var)
        status_label.grid(row=0, column=0, sticky=tk.W, pady=(0, 5))
        
        # Log text area (read-only)
        log_frame = ttk.Frame(status_frame)
        log_frame.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 5))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        
        self.log_text = tk.Text(log_frame, height=6, wrap=tk.WORD, state="disabled")  # Read-only
        log_scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scrollbar.set)
        
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        log_scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        
        # SCPI Command section
        scpi_frame = ttk.Frame(status_frame)
        scpi_frame.grid(row=2, column=0, sticky=(tk.W, tk.E), pady=(5, 0))
        scpi_frame.columnconfigure(1, weight=1)
        
        ttk.Label(scpi_frame, text="SCPI Command:").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
        
        self.scpi_var = tk.StringVar()
        self.scpi_entry = ttk.Entry(scpi_frame, textvariable=self.scpi_var)
        self.scpi_entry.grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(0, 5))
        self.scpi_entry.bind('<Return>', self.send_scpi_command)
        
        self.scpi_send_btn = ttk.Button(scpi_frame, text="Send", command=self.send_scpi_command)
        self.scpi_send_btn.grid(row=0, column=2)
    
    def init_status_dots(self):
        """Initialize the circular status dots"""
        import math
        
        # Clear any existing dots
        self.status_canvas.delete("all")
        self.dot_objects = []
        
        # Canvas dimensions
        canvas_width = 100
        canvas_height = 100
        center_x = canvas_width // 2
        center_y = canvas_height // 2
        radius = 35  # Distance from center to dots
        dot_radius = 5  # Size of each dot
        
        # Create 8 dots in a circle, starting from top (12 o'clock)
        for i in range(self.num_dots):
            # Calculate angle for each dot (starting from top, going clockwise for drawing)
            angle = -math.pi/2 + (2 * math.pi * i / self.num_dots)  # Start from top
            
            # Calculate dot position
            x = center_x + radius * math.cos(angle)
            y = center_y + radius * math.sin(angle)
            
            # Create dot (initially grey)
            dot = self.status_canvas.create_oval(
                x - dot_radius, y - dot_radius,
                x + dot_radius, y + dot_radius,
                fill="lightgrey", outline="grey", width=1
            )
            self.dot_objects.append(dot)
    
    def update_status_dot(self, success):
        """Update the current status dot and move to next position"""
        if not self.dot_objects:
            return
            
        # First, reset the current dot to grey
        self.status_canvas.itemconfig(
            self.dot_objects[self.current_dot_index], 
            fill="lightgrey", 
            outline="grey"
        )
        
        # Move to next dot position (counter-clockwise)
        self.current_dot_index = (self.current_dot_index - 1) % self.num_dots
        
        # Color the new current dot based on success/failure
        color = "black" if success else "red"
        outline_color = "darkgrey" if success else "darkred"
        
        self.status_canvas.itemconfig(
            self.dot_objects[self.current_dot_index], 
            fill=color, 
            outline=outline_color
        )
    
    def log_message(self, message):
        """Add message to log text area"""
        timestamp = time.strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] {message}\n"
        
        # Temporarily enable the text widget to add message
        self.log_text.config(state="normal")
        self.log_text.insert(tk.END, log_entry)
        self.log_text.see(tk.END)
        self.log_text.config(state="disabled")  # Make read-only again
        
    def auto_connect(self):
        """Try to automatically connect to the device"""
        try:
            self.log_message("Scanning for SOUSIM500 device...")
            port_scanner = PortScan()
            port_scanner.scan()
            load_device_path = port_scanner.get_device_by_pid(8963)
            
            if load_device_path:
                self.log_message(f"Found device at: {load_device_path}")
                self.load_device = SOUSIM500(load_device_path, self.logger)
                if self.load_device.instrument:
                    self.is_connected = True
                    self.update_connection_status()
                    self.log_message("Successfully connected to SOUSIM500")
                    self.start_monitoring()
                else:
                    self.log_message("Failed to establish communication with device")
            else:
                self.log_message("No SOUSIM500 device found")
        except Exception as e:
            self.log_message(f"Auto-connect failed: {str(e)}")
    
    def connect_device(self):
        """Manual connect to device"""
        if not self.is_connected:
            self.auto_connect()
    
    def disconnect_device(self):
        """Disconnect from device"""
        self.is_connected = False
        self.stop_monitoring()
        if self.load_device:
            # Turn off output before disconnecting
            try:
                self.load_device.set_output(False)
                self.log_message("Output disabled before disconnect")
            except:
                pass
        self.load_device = None
        self.update_connection_status()
        self.log_message("Disconnected from device")
    
    def update_connection_status(self):
        """Update connection status display"""
        if self.is_connected:
            self.conn_status_label.config(text="Status: Connected", foreground="green")
            self.connect_btn.config(state="disabled")
            self.disconnect_btn.config(state="normal")
            self.refresh_btn.config(state="normal")
            self.apply_btn.config(state="normal")
            self.output_btn.config(state="normal")
            self.scpi_entry.config(state="normal")
            self.scpi_send_btn.config(state="normal")
        else:
            self.conn_status_label.config(text="Status: Disconnected", foreground="red")
            self.connect_btn.config(state="normal")
            self.disconnect_btn.config(state="disabled")
            self.refresh_btn.config(state="disabled")
            self.apply_btn.config(state="disabled")
            self.output_btn.config(state="disabled")
            self.scpi_entry.config(state="disabled")
            self.scpi_send_btn.config(state="disabled")
            # Clear measurements
            self.voltage_var.set("-- V")
            self.current_var.set("-- A")
            self.power_var.set("-- W")
            self.resistance_var.set("-- Ω")
            self.current_mode_var.set("Unknown")
            # Clear device status
            self.mode_status_var.set("--")
            self.output_status_var.set("--")
            self.cpu_temp_var.set("-- °C")
            self.probe_temp_var.set("-- °C")
            # Reset status label colors
            self.mode_status_label.config(foreground="blue")
            self.output_status_label.config(foreground="black")
            self.cpu_temp_label.config(foreground="black")
            self.probe_temp_label.config(foreground="black")
            # Reset status dots
            self.current_dot_index = 0
            self.init_status_dots()
    
    def start_monitoring(self):
        """Start continuous monitoring"""
        if self.auto_refresh_var.get() and self.is_connected and not self.is_monitoring:
            self.is_monitoring = True
            self.monitor_thread = threading.Thread(target=self.monitor_loop, daemon=True)
            self.monitor_thread.start()
    
    def stop_monitoring(self):
        """Stop continuous monitoring"""
        self.is_monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=1)
    
    def toggle_monitoring(self):
        """Toggle auto refresh monitoring"""
        if self.auto_refresh_var.get():
            self.start_monitoring()
        else:
            self.stop_monitoring()
    
    def on_refresh_rate_change(self, event=None):
        """Handle refresh rate change"""
        try:
            new_rate = float(self.refresh_rate_var.get())
            
            # Validate range (0.1 to 60 seconds)
            if new_rate < 0.1:
                new_rate = 0.1
                self.refresh_rate_var.set("0.1")
                self.log_message("Refresh rate set to minimum: 0.1 seconds")
            elif new_rate > 60.0:
                new_rate = 60.0
                self.refresh_rate_var.set("60.0")
                self.log_message("Refresh rate set to maximum: 60 seconds")
            
            self.refresh_rate = new_rate
            self.log_message(f"Refresh rate changed to {self.refresh_rate} seconds")
            
            # If monitoring is active, restart it with new rate
            if self.is_monitoring:
                self.stop_monitoring()
                self.start_monitoring()
                
        except ValueError:
            # Reset to previous valid value
            self.refresh_rate_var.set(str(self.refresh_rate))
            self.log_message("Invalid refresh rate. Please enter a number between 0.1 and 60.")
            messagebox.showerror("Invalid Input", "Please enter a valid number between 0.1 and 60 seconds.")
    
    def monitor_loop(self):
        """Continuous monitoring loop"""
        while self.is_monitoring and self.is_connected:
            try:
                self.update_measurements()
                time.sleep(self.refresh_rate)  # Use configurable refresh rate
            except Exception as e:
                self.log_message(f"Monitoring error: {str(e)}")
                break
    
    def manual_refresh(self):
        """Manual refresh of measurements"""
        if self.is_connected:
            measurement_success = False
            try:
                self.update_measurements()
                self.log_message("Manual refresh completed")
                measurement_success = True
            except Exception as e:
                error_message = str(e)
                print(f"MANUAL REFRESH ERROR: {error_message}")
                self.log_message(f"Refresh error: {error_message}")
                messagebox.showerror("Error", f"Failed to refresh: {error_message}")
                measurement_success = False
            
            # Note: update_measurements already handles the status dot update
    
    def update_measurements(self):
        """Update measurement displays"""
        if not self.is_connected or not self.load_device:
            return
            
        measurement_success = False
        error_message = None
        
        try:
            # Get measurements
            measurements = self.load_device.get_measured_values()
            
            # Update measurement display variables
            self.voltage_var.set(f"{measurements['voltage']:.3f} V")
            self.current_var.set(f"{measurements['current']:.3f} A")
            self.power_var.set(f"{measurements['power']:.3f} W")
            self.resistance_var.set(f"{measurements['resistance']:.1f} Ω")
            
            # Get device status information
            try:
                # Get current mode
                mode = self.load_device.get_mode()
                self.mode_status_var.set(mode)
                self.current_mode_var.set(mode)  # Also update the control section display
                
                # Get output status (from input register INP_OUTPUT_ENABLED)
                output_enabled = self.load_device.instrument.read_register(self.load_device.INP_OUTPUT_ENABLED, 0, self.load_device.FC_INP, False)
                if output_enabled:
                    self.output_status_var.set("ON")
                    self.output_status_label.config(foreground="green")
                else:
                    self.output_status_var.set("OFF")
                    self.output_status_label.config(foreground="red")
                
                # Get CPU temperature (INP_CPU_TEMPERATURE = 0x0004)
                try:
                    cpu_temp = self.load_device.instrument.read_register(self.load_device.INP_CPU_TEMPERATURE, 1, self.load_device.FC_INP, False)
                    self.cpu_temp_var.set(f"{cpu_temp:.1f} °C")
                    # Color code based on temperature
                    if cpu_temp > 70:
                        self.cpu_temp_label.config(foreground="red")
                    elif cpu_temp > 50:
                        self.cpu_temp_label.config(foreground="orange")
                    else:
                        self.cpu_temp_label.config(foreground="green")
                except Exception as temp_error:
                    self.cpu_temp_var.set("N/A")
                    self.cpu_temp_label.config(foreground="gray")
                
                # Get temperature probe (INP_TEMPERATURE_PROBE = 0x0003)
                try:
                    probe_temp = self.load_device.instrument.read_register(self.load_device.INP_TEMPERATURE_PROBE, 1, self.load_device.FC_INP, False)
                    self.probe_temp_var.set(f"{probe_temp:.1f} °C")
                    # Color code based on temperature
                    if probe_temp > 70:
                        self.probe_temp_label.config(foreground="red")
                    elif probe_temp > 50:
                        self.probe_temp_label.config(foreground="orange")
                    else:
                        self.probe_temp_label.config(foreground="green")
                except Exception as probe_error:
                    self.probe_temp_var.set("N/A")
                    self.probe_temp_label.config(foreground="gray")
                    
            except Exception as status_error:
                # If status reading fails, show what we can
                self.log_message(f"Status read warning: {str(status_error)}")
                self.mode_status_var.set("ERROR")
                self.output_status_var.set("ERROR")
                self.cpu_temp_var.set("ERROR")
                self.probe_temp_var.set("ERROR")
            
            # Update status
            self.status_var.set(f"Last update: {time.strftime('%H:%M:%S')}")
            
            measurement_success = True
            
        except Exception as e:
            error_message = str(e)
            measurement_success = False
            
            # Log to console
            print(f"MEASUREMENT ERROR: {error_message}")
            
            # Log to GUI
            self.log_message(f"Measurement error: {error_message}")
            
            # Update status to show error
            self.status_var.set(f"Measurement failed: {time.strftime('%H:%M:%S')}")
        
        finally:
            # Always update the status dot
            self.update_status_dot(measurement_success)
    
    def on_mode_change(self, event=None):
        """Handle mode selection change"""
        self.create_setpoint_inputs()
    
    def on_enter_pressed(self, event=None):
        """Handle Enter key press in setpoint entry fields"""
        self.apply_settings()
    
    def apply_settings(self):
        """Apply current settings to device"""
        if not self.is_connected or not self.load_device:
            messagebox.showerror("Error", "Not connected to device")
            return
            
        try:
            mode = self.mode_var.get()
            
            if mode == "CV":
                setpoint = float(self.voltage_setpoint.get())
                self.load_device.set_mode(mode, setpoint)
                
            elif mode == "CC":
                setpoint = float(self.current_setpoint.get())
                self.load_device.set_mode(mode, setpoint)
                
            elif mode == "CW":
                setpoint = float(self.power_setpoint.get())
                self.load_device.set_mode(mode, setpoint)
                
            elif mode == "CR":
                setpoint = float(self.resistance_setpoint.get())
                self.load_device.set_mode(mode, setpoint)
                
            elif mode == "CV+CC":
                voltage = float(self.voltage_setpoint.get())
                current = float(self.current_setpoint.get())
                setpoint = (voltage, current)
                self.load_device.set_mode(mode, setpoint)
            
            self.log_message(f"Applied settings: {mode} mode")
            messagebox.showinfo("Success", "Settings applied successfully")
            
        except ValueError:
            messagebox.showerror("Error", "Invalid setpoint value. Please enter a valid number.")
        except Exception as e:
            self.log_message(f"Failed to apply settings: {str(e)}")
            messagebox.showerror("Error", f"Failed to apply settings: {str(e)}")
    
    def toggle_output(self):
        """Toggle output enable/disable"""
        if not self.is_connected or not self.load_device:
            messagebox.showerror("Error", "Not connected to device")
            return
            
        try:
            self.output_enabled = not self.output_enabled
            self.load_device.set_output(self.output_enabled)
            
            if self.output_enabled:
                self.output_btn.config(text="Disable Output")
                self.log_message("Output enabled")
            else:
                self.output_btn.config(text="Enable Output")
                self.log_message("Output disabled")
            
            # Force a measurement update to refresh the status indicators
            self.manual_refresh()
                
        except Exception as e:
            self.log_message(f"Failed to toggle output: {str(e)}")
            messagebox.showerror("Error", f"Failed to toggle output: {str(e)}")
    
    def on_closing(self):
        """Handle application closing"""
        if self.is_connected and self.load_device:
            try:
                self.load_device.set_output(False)
                self.log_message("Output disabled on exit")
            except:
                pass
        self.stop_monitoring()
        self.root.destroy()
    
    def send_scpi_command(self, event=None):
        """Send raw SCPI command to device"""
        if not self.is_connected or not self.load_device:
            messagebox.showerror("Error", "Not connected to device")
            return
            
        command = self.scpi_var.get().strip()
        if not command:
            return
            
        try:
            # Note: SOUSIM500 uses Modbus protocol, not SCPI
            # This is included for compatibility but will likely not work
            self.log_message(f"SCPI Command: {command}")
            
            # Attempt to send command via serial interface
            if hasattr(self.load_device.instrument, 'serial') and hasattr(self.load_device.instrument.serial, 'write'):
                # Add termination if not present
                if not command.endswith('\n') and not command.endswith('\r'):
                    command += '\n'
                
                # Send command
                self.load_device.instrument.serial.write(command.encode())
                
                # Try to read response (with timeout)
                response = ""
                start_time = time.time()
                while time.time() - start_time < 1.0:  # 1 second timeout
                    if self.load_device.instrument.serial.in_waiting > 0:
                        response = self.load_device.instrument.serial.read(self.load_device.instrument.serial.in_waiting).decode().strip()
                        break
                    time.sleep(0.01)
                
                if response:
                    self.log_message(f"Response: {response}")
                else:
                    self.log_message("No response received")
                    
            else:
                self.log_message("WARNING: This device uses Modbus protocol, not SCPI")
                self.log_message("SCPI commands may not work with this device")
                
        except Exception as e:
            error_msg = str(e)
            print(f"SCPI COMMAND ERROR: {error_msg}")
            self.log_message(f"SCPI Error: {error_msg}")
            messagebox.showerror("SCPI Error", f"Failed to send command: {error_msg}")
        
        # Clear the command entry
        self.scpi_var.set("")


if __name__ == "__main__":
    root = tk.Tk()
    app = SOUSIM500GUI(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()