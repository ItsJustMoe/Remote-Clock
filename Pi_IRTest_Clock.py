import tkinter as tk
from tkinter import Menu, Toplevel, scrolledtext, colorchooser, messagebox
import time
import threading
import json
import os
import pigpio

CONFIG_FILE = "timer_config.json"

class TimerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Standalone Timer App")
        self.root.geometry("800x500")

        self.mode = "real"
        self.running = True
        self.manual_running = False
        self.fake_time = 0
        self.stopwatch_time = 0
        self.timer_time = 0
        self.show_seconds = True

        self.last_mode = "real"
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

        self.mode_label = tk.Label(top_frame, text="Mode: Real Time", font=("Arial", 12), bg=self.bg_color)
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

    def update_time(self):
        while True:
            if self.mode == "real":
                current_time = time.strftime('%H:%M:%S') if self.show_seconds else time.strftime('%H:%M')
            elif self.mode == "fake":
                if self.manual_running:
                    self.fake_time += 1
                current_time = self.format_time(self.fake_time)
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
        config_window.geometry("350x300")

        tk.Button(config_window, text="Start/Stop", font=("Arial", 14), command=self.toggle_run).pack(pady=5)
        tk.Button(config_window, text="Reset", font=("Arial", 14), command=self.reset_all).pack(pady=5)
        tk.Button(config_window, text="Real Time", font=("Arial", 12), width=20,
                  command=lambda: self.set_mode("real")).pack(pady=2)
        tk.Button(config_window, text="Fake Time", font=("Arial", 12), width=20,
                  command=lambda: self.set_mode("fake")).pack(pady=2)
        tk.Button(config_window, text="Stopwatch", font=("Arial", 12), width=20,
                  command=lambda: self.set_mode("stopwatch")).pack(pady=2)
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
                elif self.last_mode == "stopwatch":
                    self.stopwatch_time = self.last_time
                self.manual_running = True

    def set_mode(self, mode):
        self.last_mode = self.mode
        if mode == "fake":
            self.last_time = self.fake_time
        elif mode == "timer":
            self.last_time = self.timer_time
        elif mode == "stopwatch":
            self.last_time = self.stopwatch_time

        self.mode = mode
        self.manual_running = (mode != "real")
        self.mode_label.config(text=f"Mode: {'Real Time' if mode == 'real' else mode.capitalize()}")
        self.log_entry(f"Switched to {mode.capitalize()} mode")
        if mode == "stopwatch":
            self.stopwatch_time = 0
        elif mode == "timer":
            self.timer_time = 0

# --- IR Decoder Class ---
class IRDecoder:
    def __init__(self, gpio_pin, callback_fn):
        self.pi = pigpio.pi()
        if not self.pi.connected:
            raise RuntimeError("Could not connect to pigpio daemon")
        self.gpio_pin = gpio_pin
        self.callback_fn = callback_fn
        self.pi.set_mode(self.gpio_pin, pigpio.INPUT)
        self.cb = self.pi.callback(self.gpio_pin, pigpio.FALLING_EDGE, self._cb)
        self.edges = []
        self.last_tick = 0

    def _cb(self, gpio, level, tick):
        if level != pigpio.TIMEOUT:
            self.edges.append(pigpio.tickDiff(self.last_tick, tick))
            self.last_tick = tick
        if len(self.edges) >= 66:  # Enough edges for 32 bits (relaxed from 66)
            self.decode_nec()

    def decode_nec(self):
        bits = ""
        try:
            for i in range(1, len(self.edges) - 2, 2):
                if self.edges[i+1] > 1500:
                    bits += "1"
                else:
                    bits += "0"
            if len(bits) >= 32:
                cmd = int(bits, 2)
                self.callback_fn(cmd)
            else:
                print("[Warning] Incomplete IR packet received")
        except Exception as e:
            print(f"[Decode Error]: {e}")
        finally:
            self.edges = []

# --- IR Command Handler ---
def handle_ir_command(cmd):
    print(f"[IR] Raw received: {cmd:#010x}")
    command = (cmd >> 24) & 0xFF
    hours = (cmd >> 18) & 0x3F
    minutes = (cmd >> 12) & 0x3F
    seconds = (cmd >> 6) & 0x3F

    print(f"Decoded - Command: {command:#x}, Time: {hours:02}:{minutes:02}:{seconds:02}")

    if command == 0x34:
        app.set_mode("fake")
        app.fake_time = hours * 3600 + minutes * 60 + seconds
        app.manual_running = True
        app.log_entry(f"Received IR: Set Fake Time to {hours:02}:{minutes:02}:{seconds:02}")
    elif command == 0x35:
        app.reset_all()
    elif command == 0x36:
        app.toggle_run()
    elif command == 0x37:
        app.set_mode("timer")
        app.timer_time = hours * 3600 + minutes * 60 + seconds
        app.manual_running = True
        app.log_entry(f"Received IR: Set Timer for {hours:02}:{minutes:02}:{seconds:02}")
    elif command == 0x38:
        app.toggle_seconds_display()
        app.log_entry("Received IR: Toggle Seconds Display")
    else:
        app.log_entry(f"Received IR: Unknown command {command:#x}")

# --- Main ---
if __name__ == "__main__":
    root = tk.Tk()
    app = TimerApp(root)
    ir_decoder = IRDecoder(17, handle_ir_command)  # GPIO17
    root.mainloop()
