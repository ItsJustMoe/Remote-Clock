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
        self.root.title("Clockwork Timer App")
        self.root.attributes('-fullscreen', True)

        self.mode = "real"
        self.running = True
        self.manual_running = False
        self.Simulation_time = 0
        self.stopwatch_time = 0
        self.timer_time = 0
        self.show_seconds = True
        self.is_fullscreen = True

        self.last_mode = "real"
        self.last_time = 0

        self.bg_color = "#ddd"
        self.clock_color = "#000"
        self.log_entries = []

        self.load_config()
        self.setup_ui()
        self.update_scale()

        clock_thread = threading.Thread(target=self.update_time)
        clock_thread.daemon = True
        clock_thread.start()

    def setup_ui(self):
        self.root.configure(bg=self.bg_color)

        # Top frame for menu - now uses background color
        self.top_frame = tk.Frame(self.root, bg=self.bg_color)
        self.top_frame.pack(fill=tk.X, anchor='n')

        self.menu_button = tk.Menubutton(self.top_frame, text="☰", relief=tk.RAISED, 
                                        font=("Arial", 28), bg=self.clock_color, 
                                        fg=self.bg_color, direction='below')
        self.menu_button.pack(side=tk.LEFT, padx=10, pady=10)

        self.menu = Menu(self.menu_button, tearoff=0, font=("Arial", 20), 
                        bg=self.bg_color, fg=self.clock_color)

        settings_menu = Menu(self.menu, tearoff=0, font=("Arial", 18), 
                           bg=self.bg_color, fg=self.clock_color)
        settings_menu.add_command(label="Configuration", command=self.open_configuration)
        settings_menu.add_command(label="Display", command=self.open_display)
        self.menu.add_cascade(label="Settings", menu=settings_menu)
        self.menu.add_command(label="Show Timer Log", command=self.show_log)
        self.menu.add_command(label="IR Test Mode", command=self.ir_test_mode)
        self.menu_button.config(menu=self.menu)

        # Mode label
        self.mode_label = tk.Label(self.root, text="Mode: Real Time", 
                                  font=("Arial", 24, "bold"), 
                                  bg=self.bg_color, fg=self.clock_color)
        self.mode_label.place(relx=0.5, rely=0.1, anchor='center')

        # Main timer display
        self.timer_label = tk.Label(self.root, text="00:00:00", 
                                   font=("Courier New", 305, "bold"),
                                   bg=self.bg_color, fg=self.clock_color)
        self.timer_label.place(relx=0.5, rely=0.5, anchor='center')

        # Status indicator at bottom
        self.status_frame = tk.Frame(self.root, bg=self.bg_color)
        self.status_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=10)

        self.status_label = tk.Label(self.status_frame, text="", 
                                   font=("Arial", 20, "bold"), 
                                   bg=self.bg_color, fg="#00AA00")
        self.status_label.pack()

        # Bind resize event
        self.root.bind('<Configure>', self.on_window_resize)

    def update_scale(self):
        """Update UI scaling based on window size and fullscreen state"""
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        
        if width <= 1 or height <= 1:  # Window not yet initialized
            self.root.after(100, self.update_scale)
            return
        
        if self.is_fullscreen:
            # Fullscreen scaling
            menu_font_size = 28
            mode_font_size = 24
            timer_font_size = 305
            status_font_size = 20
        else:
            # Windowed mode scaling - scale based on window size
            base_width = 1920  # Base fullscreen width
            base_height = 1080  # Base fullscreen height
            
            scale_x = width / base_width
            scale_y = height / base_height
            scale = min(scale_x, scale_y)  # Use smaller scale to maintain aspect ratio
            
            menu_font_size = max(12, int(28 * scale))
            mode_font_size = max(10, int(24 * scale))
            timer_font_size = max(24, int(305 * scale))
            status_font_size = max(8, int(20 * scale))

        # Update font sizes
        self.menu_button.config(font=("Arial", menu_font_size))
        self.mode_label.config(font=("Arial", mode_font_size, "bold"))
        self.timer_label.config(font=("Courier New", timer_font_size, "bold"))
        self.status_label.config(font=("Arial", status_font_size, "bold"))

    def on_window_resize(self, event):
        """Handle window resize events"""
        if event.widget == self.root:
            self.root.after(50, self.update_scale)  # Delay to avoid too frequent updates

    def update_status_display(self):
        """Update the status indicator based on current state"""
        if self.mode == "real":
            # In real-time mode, hide the status indicator
            self.status_label.config(text="")
        elif self.manual_running:
            self.status_label.config(text="RUNNING", fg="#00AA00")
        else:
            self.status_label.config(text="PAUSED", fg="#FF6600")

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    data = json.load(f)
                    self.bg_color = data.get("bg_color", self.bg_color)
                    self.clock_color = data.get("clock_color", self.clock_color)
            except Exception as e:
                print("Error loading config:", e)

    def save_config(self):
        data = {
            "bg_color": self.bg_color,
            "clock_color": self.clock_color
        }
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f)

    def update_time(self):
        while True:
            if self.mode == "real":
                current_time = time.strftime('%H:%M:%S') if self.show_seconds else time.strftime('%H:%M')
            elif self.mode == "Simulation":
                if self.manual_running:
                    self.Simulation_time += 1
                current_time = self.format_time(self.Simulation_time)
            elif self.mode == "stopwatch":
                if self.manual_running:
                    self.stopwatch_time += 1
                current_time = self.format_time(self.stopwatch_time)
            elif self.mode == "timer":
                if self.manual_running and self.timer_time > 0:
                    self.timer_time -= 1
                current_time = self.format_time(self.timer_time)
            else:
                current_time = "00:00:00"

            if not self.show_seconds:
                current_time = current_time[:5]

            self.timer_label.config(text=current_time)
            self.update_status_display()
            time.sleep(1)

    def format_time(self, seconds):
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        return f"{h:02}:{m:02}:{s:02}"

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

        self.log_text = scrolledtext.ScrolledText(log_window, wrap=tk.WORD, font=("Arial", 16), 
                                                 bg=self.bg_color, fg=self.clock_color, 
                                                 insertbackground=self.clock_color)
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
        display_window.geometry("400x450")  # Made bigger
        display_window.configure(bg=self.bg_color)

        # Main title
        title_label = tk.Label(display_window, text="Display Settings", 
                              font=("Arial", 18, "bold"), 
                              bg=self.bg_color, fg=self.clock_color)
        title_label.pack(pady=15)

        # Section: Background color
        bg_frame = tk.Frame(display_window, bg=self.bg_color)
        bg_frame.pack(pady=10)
        
        tk.Label(bg_frame, text="Background Color:", 
                font=("Arial", 16), bg=self.bg_color, fg=self.clock_color).pack(pady=5)
        tk.Button(bg_frame, text="Choose Background Color", 
                 font=("Arial", 14), bg=self.clock_color, fg=self.bg_color,
                 command=self.choose_background_color).pack(pady=5)

        # Section: Clock color
        clock_frame = tk.Frame(display_window, bg=self.bg_color)
        clock_frame.pack(pady=10)
        
        tk.Label(clock_frame, text="Clock Color:", 
                font=("Arial", 16), bg=self.bg_color, fg=self.clock_color).pack(pady=5)
        tk.Button(clock_frame, text="Choose Clock Color", 
                 font=("Arial", 14), bg=self.clock_color, fg=self.bg_color,
                 command=self.choose_clock_color).pack(pady=5)

        # Section: Screen controls
        screen_frame = tk.Frame(display_window, bg=self.bg_color)
        screen_frame.pack(pady=15)
        
        tk.Label(screen_frame, text="Screen Controls:", 
                font=("Arial", 16), bg=self.bg_color, fg=self.clock_color).pack(pady=5)
        
        button_frame = tk.Frame(screen_frame, bg=self.bg_color)
        button_frame.pack(pady=5)
        
        tk.Button(button_frame, text="Enter Fullscreen", 
                 font=("Arial", 14), bg=self.clock_color, fg=self.bg_color,
                 command=self.enter_fullscreen).pack(pady=3)
        tk.Button(button_frame, text="Exit Fullscreen", 
                 font=("Arial", 14), bg=self.clock_color, fg=self.bg_color,
                 command=self.exit_fullscreen).pack(pady=3)

    def choose_background_color(self):
        color = colorchooser.askcolor(title="Pick Background Color")[1]
        if color:
            self.bg_color = color
            self.update_all_colors()
            self.save_config()

    def choose_clock_color(self):
        color = colorchooser.askcolor(title="Pick Clock Color")[1]
        if color:
            self.clock_color = color
            self.update_all_colors()
            self.save_config()

    def update_all_colors(self):
        """Update all UI elements with new colors"""
        # Main window elements
        self.root.configure(bg=self.bg_color)
        self.top_frame.configure(bg=self.bg_color)
        self.timer_label.configure(bg=self.bg_color, fg=self.clock_color)
        self.mode_label.configure(bg=self.bg_color, fg=self.clock_color)
        self.status_frame.configure(bg=self.bg_color)
        self.status_label.configure(bg=self.bg_color)
        self.menu_button.configure(bg=self.clock_color, fg=self.bg_color)
        
        # Update menu colors
        self.menu.configure(bg=self.bg_color, fg=self.clock_color)
        # Update submenu colors
        for i in range(self.menu.index('end') + 1):
            try:
                submenu = self.menu.entryconfig(i, 'menu')[4]
                if submenu:
                    submenu.configure(bg=self.bg_color, fg=self.clock_color)
            except:
                pass

    def enter_fullscreen(self):
        self.is_fullscreen = True
        self.root.attributes('-fullscreen', True)
        self.root.after(100, self.update_scale)

    def exit_fullscreen(self):
        self.is_fullscreen = False
        self.root.attributes('-fullscreen', False)
        
        # Set window to half the screen size
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        
        window_width = screen_width // 2
        window_height = screen_height // 2
        
        # Center the window
        x = (screen_width - window_width) // 2
        y = (screen_height - window_height) // 2
        
        self.root.geometry(f"{window_width}x{window_height}+{x}+{y}")
        self.root.after(100, self.update_scale)

    def open_configuration(self):
        config_window = Toplevel(self.root)
        config_window.title("Configuration")
        config_window.geometry("350x400")
        config_window.configure(bg=self.bg_color)

        # Apply color scheme to configuration window
        tk.Button(config_window, text="Start/Stop", font=("Arial", 14), 
                 bg=self.clock_color, fg=self.bg_color, command=self.toggle_run).pack(pady=5)
        tk.Button(config_window, text="Reset", font=("Arial", 14), 
                 bg=self.clock_color, fg=self.bg_color, command=self.reset_all).pack(pady=5)
        tk.Button(config_window, text="Real Time", font=("Arial", 12), width=20,
                 bg=self.clock_color, fg=self.bg_color,
                 command=lambda: self.set_mode("real")).pack(pady=2)
        tk.Button(config_window, text="Simulation Time", font=("Arial", 12), width=20,
                 bg=self.clock_color, fg=self.bg_color,
                 command=self.Simulation_time_selector).pack(pady=2)
        tk.Button(config_window, text="Stopwatch", font=("Arial", 12), width=20,
                 bg=self.clock_color, fg=self.bg_color,
                 command=lambda: self.set_mode("stopwatch")).pack(pady=2)
        tk.Button(config_window, text="Timer", font=("Arial", 12), width=20,
                 bg=self.clock_color, fg=self.bg_color,
                 command=self.timer_time_selector).pack(pady=2)
        tk.Button(config_window, text="Toggle Seconds Display", font=("Arial", 12),
                 bg=self.clock_color, fg=self.bg_color,
                 command=self.toggle_seconds_display).pack(pady=5)

    def toggle_seconds_display(self):
        self.show_seconds = not self.show_seconds

    def toggle_run(self):
        self.manual_running = not self.manual_running
        self.update_status_display()

    def reset_all(self):
        if hasattr(self, 'last_log'):
            confirm = messagebox.askyesno(
                "Reset",
                f"Last log: {self.last_log}\nClick 'Yes' to reset to that mode and time?"
            )
            if confirm:
                mode = self.last_mode
                time_val = self.last_time
                self.set_mode(mode)
                if mode == "Simulation":
                    self.Simulation_time = time_val
                elif mode == "timer":
                    self.timer_time = time_val
                elif mode == "stopwatch":
                    self.stopwatch_time = time_val
                self.manual_running = True

    def set_mode(self, mode):
        self.last_mode = self.mode
        if self.mode == "Simulation":
            self.last_time = self.Simulation_time
        elif self.mode == "timer":
            self.last_time = self.timer_time
        elif self.mode == "stopwatch":
            self.last_time = self.stopwatch_time

        self.mode = mode
        self.manual_running = (mode != "real")
        self.mode_label.config(text=f"Mode: {'Real Time' if mode == 'real' else mode.capitalize()}")
        self.log_entry(f"Switched to {mode.capitalize()} mode")
        if mode == "stopwatch":
            self.stopwatch_time = 0
        elif mode == "timer":
            self.timer_time = 0
        
        self.update_status_display()

    def Simulation_time_selector(self):
        self.create_time_selector("Simulation")

    def timer_time_selector(self):
        self.create_time_selector("timer")

    def create_time_selector(self, mode):
        win = Toplevel(self.root)
        win.title(f"Set {'Simulation' if mode == 'Simulation' else 'Timer'} Time")
        win.geometry("320x250")
        win.configure(bg=self.bg_color)

        time_digits = [0, 0, 0, 0, 0, 0]  # HHMMSS
        cursor_index = [4]  # Start on seconds
        blink_state = [True]
        label_var = tk.StringVar()

        def update_display():
            disp = ""
            for i, digit in enumerate(time_digits):
                if i == cursor_index[0] and blink_state[0]:
                    disp += " "
                else:
                    disp += str(digit)
                if i == 1 or i == 3:
                    disp += ":"
            label_var.set(disp)

        def blink():
            blink_state[0] = not blink_state[0]
            update_display()
            win.after(500, blink)

        def move_left():
            cursor_index[0] = max(0, cursor_index[0] - 1)
            update_display()

        def move_right():
            cursor_index[0] = min(5, cursor_index[0] + 1)
            update_display()

        def adjust(up=True):
            i = cursor_index[0]
            h = time_digits[0]*10 + time_digits[1]
            m = time_digits[2]*10 + time_digits[3]
            s = time_digits[4]*10 + time_digits[5]

            if i in [0, 1]:  # Hours
                h = (h + (1 if up else -1)) % 24
            elif i in [2, 3]:  # Minutes
                m += 1 if up else -1
                if m >= 60:
                    m = 0
                    h = (h + 1) % 24
                elif m < 0:
                    m = 59
                    h = (h - 1) % 24
            elif i in [4, 5]:  # Seconds
                s += 1 if up else -1
                if s >= 60:
                    s = 0
                    m += 1
                    if m >= 60:
                        m = 0
                        h = (h + 1) % 24
                elif s < 0:
                    s = 59
                    m -= 1
                    if m < 0:
                        m = 59
                        h = (h - 1) % 24

            time_digits[0], time_digits[1] = divmod(h, 10)
            time_digits[2], time_digits[3] = divmod(m, 10)
            time_digits[4], time_digits[5] = divmod(s, 10)
            update_display()

        display = tk.Label(win, textvariable=label_var, font=("Courier New", 40),
                          bg=self.bg_color, fg=self.clock_color)
        display.pack(pady=10)

        btn_frame = tk.Frame(win, bg=self.bg_color)
        btn_frame.pack()

        tk.Button(btn_frame, text="⬅", width=4, bg=self.clock_color, fg=self.bg_color,
                 command=move_left).grid(row=1, column=0, padx=5)
        tk.Button(btn_frame, text="➡", width=4, bg=self.clock_color, fg=self.bg_color,
                 command=move_right).grid(row=1, column=2, padx=5)
        tk.Button(btn_frame, text="🔼", width=4, bg=self.clock_color, fg=self.bg_color,
                 command=lambda: adjust(True)).grid(row=0, column=1)
        tk.Button(btn_frame, text="🔽", width=4, bg=self.clock_color, fg=self.bg_color,
                 command=lambda: adjust(False)).grid(row=2, column=1)

        def confirm():
            h = time_digits[0]*10 + time_digits[1]
            m = time_digits[2]*10 + time_digits[3]
            s = time_digits[4]*10 + time_digits[5]
            total = h*3600 + m*60 + s
            time_str = self.format_time(total)
            if mode == "Simulation":
                self.Simulation_time = total
                self.mode = "Simulation"
                self.log_entry(f"Set Simulation Time to {time_str}")
            else:
                self.timer_time = total
                self.mode = "timer"
                self.log_entry(f"Set Timer to {time_str}")
            self.timer_label.config(text=self.format_time(total))
            self.mode_label.config(text=f"Mode: {'Simulation Time' if mode == 'Simulation' else 'Timer'}")
            self.last_mode = self.mode
            self.last_time = total
            self.update_status_display()
            win.destroy()

        tk.Button(win, text="Set Time", font=("Arial", 12), 
                 bg=self.clock_color, fg=self.bg_color, command=confirm).pack(pady=10)

        update_display()
        blink()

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
                self.set_mode("Simulation")
                self.Simulation_time = hours * 3600 + minutes * 60 + seconds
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
    
    # Bind escape key to exit fullscreen
    root.bind('<Escape>', lambda e: app.exit_fullscreen())
    
    root.mainloop()

if __name__ == "__main__":
    main()