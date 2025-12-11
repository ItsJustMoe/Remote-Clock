import tkinter as tk
from tkinter import Menu, Toplevel, scrolledtext, colorchooser, messagebox
import time
import threading
import json
import os
import pigpio

CONFIG_FILE = "timer_config.json"


# Helper function to format seconds into HH:MM:SS

def format_time(seconds):
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02}:{m:02}:{s:02}"


# --- Main Application Class ---
class TimerApp:
    def __init__(self, root):
        self.log_text = None
        self.last_log = None
        self.root = root
        self.root.title("Standalone Timer App")
        self.root.geometry("800x500")

        self.mode = "fake"
        self.running = True
        self.manual_running = False
        self.fake_time = 0
        self.timer_time = 0
        self.show_seconds = True

        self.last_mode = "fake"
        self.last_time = 0

        self.bg_color = "#ddd"
        self.clock_color = "#000"
        self.log_entries = []

        self.load_config()

        self.root.configure(bg=self.bg_color)

        top_frame = tk.Frame(root, bg=self.bg_color)
        top_frame.pack(fill=tk.X, anchor='n')

        self.menu_button = tk.Menubutton(top_frame, text="☰", relief=tk.RAISED, font=("Arial", 28))
        self.menu_button.pack(side=tk.RIGHT, padx=10, pady=10)

        self.menu = Menu(self.menu_button, tearoff=0, font=("Arial", 16))
        settings_menu = Menu(self.menu, tearoff=0, font=("Arial", 14))
        settings_menu.add_command(label="Configuration", command=self.open_configuration)
        settings_menu.add_command(label="Display", command=self.open_display)
        self.menu.add_cascade(label="Settings", menu=settings_menu)
        self.menu.add_command(label="Show Timer Log", command=self.show_log)
        self.menu_button.config(menu=self.menu)

        self.mode_label = tk.Label(top_frame, text="Mode: Fake", font=("Arial", 12), bg=self.bg_color)
        self.mode_label.pack(side=tk.LEFT, padx=10, pady=10)

        self.timer_label = tk.Label(root, text="00:00:00", font=("Courier New", 100, "bold"),
                                    bg=self.bg_color, fg=self.clock_color)
        self.timer_label.place(relx=0.5, rely=0.5, anchor='center')

        clock_thread = threading.Thread(target=self.update_time)
        clock_thread.daemon = True
        clock_thread.start()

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

    # Main loop to update display based on mode
    def update_time(self):
        while True:
            if self.mode == "fake":
                if self.manual_running:
                    self.fake_time += 1
                current_time = format_time(self.fake_time)
            elif self.mode == "timer":
                if self.manual_running and self.timer_time > 0:
                    self.timer_time -= 1
                current_time = format_time(self.timer_time)
            else:
                current_time = "00:00:00"

            if not self.show_seconds:
                current_time = current_time[:5]

            self.timer_label.config(text=current_time)
            time.sleep(1)

    def log_entry(self, entry):
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
        line = f"{timestamp} - {entry}"
        self.log_entries.append(line)
        self.last_log = line
        self.update_log_display()

    def show_log(self):
        log_window = Toplevel(self.root)
        log_window.title("Timer Log")
        log_window.geometry("400x400")

        self.log_text = scrolledtext.ScrolledText(log_window, wrap=tk.WORD, font=("Arial", 12))
        self.log_text.pack(expand=True, fill='both')
        self.update_log_display()

    def update_log_display(self):
        if hasattr(self, 'log_text'):
            self.log_text.config(state='normal')
            self.log_text.delete(1.0, tk.END)
            for entry in self.log_entries:
                self.log_text.insert(tk.END, entry + "\n")
            self.log_text.config(state='disabled')

    def open_display(self):
        display_window = Toplevel(self.root)
        display_window.title("Display Settings")
        display_window.geometry("300x200")

        tk.Label(display_window, text="Change Background Color:", font=("Arial", 12)).pack(pady=10)
        tk.Button(display_window, text="Choose Background", font=("Arial", 12),
                  command=self.choose_background_color).pack()

        tk.Label(display_window, text="Change Clock Color:", font=("Arial", 12)).pack(pady=10)
        tk.Button(display_window, text="Choose Clock Color", font=("Arial", 12),
                  command=self.choose_clock_color).pack()

    def choose_background_color(self):
        color = colorchooser.askcolor(title="Pick Background Color")[1]
        if color:
            self.bg_color = color
            self.root.configure(bg=color)
            self.timer_label.configure(bg=color)
            self.mode_label.configure(bg=color)
            self.save_config()

    def choose_clock_color(self):
        color = colorchooser.askcolor(title="Pick Clock Color")[1]
        if color:
            self.clock_color = color
            self.timer_label.configure(fg=color)
            self.save_config()

    def open_configuration(self):
        config_window = Toplevel(self.root)
        config_window.title("Configuration")
        config_window.geometry("350x250")

        tk.Button(config_window, text="Start/Stop", font=("Arial", 14), command=self.toggle_run).pack(pady=5)
        tk.Button(config_window, text="Reset", font=("Arial", 14), command=self.reset_all).pack(pady=5)
        tk.Button(config_window, text="Fake Time", font=("Arial", 12), width=20,
                  command=lambda: self.set_mode("fake")).pack(pady=2)
        tk.Button(config_window, text="Timer", font=("Arial", 12), width=20,
                  command=lambda: self.set_mode("timer")).pack(pady=2)
        tk.Button(config_window, text="Toggle Seconds Display", font=("Arial", 12),
                  command=self.toggle_seconds_display).pack(pady=5)

    def toggle_seconds_display(self):
        self.show_seconds = not self.show_seconds

    def toggle_run(self):
        self.manual_running = not self.manual_running

    def reset_all(self):
        if hasattr(self, 'last_log'):
            confirm = messagebox.askyesno(
                "Reset",
                f"Last log:\n{self.last_log}\n\nClick 'Yes' to reset to that mode and time?"
            )
            if confirm:
                self.set_mode(self.last_mode)
                if self.last_mode == "fake":
                    self.fake_time = self.last_time
                elif self.last_mode == "timer":
                    self.timer_time = self.last_time
                self.manual_running = True

    def set_mode(self, mode):
        self.last_mode = self.mode
        if mode == "fake":
            self.last_time = self.fake_time
        elif mode == "timer":
            self.last_time = self.timer_time

        self.mode = mode
        self.manual_running = True
        self.mode_label.config(text=f"Mode: {mode.capitalize()}")
        self.log_entry(f"Switched to {mode.capitalize()} mode")
        if mode == "timer":
            self.timer_time = 0


