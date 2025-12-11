import tkinter as tk
from tkinter import Menu, Toplevel, scrolledtext, colorchooser, messagebox
import time
import threading
import json
import os
import subprocess
import select
import fcntl

CONFIG_FILE = "timer_config.json"

class LIRCReceiver:
    def __init__(self, callback_fn):
        self.callback_fn = callback_fn
        self.running = False
        self.process = None
        self.thread = None
        
    def start(self):
        """Start LIRC receiver process"""
        try:
            # Start irw process to receive IR commands
            self.process = subprocess.Popen(
                ['irw'],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                bufsize=1
            )
            
            # Make stdout non-blocking
            fd = self.process.stdout.fileno()
            flags = fcntl.fcntl(fd, fcntl.F_GETFL)
            fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
            
            self.running = True
            self.thread = threading.Thread(target=self._read_loop, daemon=True)
            self.thread.start()
            
            print("[LIRC] Receiver started successfully")
            return True
            
        except Exception as e:
            print(f"[LIRC] Failed to start receiver: {e}")
            return False
    
    def _read_loop(self):
        """Read LIRC commands in a loop"""
        while self.running and self.process:
            try:
                ready, _, _ = select.select([self.process.stdout], [], [], 0.1)
                
                if ready:
                    line = self.process.stdout.readline()
                    if line:
                        self._parse_lirc_line(line.strip())
                        
            except Exception as e:
                if self.running:
                    print(f"[LIRC] Read error: {e}")
                break
    
    def _parse_lirc_line(self, line):
        """Parse LIRC output line"""
        try:
            # LIRC output format: <code> <repeat> <button_name> <remote_name>
            parts = line.split()
            if len(parts) >= 3:
                code = parts[0]
                repeat = int(parts[1])
                button = parts[2]
                remote = parts[3] if len(parts) > 3 else "unknown"
                
                # Only process non-repeat commands
                if repeat == 0:
                    print(f"[LIRC] Button: {button}, Remote: {remote}, Code: {code}")
                    self.callback_fn(button, remote, code)
                    
        except Exception as e:
            print(f"[LIRC] Parse error: {e}")
    
    def stop(self):
        """Stop LIRC receiver"""
        self.running = False
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            except Exception as e:
                print(f"[LIRC] Stop error: {e}")
        print("[LIRC] Receiver stopped")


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

        # Time setting variables
        self.setting_time = False
        self.temp_hours = 0
        self.temp_minutes = 0
        self.temp_seconds = 0

        self.load_config()
        self.setup_ui()
        
        # Start the clock update thread
        clock_thread = threading.Thread(target=self.update_time, daemon=True)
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
        self.menu.add_command(label="Test LIRC", command=self.test_lirc)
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
        print(f"[LOG] {line}")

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
            for entry in self.log_entries[-50:]:
                self.log_text.insert(tk.END, entry + "\n")
            self.log_text.see(tk.END)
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

    def test_lirc(self):
        """Test LIRC functionality"""
        test_window = Toplevel(self.root)
        test_window.title("LIRC Test")
        test_window.geometry("500x400")
        test_window.configure(bg=self.bg_color)

        tk.Label(test_window, text="LIRC Command Test", font=("Arial", 16, "bold"), 
                bg=self.bg_color, fg=self.clock_color).pack(pady=10)

        self.lirc_test_text = scrolledtext.ScrolledText(test_window, wrap=tk.WORD, font=("Arial", 10),
                                                       bg=self.bg_color, fg=self.clock_color)
        self.lirc_test_text.pack(expand=True, fill='both', padx=10, pady=10)
        
        self.lirc_test_text.insert(tk.END, "LIRC Test Mode Active\nPress buttons on remote to see received commands...\n\n")

    def handle_lirc_command(self, button, remote, code):
        """Handle LIRC commands from the remote"""
        print(f"[LIRC] Button: {button}, Remote: {remote}, Code: {code}")
        
        # Update test window if open
        if hasattr(self, 'lirc_test_text'):
            try:
                self.lirc_test_text.insert(tk.END, f"Button: {button}, Remote: {remote}\n")
                self.lirc_test_text.see(tk.END)
            except:
                pass  # Window might be closed
        
        try:
            # Handle different button commands
            if button == "SET_SIM_TIME":
                # Extract time from code if encoded, or use current temp time
                if hasattr(self, 'temp_hours'):
                    self.set_mode("fake")
                    self.fake_time = self.temp_hours * 3600 + self.temp_minutes * 60 + self.temp_seconds
                    self.manual_running = True
                    self.log_entry(f"LIRC: Set Simulation Time to {self.temp_hours:02}:{self.temp_minutes:02}:{self.temp_seconds:02}")
                
            elif button == "SET_TIMER":
                if hasattr(self, 'temp_hours'):
                    self.set_mode("timer")
                    self.timer_time = self.temp_hours * 3600 + self.temp_minutes * 60 + self.temp_seconds
                    self.manual_running = True
                    self.log_entry(f"LIRC: Set Timer for {self.temp_hours:02}:{self.temp_minutes:02}:{self.temp_seconds:02}")
                
            elif button == "RESET":
                self.reset_all()
                self.log_entry("LIRC: Reset command received")
                
            elif button == "START_STOP":
                self.toggle_run()
                self.log_entry("LIRC: Start/Stop toggle")
                
            elif button == "TOGGLE_SECONDS":
                self.toggle_seconds_display()
                self.log_entry("LIRC: Toggle seconds display")
                
            elif button == "TOGGLE_DATE":
                self.toggle_date_display()
                self.log_entry("LIRC: Toggle date display")
                
            elif button == "MODE_REAL":
                self.set_mode("real")
                
            elif button == "MODE_SIM":
                self.set_mode("fake")
                
            elif button == "MODE_STOPWATCH":
                self.set_mode("stopwatch")
                
            elif button == "MODE_TIMER":
                self.set_mode("timer")
                
            # Time setting buttons
            elif button.startswith("TIME_"):
                self._handle_time_setting(button)
                
            else:
                self.log_entry(f"LIRC: Unknown button '{button}'")
                
        except Exception as e:
            print(f"[LIRC] Command handler error: {e}")
            self.log_entry(f"LIRC: Error processing button '{button}'")

    def _handle_time_setting(self, button):
        """Handle time setting commands"""
        # Parse time from button name like TIME_12_30_45
        try:
            parts = button.split('_')
            if len(parts) >= 4:
                hours = int(parts[1])
                minutes = int(parts[2]) 
                seconds = int(parts[3]) if len(parts) > 3 else 0
                
                self.temp_hours = hours
                self.temp_minutes = minutes
                self.temp_seconds = seconds
                
                self.log_entry(f"LIRC: Time set to {hours:02}:{minutes:02}:{seconds:02}")
        except:
            self.log_entry(f"LIRC: Invalid time format in '{button}'")

    def cleanup(self):
        """Cleanup function for graceful shutdown"""
        if hasattr(self, 'lirc_receiver'):
            self.lirc_receiver.stop()

def main():
    root = tk.Tk()
    app = TimerApp(root)
    
    # Initialize LIRC receiver
    try:
        lirc_receiver = LIRCReceiver(app.handle_lirc_command)
        if lirc_receiver.start():
            app.lirc_receiver = lirc_receiver
            app.log_entry("LIRC Receiver initialized successfully")
        else:
            raise Exception("Failed to start LIRC receiver")
    except Exception as e:
        print(f"Error initializing LIRC receiver: {e}")
        app.log_entry(f"LIRC Receiver failed to initialize: {e}")
        messagebox.showwarning("LIRC Warning", 
            f"LIRC receiver failed to initialize: {e}\nClock will work without remote control.\n\nMake sure LIRC is installed and configured.")
    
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
