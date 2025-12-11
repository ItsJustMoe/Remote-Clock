import tkinter as tk
from tkinter import Menu, Toplevel, scrolledtext, colorchooser, messagebox
import time
import threading
import json
import os
import pigpio

CONFIG_FILE = "timer_config.json"

# --- IR Decoder Class ---
class IRDecoder:
    def __init__(self, gpio_pin, callback_fn):
        self.pi = pigpio.pi()
        if not self.pi.connected:
            raise RuntimeError("Could not connect to pigpio daemon")
        
        self.gpio_pin = gpio_pin
        self.callback_fn = callback_fn
        self.pi.set_mode(self.gpio_pin, pigpio.INPUT)
        self.pi.set_pull_up_down(self.gpio_pin, pigpio.PUD_UP)
        
        # IR receiving variables
        self.reset_decoder()
        self.last_edge_time = 0
        self.timeout_threshold = 150000  # 150ms timeout (increased)
        
        # Set up callback for both edges
        self.cb = self.pi.callback(self.gpio_pin, pigpio.EITHER_EDGE, self._edge_callback)
        
        print(f"IR Decoder initialized on GPIO {gpio_pin}")

    def reset_decoder(self):
        self.pulse_times = []
        self.bits = ""
        self.state = "IDLE"
        
    def _edge_callback(self, gpio, level, tick):
        current_time = tick
        
        # Calculate time difference since last edge
        if self.last_edge_time != 0:
            diff = pigpio.tickDiff(self.last_edge_time, current_time)
            self.pulse_times.append(diff)
            
            # Check for timeout (end of transmission) - increased timeout
            if diff > self.timeout_threshold:
                if len(self.pulse_times) > 20:  # Reduced minimum pulses needed
                    print(f"[IR] Processing {len(self.pulse_times)} pulses")
                    self.decode_nec_protocol()
                else:
                    print(f"[IR] Ignoring short burst: {len(self.pulse_times)} pulses")
                self.reset_decoder()
        
        self.last_edge_time = current_time
        
        # Prevent memory overflow
        if len(self.pulse_times) > 150:
            print("[IR] Buffer overflow, resetting")
            self.reset_decoder()

    def decode_nec_protocol(self):
        try:
            pulses = self.pulse_times
            if len(pulses) < 66:  # Need at least 33 mark/space pairs + header
                print(f"[IR] Too few pulses: {len(pulses)}")
                return
            
            # Check for NEC start sequence (9ms mark + 4.5ms space)
            # Allow for ±20% tolerance in timing
            if not (7200 < pulses[0] < 10800 and 3600 < pulses[1] < 5400):
                print(f"[IR] Invalid start sequence: {pulses[0]}, {pulses[1]}")
                return
            
            # Decode data bits starting after header (skip pulses[0] and pulses[1])
            bits = ""
            pulse_index = 2
            
            # Process 32 data bits
            for bit_num in range(32):
                # Each bit consists of a mark followed by a space
                if pulse_index + 1 >= len(pulses):
                    print(f"[IR] Insufficient pulses for bit {bit_num}")
                    break
                
                mark_time = pulses[pulse_index]
                space_time = pulses[pulse_index + 1]
                pulse_index += 2
                
                # Verify mark timing (should be ~560μs, allow ±30% tolerance)
                if not (390 < mark_time < 730):
                    print(f"[IR] Invalid mark timing at bit {bit_num}: {mark_time}μs")
                    continue
                
                # Decode space timing
                if 390 < space_time < 730:          # Short space (~560μs) = bit 0
                    bits += "0"
                elif 1180 < space_time < 2200:      # Long space (~1690μs) = bit 1  
                    bits += "1"
                else:
                    print(f"[IR] Invalid space timing at bit {bit_num}: {space_time}μs")
                    continue
            
            if len(bits) == 32:
                # Arduino sends MSB first, so convert directly
                try:
                    cmd = int(bits, 2)
                    print(f"[IR] Successfully decoded: {cmd:#010x} (bits: {bits})")
                    self.callback_fn(cmd)
                except ValueError as e:
                    print(f"[IR] Bit conversion error: {e}")
            else:
                print(f"[IR] Wrong number of bits decoded: {len(bits)} (expected 32)")
                print(f"[IR] Bits received: {bits}")
                
        except Exception as e:
            print(f"[IR] Decode error: {e}")

    def cleanup(self):
        if hasattr(self, 'cb'):
            self.cb.cancel()
        if hasattr(self, 'pi'):
            self.pi.stop()

