import tkinter as tk
from tkinter import Menu, Toplevel, scrolledtext, colorchooser, messagebox
import time
import threading
import json
import os
import pigpio
import subprocess

try:
    subprocess.run(["sudo", "pigpiod"], check=True)
except Exception as e:
    print(f"Failed to start pigpiod: {e}")

CONFIG_FILE = "timer_config.json"


class IRDecoder:
    def __init__(self, gpio_pin, callback_fn):
        self.pi = pigpio.pi()
        if not self.pi.connected:
            raise RuntimeError("Could not connect to pigpio daemon")

        self.gpio_pin = gpio_pin
        self.callback_fn = callback_fn
        self.pi.set_mode(self.gpio_pin, pigpio.INPUT)
        self.pi.set_pull_up_down(self.gpio_pin, pigpio.PUD_UP)

        # Initialize timeout_timer BEFORE calling reset_decoder
        self.timeout_timer = None

        # IR receiving variables
        self.reset_decoder()
        self.last_edge_time = 0
        self.timeout_threshold = 150000  # 150ms timeout
        self.min_pulses = 66  # Minimum pulses for a valid NEC command

        # Set up callback for both edges
        self.cb = self.pi.callback(self.gpio_pin, pigpio.EITHER_EDGE, self._edge_callback)

        print(f"IR Decoder initialized on GPIO {gpio_pin}")

    def reset_decoder(self):
        """Reset the decoder state completely"""
        self.pulse_times = []
        self.bits = ""
        self.state = "IDLE"
        self.last_edge_time = 0

        # Cancel any pending timeout - only if timeout_timer exists
        if hasattr(self, 'timeout_timer') and self.timeout_timer:
            self.timeout_timer.cancel()
            self.timeout_timer = None

    def _edge_callback(self, gpio, level, tick):
        current_time = tick

        # If this is the first edge or we've been idle, start fresh
        if self.state == "IDLE" or self.last_edge_time == 0:
            self.reset_decoder()  # Clear any stale data
            self.state = "RECEIVING"
            self.last_edge_time = current_time
            return

        # Calculate time difference since last edge
        diff = pigpio.tickDiff(self.last_edge_time, current_time)

        # Check for timeout (gap too large indicates end of transmission)
        if diff > self.timeout_threshold:
            print(f"[IR] Timeout detected ({diff}μs), processing buffer")
            self._process_buffer()
            self.reset_decoder()
            self.state = "RECEIVING"
            self.last_edge_time = current_time
            return

        # Add pulse time to buffer
        self.pulse_times.append(diff)
        self.last_edge_time = current_time

        # Prevent memory overflow
        if len(self.pulse_times) > 150:
            print("[IR] Buffer overflow, resetting")
            self.reset_decoder()
            return

        # Set/reset timeout timer for incomplete transmissions
        if self.timeout_timer:
            self.timeout_timer.cancel()

        # Use threading.Timer for timeout handling
        self.timeout_timer = threading.Timer(0.2, self._timeout_handler)  # 200ms timeout
        self.timeout_timer.start()

    def _timeout_handler(self):
        """Handle timeout - process any accumulated pulses"""
        if len(self.pulse_times) > 0:
            print(f"[IR] Timeout handler triggered with {len(self.pulse_times)} pulses")
            self._process_buffer()
        self.reset_decoder()

    def _process_buffer(self):
        """Process the accumulated pulse buffer"""
        if len(self.pulse_times) >= self.min_pulses:
            print(f"[IR] Processing {len(self.pulse_times)} pulses")
            self.decode_nec_protocol()
        else:
            print(f"[IR] Ignoring short burst: {len(self.pulse_times)} pulses (need {self.min_pulses})")

    def decode_nec_protocol(self):
        try:
            pulses = self.pulse_times.copy()  # Work with a copy to avoid race conditions

            if len(pulses) < 66:  # Need at least 33 mark/space pairs + header
                print(f"[IR] Too few pulses: {len(pulses)}")
                return

            # Check for NEC start sequence (9ms mark + 4.5ms space)
            # Allow for ±25% tolerance in timing
            start_mark = pulses[0]
            start_space = pulses[1]

            if not (6750 < start_mark < 11250 and 3375 < start_space < 5625):
                print(f"[IR] Invalid start sequence: mark={start_mark}μs, space={start_space}μs")
                return

            # Decode data bits starting after header
            bits = ""
            pulse_index = 2

            # Process 32 data bits
            for bit_num in range(32):
                if pulse_index + 1 >= len(pulses):
                    print(f"[IR] Insufficient pulses for bit {bit_num}")
                    break

                mark_time = pulses[pulse_index]
                space_time = pulses[pulse_index + 1]
                pulse_index += 2

                # Verify mark timing (should be ~560μs, allow ±40% tolerance)
                if not (336 < mark_time < 784):
                    print(f"[IR] Invalid mark timing at bit {bit_num}: {mark_time}μs")
                    continue

                # Decode space timing
                if 336 < space_time < 900:  # Short space (~560μs) = bit 0
                    bits += "0"
                elif 1100 < space_time < 2300:  # Long space (~1690μs) = bit 1
                    bits += "1"
                else:
                    print(f"[IR] Invalid space timing at bit {bit_num}: {space_time}μs")
                    continue

            if len(bits) == 32:
                try:
                    cmd = int(bits, 2)
                    print(f"[IR] Successfully decoded: {cmd:#010x} (bits: {bits})")

                    # Call the callback in the main thread to avoid threading issues
                    import threading
                    if threading.current_thread() is threading.main_thread():
                        self.callback_fn(cmd)
                    else:
                        # Use after_idle to ensure callback runs in main thread
                        try:
                            self.callback_fn(cmd)
                        except:
                            print("[IR] Callback execution failed")

                except ValueError as e:
                    print(f"[IR] Bit conversion error: {e}")
            else:
                print(f"[IR] Wrong number of bits decoded: {len(bits)} (expected 32)")

        except Exception as e:
            print(f"[IR] Decode error: {e}")

    def handle_ir_command(self, cmd):
        """Handle IR commands from the remote"""
        print(f"[IR] Raw received: {cmd:#010x}")

        # Extract data according to Arduino's packing format
        command = (cmd >> 24) & 0xFF
        hours = (cmd >> 18) & 0x3F
        minutes = (cmd >> 12) & 0x3F
        seconds = (cmd >> 6) & 0x3F

        print(f"[IR] Decoded - Command: {command:#04x}, Time: {hours:02}:{minutes:02}:{seconds:02}")

        try:
            if command == 0x34:  # Set simulation time
                total_seconds = hours * 3600 + minutes * 60 + (seconds if seconds != 0x3F else 0)
                self.simulation_time = total_seconds
                self.last_simulation_time = total_seconds

                # Handle seconds display for simulation
                if seconds == 0x3F:
                    self.show_sim_seconds = False
                else:
                    self.show_sim_seconds = True

                # Don't start the timer automatically - just set it
                print(f"[IR] Set Simulation Time to {hours:02}:{minutes:02}:{seconds:02 if seconds != 0x3F else 'XX'}")

            elif command == 0x37:  # Set countdown timer
                total_seconds = hours * 3600 + minutes * 60 + (seconds if seconds != 0x3F else 0)
                self.timer_time = total_seconds
                self.last_timer_time = total_seconds

                # Handle seconds display for timer
                if seconds == 0x3F:
                    self.show_timer_seconds = False
                else:
                    self.show_timer_seconds = True

                # Reset timer finished state and don't start automatically
                self.timer_finished = False
                print(f"[IR] Set Timer to {hours:02}:{minutes:02}:{seconds:02 if seconds != 0x3F else 'XX'}")

            elif command == 0x36:  # Start/Stop both timers
                self.toggle_unified_timer()
                print(f"[IR] {'Started' if self.simulation_running or self.timer_running else 'Stopped'} both timers")

            elif command == 0x35:  # Reset both timers
                self.reset_unified_timer()
                print("[IR] Reset both timers")

            else:
                print(f"[IR] Unknown command 0x{command:02X}")

        except Exception as e:
            print(f"[IR] Command handler error: {e}")

    def cleanup(self):
        """Cleanup resources"""
        if hasattr(self, 'timeout_timer') and self.timeout_timer:
            self.timeout_timer.cancel()
            self.timeout_timer = None

        if hasattr(self, 'cb'):
            self.cb.cancel()

        if hasattr(self, 'pi'):
            self.pi.stop()


class TimerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Clockwork Timer App")
        self.root.attributes('-fullscreen', True)

        #   NEW
        self.show_sim_seconds = True
        self.show_timer_seconds = True

        # DEFAULT SETTINGS
        self.running = True  # real time running
        self.simulation_running = False  # sim and timer not running
        self.timer_running = False
        self.simulation_time = 0  # sim and timer time = 0
        self.timer_time = 0
        self.show_seconds = True  # show seconds
        self.is_fullscreen = True  # show full screen
        self.timer_finished = False  # timer NOT finished
        self.blink_state = True  # blinks when timer is up

        self.last_simulation_time = 0
        self.last_timer_time = 0

        self.bg_color = "#ddd"
        self.clock_color = "#000"

        self.config_window = None
        self.display_window = None

        #   SETUP FUNCTIONS
        self.load_config()
        self.setup_ui()
        self.update_scale()

        clock_thread = threading.Thread(target=self.update_time)
        clock_thread.daemon = True
        clock_thread.start()

        self.blink_timer()

    # returns a scaling factor. 1.5 for full screen. 1.0 for windowed.
    def get_window_scale_factor(self):
        if self.is_fullscreen:
            return 1.5
        else:
            return 1.0

    # calculate font sizes based on current scale factor
    def get_scaled_font_size(self, base_size):
        return int(base_size * self.get_window_scale_factor())

    #   calculates window dimensions based on current scale factor
    def get_scaled_geometry(self, width, height):
        scale = self.get_window_scale_factor()
        return f"{int(width * scale)}x{int(height * scale)}"

    #   creates main UI (menu button, sim display, timer display, status label)
    def setup_ui(self):
        self.root.configure(bg=self.bg_color)

        self.top_frame = tk.Frame(self.root, bg=self.bg_color)
        self.top_frame.pack(fill=tk.X, anchor='n')

        self.menu_button = tk.Menubutton(self.top_frame, text="☰", relief=tk.RAISED,
                                         font=("Arial", 28), bg=self.clock_color,
                                         fg=self.bg_color, direction='below')
        self.menu_button.pack(side=tk.LEFT, padx=10, pady=10)

        self.menu = Menu(self.menu_button, tearoff=0, font=("Arial", 35),
                         bg=self.bg_color, fg=self.clock_color)

        settings_menu = Menu(self.menu, tearoff=0, font=("Arial", 27),
                             bg=self.bg_color, fg=self.clock_color)
        settings_menu.add_command(label="Configuration", command=self.open_configuration)
        settings_menu.add_command(label="Display", command=self.open_display)
        self.menu.add_cascade(label="Settings", menu=settings_menu)
        self.menu_button.config(menu=self.menu)

        self.main_frame = tk.Frame(self.root, bg=self.bg_color)
        self.main_frame.place(relx=0.5, rely=0.5, anchor='center')

        self.sim_label = tk.Label(self.main_frame, text="Simulation Time",
                                  font=("Arial", 24, "bold"),
                                  bg=self.bg_color, fg=self.clock_color)
        self.sim_label.pack(pady=(0, 10))

        self.sim_timer_label = tk.Label(self.main_frame, text="00:00:00",
                                        font=("Courier New", 300, "bold"),
                                        bg=self.bg_color, fg=self.clock_color)
        self.sim_timer_label.pack(pady=(0, 30))

        self.timer_label_text = tk.Label(self.main_frame, text="Timer",
                                         font=("Arial", 24, "bold"),
                                         bg=self.bg_color, fg=self.clock_color)
        self.timer_label_text.pack(pady=(0, 10))

        self.timer_display_label = tk.Label(self.main_frame, text="00:00:00",
                                            font=("Courier New", 250, "bold"),
                                            bg=self.bg_color, fg=self.clock_color)
        self.timer_display_label.pack(pady=(0, 20))

        self.bottom_frame = tk.Frame(self.root, bg=self.bg_color)
        self.bottom_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=20)

        self.unified_status_label = tk.Label(self.bottom_frame, text="PAUSED",
                                             font=("Arial", 20, "bold"),
                                             bg=self.bg_color, fg="#FF6600")
        self.unified_status_label.pack()

        self.root.bind('<Configure>', self.on_window_resize)

    # Makes the countdown timer display blink red when it reaches zero
    def blink_timer(self):
        if self.timer_finished:
            self.blink_state = not self.blink_state
            if self.blink_state:
                self.timer_display_label.config(fg="#FF0000")
            else:
                self.timer_display_label.config(fg=self.clock_color)
        else:
            self.timer_display_label.config(fg=self.clock_color)

        self.root.after(500, self.blink_timer)

    #   Dynamically adjusts font sizes for all UI elements
    #   based on current window size and fullscreen status.
    def update_scale(self):
        width = self.root.winfo_width()
        height = self.root.winfo_height()

        if width <= 1 or height <= 1:
            self.root.after(100, self.update_scale)
            return

        if self.is_fullscreen:
            menu_font_size = 26
            section_font_size = 48
            sim_timer_font_size = 270
            timer_font_size = 210
            status_font_size = 36
        else:
            base_width = 1920
            base_height = 1080

            scale_x = width / base_width
            scale_y = height / base_height
            scale = min(scale_x, scale_y)

            menu_font_size = max(12, int(28 * scale))
            section_font_size = max(10, int(24 * scale))
            sim_timer_font_size = max(28, int(170 * scale))
            timer_font_size = max(24, int(140 * scale))
            status_font_size = max(10, int(20 * scale))

        self.menu_button.config(font=("Arial", menu_font_size))
        self.sim_label.config(font=("Arial", section_font_size, "bold"))
        self.sim_timer_label.config(font=("Courier New", sim_timer_font_size, "bold"))
        self.timer_label_text.config(font=("Arial", section_font_size, "bold"))
        self.timer_display_label.config(font=("Courier New", timer_font_size, "bold"))
        self.unified_status_label.config(font=("Arial", status_font_size, "bold"))

    #   Handles window resize events by calling update_scale after a short delay.
    def on_window_resize(self, event):
        if event.widget == self.root:
            self.root.after(50, self.update_scale)

    # updates the status label to show whether timers are running or paused
    def update_status_display(self):
        if self.simulation_running or self.timer_running:
            status_text = "RUNNING"
            self.unified_status_label.config(text=status_text, fg="#00AA00")
        else:
            self.unified_status_label.config(text="PAUSED", fg="#FF6600")

    # Loads saved background and clock colors from a JSON configuration file.
    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    data = json.load(f)
                    self.bg_color = data.get("bg_color", self.bg_color)
                    self.clock_color = data.get("clock_color", self.clock_color)
            except Exception as e:
                pass

    # Saves current color settings to the configuration file.
    def save_config(self):
        data = {
            "bg_color": self.bg_color,
            "clock_color": self.clock_color
        }
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f)

    # Main timer loop that runs in a separate thread,
    # updating both timers every second and handling timer completion.
    def update_time(self):
        while True:
            if self.simulation_running:
                self.simulation_time += 1
            sim_time = self.format_time(self.simulation_time)

            if self.timer_running and self.timer_time > 0:
                self.timer_time -= 1
                if self.timer_time == 0:
                    self.timer_finished = True
                    self.timer_running = False
            elif self.timer_time == 0 and not self.timer_finished:
                pass
            else:
                self.timer_finished = False

            timer_time = self.format_time(self.timer_time)
            #   NEW
            if not self.show_sim_seconds:
                sim_time = sim_time[:5]  # Remove seconds from simulation display
            if not self.show_timer_seconds:
                timer_time = timer_time[:5]  # Remove seconds from timer display

            self.sim_timer_label.config(text=sim_time)
            self.timer_display_label.config(text=timer_time)
            self.update_status_display()
            time.sleep(1)

    #   Converts seconds into HH:MM:SS format for display.
    def format_time(self, seconds):
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        return f"{h:02}:{m:02}:{s:02}"

    # Opens a display settings window for customizing colors and fullscreen options.
    def open_display(self):
        # Close existing display window if it exists
        if self.display_window and self.display_window.winfo_exists():
            self.display_window.destroy()
            self.display_window = None
    
        # Close configuration window if it's open
        if self.config_window and self.config_window.winfo_exists():
            self.config_window.destroy()
            self.config_window = None

        display_window = Toplevel(self.root)
        display_window.title("Display Settings")
        display_window.geometry(self.get_scaled_geometry(600, 600))  # Increased from 450x450
        display_window.configure(bg=self.bg_color)
        display_window.resizable(False, False)

        self.display_window = display_window

        def on_closing():
            self.display_window = None
            display_window.destroy()

        display_window.protocol("WM_DELETE_WINDOW", on_closing)

        scale = self.get_window_scale_factor()
        scaled_padding = int(25 * scale)  # Increased from 20
        scaled_small_padding = int(15 * scale)  # Increased from 10

        title_frame = tk.Frame(display_window, bg=self.clock_color, height=int(80 * scale))  # Increased from 60
        title_frame.pack(fill=tk.X, pady=(0, scaled_padding))
        title_frame.pack_propagate(False)

        title_label = tk.Label(title_frame, text="🎨 Display Settings",
                               font=("Arial", self.get_scaled_font_size(24), "bold"),  # Increased from 20
                               bg=self.clock_color, fg=self.bg_color)
        title_label.pack(expand=True)

        main_container = tk.Frame(display_window, bg=self.bg_color)
        main_container.pack(fill=tk.BOTH, expand=True, padx=scaled_padding, pady=scaled_small_padding)

        colors_section = tk.LabelFrame(main_container, text="Color Settings",
                                       font=("Arial", self.get_scaled_font_size(18), "bold"),  # Increased from 14
                                       bg=self.bg_color, fg=self.clock_color,
                                       bd=3, relief=tk.GROOVE, padx=int(20 * scale),
                                       pady=int(20 * scale))  # Increased padding
        colors_section.pack(fill=tk.X, pady=(0, int(20 * scale)))  # Increased from 15

        bg_button_frame = tk.Frame(colors_section, bg=self.bg_color)
        bg_button_frame.pack(fill=tk.X, pady=(0, scaled_small_padding))

        tk.Label(bg_button_frame, text="Background Color:",
                 font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                 bg=self.bg_color, fg=self.clock_color).pack(anchor=tk.W)
        tk.Button(bg_button_frame, text="🎨 Choose Background Color",
                  font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                  bg="#4CAF50", fg="white",
                  relief=tk.RAISED, bd=3,  # Increased border
                  padx=scaled_padding, pady=int(10 * scale),  # Increased padding
                  command=self.choose_background_color).pack(fill=tk.X, pady=(int(8 * scale), 0))

        clock_button_frame = tk.Frame(colors_section, bg=self.bg_color)
        clock_button_frame.pack(fill=tk.X)

        tk.Label(clock_button_frame, text="Clock Color:",
                 font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                 bg=self.bg_color, fg=self.clock_color).pack(anchor=tk.W)
        tk.Button(clock_button_frame, text="🕐 Choose Clock Color",
                  font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                  bg="#2196F3", fg="white",
                  relief=tk.RAISED, bd=3,  # Increased border
                  padx=scaled_padding, pady=int(10 * scale),  # Increased padding
                  command=self.choose_clock_color).pack(fill=tk.X, pady=(int(8 * scale), 0))

        screen_section = tk.LabelFrame(main_container, text="Screen Controls",
                                       font=("Arial", self.get_scaled_font_size(18), "bold"),  # Increased from 14
                                       bg=self.bg_color, fg=self.clock_color,
                                       bd=3, relief=tk.GROOVE, padx=int(20 * scale),
                                       pady=int(20 * scale))  # Increased padding
        screen_section.pack(fill=tk.X)

        fullscreen_button_frame = tk.Frame(screen_section, bg=self.bg_color)
        fullscreen_button_frame.pack(fill=tk.X)

        tk.Button(fullscreen_button_frame, text="🔲 Enter Fullscreen",
                  font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                  bg="#FF9800", fg="white",
                  relief=tk.RAISED, bd=3,  # Increased border
                  padx=scaled_padding, pady=int(10 * scale),  # Increased padding
                  command=self.enter_fullscreen).pack(side=tk.LEFT, padx=(0, scaled_small_padding), fill=tk.X,
                                                      expand=True)

        tk.Button(fullscreen_button_frame, text="🗔 Exit Fullscreen",
                  font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                  bg="#9C27B0", fg="white",
                  relief=tk.RAISED, bd=3,  # Increased border
                  padx=scaled_padding, pady=int(10 * scale),  # Increased padding
                  command=self.exit_fullscreen).pack(side=tk.RIGHT, fill=tk.X, expand=True)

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
        self.root.configure(bg=self.bg_color)
        self.top_frame.configure(bg=self.bg_color)
        self.main_frame.configure(bg=self.bg_color)
        self.bottom_frame.configure(bg=self.bg_color)

        self.sim_label.configure(bg=self.bg_color, fg=self.clock_color)
        self.sim_timer_label.configure(bg=self.bg_color, fg=self.clock_color)

        self.timer_label_text.configure(bg=self.bg_color, fg=self.clock_color)
        if not self.timer_finished:
            self.timer_display_label.configure(bg=self.bg_color, fg=self.clock_color)
        else:
            self.timer_display_label.configure(bg=self.bg_color)

        self.unified_status_label.configure(bg=self.bg_color)

        self.menu_button.configure(bg=self.clock_color, fg=self.bg_color)

        self.menu.configure(bg=self.bg_color, fg=self.clock_color)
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

        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()

        window_width = screen_width // 2
        window_height = screen_height // 2

        x = (screen_width - window_width) // 2
        y = (screen_height - window_height) // 2

        self.root.geometry(f"{window_width}x{window_height}+{x}+{y}")
        self.root.after(100, self.update_scale)

    #  Opens a configuration window with timer controls,
    #  time setting options, and display preferences.

    def open_configuration(self):
        # Close existing configuration window if it exists
        if self.config_window and self.config_window.winfo_exists():
            self.config_window.destroy()
            self.config_window = None
    
        # Close display window if it's open
        if self.display_window and self.display_window.winfo_exists():
            self.display_window.destroy()
            self.display_window = None

        config_window = Toplevel(self.root)
        config_window.title("Configuration")
        config_window.geometry(self.get_scaled_geometry(600, 800))  # Increased from 450x650
        config_window.configure(bg=self.bg_color)
        config_window.resizable(False, False)

        self.config_window = config_window

        def on_closing():
            self.config_window = None
            config_window.destroy()

        config_window.protocol("WM_DELETE_WINDOW", on_closing)

        scale = self.get_window_scale_factor()
        scaled_padding = int(25 * scale)  # Increased from 20
        scaled_small_padding = int(15 * scale)  # Increased from 10

        title_frame = tk.Frame(config_window, bg=self.clock_color, height=int(80 * scale))  # Increased from 60
        title_frame.pack(fill=tk.X, pady=(0, scaled_padding))
        title_frame.pack_propagate(False)

        title_label = tk.Label(title_frame, text="Configuration Settings",
                               font=("Arial", self.get_scaled_font_size(24), "bold"),  # Increased from 20
                               bg=self.clock_color, fg=self.bg_color)
        title_label.pack(expand=True)

        main_container = tk.Frame(config_window, bg=self.bg_color)
        main_container.pack(fill=tk.BOTH, expand=True, padx=scaled_padding, pady=scaled_small_padding)

        controls_section = tk.LabelFrame(main_container, text="Timer Controls",
                                         font=("Arial", self.get_scaled_font_size(18), "bold"),  # Increased from 14
                                         bg=self.bg_color, fg=self.clock_color,
                                         bd=3, relief=tk.GROOVE, padx=int(20 * scale),
                                         pady=int(20 * scale))  # Increased padding
        controls_section.pack(fill=tk.X, pady=(0, int(20 * scale)))  # Increased from 15

        button_frame = tk.Frame(controls_section, bg=self.bg_color)
        button_frame.pack(fill=tk.X)

        self.start_stop_button = tk.Button(button_frame, text="▶️ Start / ⏸️ Stop",
                                           font=("Arial", self.get_scaled_font_size(18), "bold"),  # Increased from 14
                                           bg="#4CAF50", fg="white",
                                           relief=tk.RAISED, bd=3,
                                           padx=scaled_padding, pady=int(12 * scale),  # Increased padding
                                           command=self.toggle_unified_timer)
        self.start_stop_button.pack(side=tk.LEFT, padx=(0, scaled_small_padding), fill=tk.X, expand=True)

        reset_button = tk.Button(button_frame, text="🔄 Reset",
                                 font=("Arial", self.get_scaled_font_size(18), "bold"),  # Increased from 14
                                 bg="#FF5722", fg="white",
                                 relief=tk.RAISED, bd=3,
                                 padx=scaled_padding, pady=int(12 * scale),  # Increased padding
                                 command=self.reset_unified_timer)
        reset_button.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        time_section = tk.LabelFrame(main_container, text="Time Settings",
                                     font=("Arial", self.get_scaled_font_size(18), "bold"),  # Increased from 14
                                     bg=self.bg_color, fg=self.clock_color,
                                     bd=3, relief=tk.GROOVE, padx=int(20 * scale),
                                     pady=int(20 * scale))  # Increased padding
        time_section.pack(fill=tk.X, pady=(0, int(20 * scale)))  # Increased from 15

        current_times_frame = tk.Frame(time_section, bg=self.bg_color)
        current_times_frame.pack(fill=tk.X, pady=(0, int(20 * scale)))  # Increased from 15

        tk.Label(current_times_frame, text="Current Times:",
                 font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                 bg=self.bg_color, fg=self.clock_color).pack(anchor=tk.W)

        self.sim_time_display = tk.Label(current_times_frame,
                                         text=f"Simulation: {self.format_time(self.simulation_time)}",
                                         font=("Courier New", self.get_scaled_font_size(14)),  # Increased from 11
                                         bg=self.bg_color, fg=self.clock_color)
        self.sim_time_display.pack(anchor=tk.W, padx=scaled_small_padding)

        self.timer_time_display = tk.Label(current_times_frame,
                                           text=f"Timer: {self.format_time(self.timer_time)}",
                                           font=("Courier New", self.get_scaled_font_size(14)),  # Increased from 11
                                           bg=self.bg_color, fg=self.clock_color)
        self.timer_time_display.pack(anchor=tk.W, padx=scaled_small_padding)

        time_buttons_frame = tk.Frame(time_section, bg=self.bg_color)
        time_buttons_frame.pack(fill=tk.X)

        sim_button = tk.Button(time_buttons_frame, text="🕐 Set Simulation Time",
                               font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                               bg="#2196F3", fg="white",
                               relief=tk.RAISED, bd=3,  # Increased border
                               padx=int(20 * scale), pady=int(10 * scale),  # Increased padding
                               command=self.simulation_time_selector)
        sim_button.pack(side=tk.LEFT, padx=(0, scaled_small_padding), fill=tk.X, expand=True)

        timer_button = tk.Button(time_buttons_frame, text="⏰ Set Timer",
                                 font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                                 bg="#FF9800", fg="white",
                                 relief=tk.RAISED, bd=3,  # Increased border
                                 padx=int(20 * scale), pady=int(10 * scale),  # Increased padding
                                 command=self.timer_time_selector)
        timer_button.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        display_section = tk.LabelFrame(main_container, text="Display Options",
                                        font=("Arial", self.get_scaled_font_size(18), "bold"),  # Increased from 14
                                        bg=self.bg_color, fg=self.clock_color,
                                        bd=3, relief=tk.GROOVE, padx=int(20 * scale),
                                        pady=int(20 * scale))  # Increased padding
        display_section.pack(fill=tk.X, pady=(0, int(20 * scale)))  # Increased from 15

        seconds_button = tk.Button(display_section, text="👁️ Toggle Seconds Display",
                                   font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                                   bg="#9C27B0", fg="white",
                                   relief=tk.RAISED, bd=3,  # Increased border
                                   padx=scaled_padding, pady=int(12 * scale),  # Increased padding
                                   command=self.toggle_seconds_display)
        seconds_button.pack(fill=tk.X)

        seconds_status = tk.Label(display_section,
                                  text=f"Seconds: {'Shown' if self.show_seconds else 'Hidden'}",
                                  font=("Arial", self.get_scaled_font_size(14)),  # Increased from 10
                                  bg=self.bg_color, fg=self.clock_color)
        seconds_status.pack(pady=(int(8 * scale), 0))  # Increased from 5

        def update_time_displays():
            if config_window.winfo_exists():
                self.sim_time_display.config(text=f"Simulation: {self.format_time(self.simulation_time)}")
                self.timer_time_display.config(text=f"Timer: {self.format_time(self.timer_time)}")
                seconds_status.config(text=f"Seconds: {'Shown' if self.show_seconds else 'Hidden'}")
                config_window.after(1000, update_time_displays)

        update_time_displays()

    # Starts or stops both the simulation timer and
    # countdown timer SIMULTANEOUSLY.
    def toggle_unified_timer(self):
        new_state = not (self.simulation_running or self.timer_running)
        self.simulation_running = new_state
        self.timer_running = new_state
        if new_state:
            self.timer_finished = False

    # Resets both timers to their last set values and stops them.
    def reset_unified_timer(self):
        self.simulation_time = self.last_simulation_time
        self.timer_time = self.last_timer_time
        self.simulation_running = False
        self.timer_running = False
        self.timer_finished = False

    # Toggles whether seconds are shown in the timer displays.
    def toggle_seconds_display(self):
        self.show_seconds = not self.show_seconds

    # Opens a time selector specifically for setting the simulation timer.
    def simulation_time_selector(self):
        self.create_time_selector("Simulation")

    # Opens a time selector specifically for setting the countdown timer.
    def timer_time_selector(self):
        self.create_time_selector("Timer")

    # Creates an interactive time picker interface
    # with arrow buttons and cursor navigation for setting hours,
    # minutes, and seconds.
    def create_time_selector(self, mode):
        win = Toplevel(self.root)
        win.title(f"Set {mode} Time")
        win.geometry(self.get_scaled_geometry(400, 320))  # Increased from 320x250
        win.configure(bg=self.bg_color)

        scale = self.get_window_scale_factor()
        scaled_padding = int(15 * scale)  # Increased from 10

        time_digits = [0, 0, 0, 0, 0, 0]
        cursor_index = [4]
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
            h = time_digits[0] * 10 + time_digits[1]
            m = time_digits[2] * 10 + time_digits[3]
            s = time_digits[4] * 10 + time_digits[5]

            if i in [0, 1]:
                h = (h + (1 if up else -1)) % 24
            elif i in [2, 3]:
                m += 1 if up else -1
                if m >= 60:
                    m = 0
                    h = (h + 1) % 24
                elif m < 0:
                    m = 59
                    h = (h - 1) % 24
            elif i in [4, 5]:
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
            h = time_digits[0] * 10 + time_digits[1]
            m = time_digits[2] * 10 + time_digits[3]
            s = time_digits[4] * 10 + time_digits[5]
            total = h * 3600 + m * 60 + s

            if mode == "Simulation":
                self.simulation_time = total
                self.last_simulation_time = total  # Update the reset variable
            else:
                self.timer_time = total
                self.last_timer_time = total  # Update the reset variable
                # Reset the timer finished state when setting new time
                self.timer_finished = False

            win.destroy()

        tk.Button(win, text="Set Time", font=("Arial", 12),
                  bg=self.clock_color, fg=self.bg_color, command=confirm).pack(pady=10)

        update_display()
        blink()

    def handle_ir_command(self, cmd):
        """Handle IR commands from the remote"""
        print(f"[IR] Raw received: {cmd:#010x}")

        # Extract data according to Arduino's packing format
        command = (cmd >> 24) & 0xFF
        hours = (cmd >> 18) & 0x3F
        minutes = (cmd >> 12) & 0x3F
        seconds = (cmd >> 6) & 0x3F

        print(f"[IR] Decoded - Command: {command:#04x}, Time: {hours:02}:{minutes:02}:{seconds:02}")

        try:
            if command == 0x34:  # Set simulation time
                total_seconds = hours * 3600 + minutes * 60 + (seconds if seconds != 0x3F else 0)
                self.simulation_time = total_seconds
                self.last_simulation_time = total_seconds

                # Handle seconds display for simulation
                if seconds == 0x3F:
                    self.show_sim_seconds = False
                else:
                    self.show_sim_seconds = True

                # Don't start the timer automatically - just set it
                print(f"[IR] Set Simulation Time to {hours:02}:{minutes:02}:{seconds:02 if seconds != 0x3F else 'XX'}")

            elif command == 0x37:  # Set countdown timer
                total_seconds = hours * 3600 + minutes * 60 + (seconds if seconds != 0x3F else 0)
                self.timer_time = total_seconds
                self.last_timer_time = total_seconds

                # Handle seconds display for timer
                if seconds == 0x3F:
                    self.show_timer_seconds = False
                else:
                    self.show_timer_seconds = True

                # Reset timer finished state and don't start automatically
                self.timer_finished = False
                print(f"[IR] Set Timer to {hours:02}:{minutes:02}:{seconds:02 if seconds != 0x3F else 'XX'}")

            elif command == 0x36:  # Start/Stop both timers
                self.toggle_unified_timer()
                print(f"[IR] {'Started' if self.simulation_running or self.timer_running else 'Stopped'} both timers")

            elif command == 0x35:  # Reset both timers
                self.reset_unified_timer()
                print("[IR] Reset both timers")

            else:
                print(f"[IR] Unknown command 0x{command:02X}")

        except Exception as e:
            print(f"[IR] Command handler error: {e}")

    def cleanup(self):
        """Cleanup function for graceful shutdown"""
        if hasattr(self, 'ir_decoder'):
            self.ir_decoder.cleanup()

# --- Main Application ---
def main():
    root = tk.Tk()
    app = TimerApp(root)

    try:
        ir_decoder = IRDecoder(17, app.handle_ir_command)
        app.ir_decoder = ir_decoder
    except Exception as e:
        print(f"Error initializing IR decoder: {e}")

    # Bind escape key to exit fullscreen
    root.bind('<Escape>', lambda e: app.exit_fullscreen())

    # Handle window closing properly
    def on_closing():
        if hasattr(app, 'cleanup'):
            app.cleanup()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)

    try:
        root.mainloop()
    except KeyboardInterrupt:
        print("Shutting down...")
        if hasattr(app, 'cleanup'):
            app.cleanup()


if __name__ == "__main__":
    main()