# --- IR Decoder Class ---
class IRDecoder:
    def __init__(self, gpio_pin, callback_fn):
        self.pi = pigpio.pi()
        if not self.pi.connected:
            raise RuntimeError("Could not connect to pigpio daemon")

        self.gpio_pin = gpio_pin
        self.callback_fn = callback_fn
        self.edges = []
        self.last_tick = 0
        self.timeout_ms = 100

        self.pi.set_mode(gpio_pin, pigpio.INPUT)
        self.pi.set_pull_up_down(gpio_pin, pigpio.PUD_UP)
        self.cb = self.pi.callback(gpio_pin, pigpio.EITHER_EDGE, self._cb)
        self.pi.set_watchdog(gpio_pin, self.timeout_ms)

    def _cb(self, gpio, level, tick): 
        if level == pigpio.TIMEOUT:  # decode
            if self.edges:
                print(f"[IR] Raw pulse durations: {self.edges}")
                self.decode_nec()
            self.edges = []
            self.last_tick = 0
        else:
            if self.last_tick != 0:
                duration = pigpio.tickDiff(self.last_tick, tick)  # else log duration
                self.edges.append(duration)
            self.last_tick = tick
            

    def decode_nec(self):  # decode collected edges list
        try:
            
            if len(self.edges) < 66:
                print("[IR] Incomplete signal")
                return
            
            leader_mark = self.edges[0]
            leader_space = self.edges[1]
            
            if not (8500 <= leader_mark <= 9500 and 4000 <= leader_space <= 5000):+

            bits = ""
            for i in range(3, 66, 2):  # from 1 to 64, skipping every other pulse
                # to measure the space b/t each pulse to determine if it's 0 or 1
                space = self.edges[i]
                if 400 <= space <= 700:  # 0 is short, between 400 and 700
                    bits += "0"
                elif 1400 <= space <= 1800:  # 1 is long, bt 1400 and 1800
                    bits += "1"
                else:
                    print(f"[IR] Invalid bit pulse: {space}")
                    return

            if len(bits) != 32:  # check if enough (32) bits
                print("[IR] Invalid bit length")
                return

            cmd = int(bits, 2)  # converts binary string to an integer
            self.callback_fn(cmd)  # send integer to handle_ir_command

        except Exception as e:
            print(f"[IR Decode Error] {e}")
        finally:
            self.edges = []


# --- IR Command Handler ---
def handle_ir_command(cmd):
    print(f"[IR] Raw received: {cmd:#010x}")
    command = (cmd >> 24) & 0xFF
    hours = (cmd >> 18) & 0x3F
    minutes = (cmd >> 12) & 0x3F
    seconds = (cmd >> 6) & 0x3F
    total_seconds = hours * 3600 + minutes * 60 + seconds

    print(f"Decoded - Command: {command:#x}, Time: {hours:02}:{minutes:02}:{seconds:02}")

    if command == 0x30:
        if app.mode != "timer":
            app.set_mode("timer")
            app.log_entry("IR: Switched to TIMER mode")
        else:
            app.set_mode("fake")
            app.log_entry("IR: Switched to FAKE mode")

    elif command == 0x34:
        if app.mode == "fake":
            app.fake_time = total_seconds
            app.manual_running = False
            app.log_entry(f"IR: Set FAKE time to {format_time(total_seconds)}")
        elif app.mode == "timer":
            app.timer_time = total_seconds
            app.manual_running = False
            app.log_entry(f"IR: Set TIMER time to {format_time(total_seconds)}")

    elif command == 0x35:
        app.toggle_run()
        app.log_entry("IR: Start/Stop toggled")

    elif command == 0x36:
        app.toggle_seconds_display()
        app.log_entry("IR: Toggled seconds display")

    elif command == 0x38:
        app.reset_all()
        app.log_entry("IR: Reset all")

    else:
        app.log_entry(f"IR: Unknown command {command:#x}")


# --- Main ---
if __name__ == "__main__":
    root = tk.Tk()
    app = TimerApp(root)
    ir_decoder = IRDecoder(17, handle_ir_command)  # GPIO17
    root.mainloop()