# --- Main Timer Application ---
class TimerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Nursing Simulation Clock")
        self.root.geometry("800x500")

        # Application state
        self.mode = "real"
        self.running = True
        self.manual_running = False
        self.fake_time = 0
        self.stopwatch_time = 0
        self.timer_time = 0
        self.show_seconds = True
        self.show_date = True

        # For reset functionality
        self.last_mode = "real"
        self.last_time = 0

        # Display settings
        self.bg_color = "#000000"  # Default to dark mode
        self.clock_color = "#00FF00"  # Green text
        self.log_entries = []

        self.load_config()
        self.setup_ui()
        
        # Start the clock update thread
        clock_thread = threading.Thread(target=self.update_time)
        clock_thread.daemon = True
        clock_thread.start()

    def setup_ui(self):
        self.root.configure(bg=self.bg_color)

        # Top frame for menu and mode display
        top_frame = tk.Frame(self.root, bg=self.bg_color)
        top_frame.pack(fill=tk.X, anchor='n')

        # Menu button
        self.menu_button = tk.Menubutton(top_frame, text="☰", relief=tk.RAISED, 
                                        font=("Arial", 28), bg=self.bg_color, fg=self.clock_color)
        self.menu_button.pack(side=tk.RIGHT, padx=10, pady=10)

        # Create menu
        self.menu = Menu(self.menu_button, tearoff=0, font=("Arial", 16))
        settings_menu = Menu(self.menu, tearoff=0, font=("Arial", 14))
        settings_menu.add_command(label="Configuration", command=self.open_configuration)
        settings_menu.add_command(label="Display", command=self.open_display)
        self.menu.add_cascade(label="Settings", menu=settings_menu)
        self.menu.add_command(label="Show Timer Log", command=self.show_log)
        self.menu.add_command(label="IR Test Mode", command=self.ir_test_mode)
        self.menu_button.config(menu=self.menu)

        # Mode label
        self.mode_label = tk.Label(top_frame, text="Mode: Real Time", font=("Arial", 16), 
                                  bg=self.bg_color, fg=self.clock_color)
        self.mode_label.pack(side=tk.LEFT, padx=10, pady=10)

        # Date display (optional)
        self.date_label = tk.Label(self.root, text="", font=("Arial", 24), 
                                  bg=self.bg_color, fg=self.clock_color)
        self.date_label.place(relx=0.5, rely=0.25, anchor='center')

        # Main time display
        self.timer_label = tk.Label(self.root, text="00:00:00", font=("Courier New", 120, "bold"),
                                   bg=self.bg_color, fg=self.clock_color)
        self.timer_label.place(relx=0.5, rely=0.5, anchor='center')

        # Status label for additional info
        self.status_label = tk.Label(self.root, text="", font=("Arial", 18), 
                                    bg=self.bg_color, fg=self.clock_color)
        self.status_label.place(relx=0.5, rely=0.75, anchor='center')

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    data = json.load(f)
                    self.bg_color = data.get("bg_color", self.bg_color)
                    self.clock_color = data.get("clock_color", self.clock_color)
                    self.show_seconds = data.get("show_seconds", self.show_seconds)
                    self.show_date = data.get("show_date", self.show_date)
            except Exception as e:
                print("Error loading config:", e)

    def save_config(self):
        data = {
            "bg_color": self.bg_color,
            "clock_color": self.clock_color,
            "show_seconds": self.show_seconds,
            "show_date": self.show_date
        }
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(data, f)
        except Exception as e:
            print("Error saving config:", e)

    def update_time(self):
        while True:
            try:
                # Update main time display
                if self.mode == "real":
                    current_time = time.strftime('%H:%M:%S') if self.show_seconds else time.strftime('%H:%M')
                    status_text = "Real Time"
                elif self.mode == "fake":
                    current_time = self.format_time(self.fake_time)
                    if self.manual_running:
                        self.fake_time += 1
                    status_text = "Running" if self.manual_running else "Paused"
                elif self.mode == "stopwatch":
                    current_time = self.format_time(self.stopwatch_time)
                    if self.manual_running:
                        self.stopwatch_time += 1
                    status_text = "Running" if self.manual_running else "Stopped"
                elif self.mode == "timer":
                    current_time = self.format_time(self.timer_time)
                    if self.manual_running and self.timer_time > 0:
                        self.timer_time -= 1
                        if self.timer_time == 0:
                            self.manual_running = False
                            status_text = "TIME UP!"
                            self.log_entry("Timer finished - TIME UP!")
                        else:
                            status_text = "Counting Down"
                    else:
                        status_text = "Timer Set" if self.timer_time > 0 else "Timer Ready"
                else:
                    current_time = "00:00:00"
                    status_text = ""

                if not self.show_seconds and self.mode != "real":
                    current_time = current_time[:5]

                # Update displays
                self.timer_label.config(text=current_time)
                self.status_label.config(text=status_text)
                
                # Update date if enabled
                if self.show_date:
                    date_text = time.strftime('%A, %B %d, %Y')
                    self.date_label.config(text=date_text)
                else:
                    self.date_label.config(text="")

            except Exception as e:
                print(f"Error in update_time: {e}")
            
            time.sleep(1)

    def format_time(self, seconds):
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        if self.show_seconds:
            return f"{h:02}:{m:02}:{s:02}"
        else:
            return f"{h:02}:{m:02}"

    def log_entry(self, entry):
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
        line = f"{timestamp} - {entry}"
        self.log_entries.append(line)
        self.last_log = line
        self.update_log_display()
        print(f"[LOG] {line}")  # Also print to console

    def show_log(self):
        log_window = Toplevel(self.root)
        log_window.title("Timer Log")
        log_window.geometry("600x400")
        log_window.configure(bg=self.bg_color)

        self.log_text = scrolledtext.ScrolledText(log_window, wrap=tk.WORD, font=("Arial", 12),
                                                 bg=self.bg_color, fg=self.clock_color)
        self.log_text.pack(expand=True, fill='both', padx=10, pady=10)
        self.update_log_display()

    def update_log_display(self):
        if hasattr(self, 'log_text'):
            self.log_text.config(state='normal')
            self.log_text.delete(1.0, tk.END)
            for entry in self.log_entries[-50:]:  # Show last 50 entries
                self.log_text.insert(tk.END, entry + "\n")
            self.log_text.see(tk.END)  # Scroll to bottom
            self.log_text.config(state='disabled')

    def open_display(self):
        display_window = Toplevel(self.root)
        display_window.title("Display Settings")
        display_window.geometry("350x300")
        display_window.configure(bg=self.bg_color)

        tk.Label(display_window, text="Display Settings", font=("Arial", 16, "bold"), 
                bg=self.bg_color, fg=self.clock_color).pack(pady=10)

        tk.Button(display_window, text="Choose Background Color", font=("Arial", 12),
                 command=self.choose_background_color).pack(pady=5)

        tk.Button(display_window, text="Choose Clock Color", font=("Arial", 12),
                 command=self.choose_clock_color).pack(pady=5)

        tk.Button(display_window, text="Toggle Date Display", font=("Arial", 12),
                 command=self.toggle_date_display).pack(pady=5)

        # Preset themes
        tk.Label(display_window, text="Quick Themes:", font=("Arial", 12), 
                bg=self.bg_color, fg=self.clock_color).pack(pady=(10,5))
        
        tk.Button(display_window, text="Dark Mode", font=("Arial", 10),
                 command=lambda: self.apply_theme("#000000", "#00FF00")).pack(pady=2)
        
        tk.Button(display_window, text="Light Mode", font=("Arial", 10),
                 command=lambda: self.apply_theme("#FFFFFF", "#000000")).pack(pady=2)
        
        tk.Button(display_window, text="Hospital Theme", font=("Arial", 10),
                 command=lambda: self.apply_theme("#F0F8FF", "#000080")).pack(pady=2)

    def apply_theme(self, bg_color, clock_color):
        self.bg_color = bg_color
        self.clock_color = clock_color
        self.update_theme()
        self.save_config()

    def update_theme(self):
        self.root.configure(bg=self.bg_color)
        self.timer_label.configure(bg=self.bg_color, fg=self.clock_color)
        self.mode_label.configure(bg=self.bg_color, fg=self.clock_color)
        self.date_label.configure(bg=self.bg_color, fg=self.clock_color)
        self.status_label.configure(bg=self.bg_color, fg=self.clock_color)
        self.menu_button.configure(bg=self.bg_color, fg=self.clock_color)

    def choose_background_color(self):
        color = colorchooser.askcolor(title="Pick Background Color")[1]
        if color:
            self.bg_color = color
            self.update_theme()
            self.save_config()

    def choose_clock_color(self):
        color = colorchooser.askcolor(title="Pick Clock Color")[1]
        if color:
            self.clock_color = color
            self.update_theme()
            self.save_config()

    def toggle_date_display(self):
        self.show_date = not self.show_date
        self.save_config()
        self.log_entry(f"Date display {'enabled' if self.show_date else 'disabled'}")

    def open_configuration(self):
        config_window = Toplevel(self.root)
        config_window.title("Configuration")
        config_window.geometry("400x400")
        config_window.configure(bg=self.bg_color)

        tk.Label(config_window, text="Clock Configuration", font=("Arial", 16, "bold"), 
                bg=self.bg_color, fg=self.clock_color).pack(pady=10)

        # Control buttons
        tk.Button(config_window, text="Start/Stop", font=("Arial", 14), 
                 command=self.toggle_run, width=20).pack(pady=5)
        
        tk.Button(config_window, text="Reset", font=("Arial", 14), 
                 command=self.reset_all, width=20).pack(pady=5)

        # Mode buttons
        tk.Label(config_window, text="Clock Modes:", font=("Arial", 12), 
                bg=self.bg_color, fg=self.clock_color).pack(pady=(10,5))
        
        tk.Button(config_window, text="Real Time", font=("Arial", 12), width=20,
                 command=lambda: self.set_mode("real")).pack(pady=2)
        
        tk.Button(config_window, text="Simulation Time", font=("Arial", 12), width=20,
                 command=lambda: self.set_mode("fake")).pack(pady=2)
        
        tk.Button(config_window, text="Stopwatch", font=("Arial", 12), width=20,
                 command=lambda: self.set_mode("stopwatch")).pack(pady=2)
        
        tk.Button(config_window, text="Countdown Timer", font=("Arial", 12), width=20,
                 command=lambda: self.set_mode("timer")).pack(pady=2)

        # Display options
        tk.Label(config_window, text="Display Options:", font=("Arial", 12), 
                bg=self.bg_color, fg=self.clock_color).pack(pady=(10,5))
        
        tk.Button(config_window, text="Toggle Seconds Display", font=("Arial", 12), width=20,
                 command=self.toggle_seconds_display).pack(pady=2)

    def toggle_seconds_display(self):
        self.show_seconds = not self.show_seconds
        self.save_config()
        self.log_entry(f"Seconds display {'enabled' if self.show_seconds else 'disabled'}")

    def toggle_run(self):
        self.manual_running = not self.manual_running
        action = "started" if self.manual_running else "paused"
        self.log_entry(f"{self.mode.capitalize()} {action}")

    def reset_all(self):
        if hasattr(self, 'last_log'):
            confirm = messagebox.askyesno(
                "Reset Confirmation",
                f"Last action:\n{self.last_log}\n\nReset to last saved mode and time?"
            )
            if confirm:
                self.set_mode(self.last_mode)
                if self.last_mode == "fake":
                    self.fake_time = self.last_time
                elif self.last_mode == "timer":
                    self.timer_time = self.last_time
                elif self.last_mode == "stopwatch":
                    self.stopwatch_time = self.last_time
                self.manual_running = False
                self.log_entry("Reset to last saved state")
        else:
            # Default reset
            self.manual_running = False
            if self.mode == "stopwatch":
                self.stopwatch_time = 0
            elif self.mode == "timer":
                self.timer_time = 0
            self.log_entry("Reset current mode")

    def set_mode(self, mode):
        # Save current state before switching
        self.last_mode = self.mode
        if self.mode == "fake":
            self.last_time = self.fake_time
        elif self.mode == "timer":
            self.last_time = self.timer_time
        elif self.mode == "stopwatch":
            self.last_time = self.stopwatch_time

        self.mode = mode
        self.manual_running = (mode != "real")
        
        # Update mode display
        mode_names = {
            "real": "Real Time",
            "fake": "Simulation Time",
            "stopwatch": "Stopwatch",
            "timer": "Countdown Timer"
        }
        self.mode_label.config(text=f"Mode: {mode_names.get(mode, mode.capitalize())}")
        
        # Initialize mode-specific settings
        if mode == "stopwatch":
            self.stopwatch_time = 0
        elif mode == "timer":
            self.timer_time = 0
        elif mode == "real":
            self.manual_running = False

        self.log_entry(f"Switched to {mode_names.get(mode, mode)} mode")

    def ir_test_mode(self):
        """Simple IR test window"""
        test_window = Toplevel(self.root)
        test_window.title("IR Test Mode")
        test_window.geometry("400x300")
        test_window.configure(bg=self.bg_color)

        tk.Label(test_window, text="IR Command Test", font=("Arial", 16, "bold"), 
                bg=self.bg_color, fg=self.clock_color).pack(pady=10)

        self.ir_test_text = scrolledtext.ScrolledText(test_window, wrap=tk.WORD, font=("Arial", 10),
                                                     bg=self.bg_color, fg=self.clock_color)
        self.ir_test_text.pack(expand=True, fill='both', padx=10, pady=10)
        
        self.ir_test_text.insert(tk.END, "IR Test Mode Active\nPress buttons on remote to see decoded commands...\n\n")

    def handle_ir_command(self, cmd):
        """Handle IR commands from the remote"""
        print(f"[IR] Raw received: {cmd:#010x}")
        
        # Extract data according to Arduino's packing format
        command = (cmd >> 24) & 0xFF
        hours = (cmd >> 18) & 0x3F
        minutes = (cmd >> 12) & 0x3F
        seconds = (cmd >> 6) & 0x3F
        
        print(f"[IR] Decoded - Command: {command:#04x}, Time: {hours:02}:{minutes:02}:{seconds:02}")
        
        # Update IR test window if open
        if hasattr(self, 'ir_test_text'):
            try:
                self.ir_test_text.insert(tk.END, 
                    f"Command: 0x{command:02X}, Time: {hours:02}:{minutes:02}:{seconds:02}\n")
                self.ir_test_text.see(tk.END)
            except:
                pass  # Window might be closed
        
        try:
            if command == 0x34:  # Set simulation time
                self.set_mode("fake")
                self.fake_time = hours * 3600 + minutes * 60 + seconds
                self.manual_running = True
                self.log_entry(f"IR: Set Simulation Time to {hours:02}:{minutes:02}:{seconds:02}")
                
            elif command == 0x35:  # Reset
                self.reset_all()
                self.log_entry("IR: Reset command received")
                
            elif command == 0x36:  # Start/Stop
                self.toggle_run()
                self.log_entry("IR: Start/Stop toggle")
                
            elif command == 0x37:  # Set countdown timer
                self.set_mode("timer")
                self.timer_time = hours * 3600 + minutes * 60 + seconds
                self.manual_running = True
                self.log_entry(f"IR: Set Timer for {hours:02}:{minutes:02}:{seconds:02}")
                
            elif command == 0x38:  # Toggle seconds display
                self.toggle_seconds_display()
                self.log_entry("IR: Toggle seconds display")
                
            else:
                self.log_entry(f"IR: Unknown command 0x{command:02X}")
                
        except Exception as e:
            print(f"[IR] Command handler error: {e}")
            self.log_entry(f"IR: Error processing command 0x{command:02X}")

    def cleanup(self):
        """Cleanup function for graceful shutdown"""
        if hasattr(self, 'ir_decoder'):
            self.ir_decoder.cleanup()

# --- Main Application ---
def main():
    root = tk.Tk()
    app = TimerApp(root)
    
    # Initialize IR decoder
    try:
        ir_decoder = IRDecoder(17, app.handle_ir_command)  # GPIO17
        app.ir_decoder = ir_decoder
        app.log_entry("IR Decoder initialized on GPIO 17")
    except Exception as e:
        print(f"Error initializing IR decoder: {e}")
        app.log_entry(f"IR Decoder failed to initialize: {e}")
        messagebox.showwarning("IR Warning", 
            f"IR decoder failed to initialize: {e}\nClock will work without remote control.")
    
    # Handle window closing
    def on_closing():
        app.cleanup()
        root.destroy()
    
    root.protocol("WM_DELETE_WINDOW", on_closing)
    
    # Make fullscreen (optional - comment out for windowed mode)
    # root.attributes('-fullscreen', True)
    # root.bind('<Escape>', lambda e: root.attributes('-fullscreen', False))
    
    root.mainloop()

if __name__ == "__main__":
    main()