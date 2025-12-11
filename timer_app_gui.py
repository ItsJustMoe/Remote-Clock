import tkinter as tk
from tkinter import Menu, Toplevel, scrolledtext, colorchooser, messagebox
import time
import threading
import json
import os

CONFIG_FILE = "timer_config.json"

class TimerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Clockwork Timer App")
        self.root.attributes('-fullscreen', True)

        self.running = True
        self.simulation_running = False
        self.timer_running = False
        self.simulation_time = 0
        self.timer_time = 0
        self.show_seconds = True
        self.is_fullscreen = True
        self.timer_finished = False
        self.blink_state = True

        self.last_simulation_time = 0
        self.last_timer_time = 0

        self.bg_color = "#ddd"
        self.clock_color = "#000"

        self.config_window = None
        self.display_window = None

        self.load_config()
        self.setup_ui()
        self.update_scale()

        clock_thread = threading.Thread(target=self.update_time)
        clock_thread.daemon = True
        clock_thread.start()

        self.blink_timer()

    def get_window_scale_factor(self):
        if self.is_fullscreen:
            return 1.5
        else:
            return 1.0

    def get_scaled_font_size(self, base_size):
        return int(base_size * self.get_window_scale_factor())

    def get_scaled_geometry(self, width, height):
        scale = self.get_window_scale_factor()
        return f"{int(width * scale)}x{int(height * scale)}"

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

    def update_scale(self):
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        
        if width <= 1 or height <= 1:
            self.root.after(100, self.update_scale)
            return
        
        if self.is_fullscreen:
            menu_font_size = 28
            section_font_size = 48
            sim_timer_font_size = 290
            timer_font_size = 220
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

    def on_window_resize(self, event):
        if event.widget == self.root:
            self.root.after(50, self.update_scale)

    def update_status_display(self):
        if self.simulation_running or self.timer_running:
            status_text = "RUNNING"
            if self.simulation_running and self.timer_running:
                status_text = "BOTH RUNNING"
            elif self.simulation_running:
                status_text = "SIMULATION RUNNING"
            elif self.timer_running:
                status_text = "TIMER RUNNING"
            self.unified_status_label.config(text=status_text, fg="#00AA00")
        else:
            self.unified_status_label.config(text="PAUSED", fg="#FF6600")

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    data = json.load(f)
                    self.bg_color = data.get("bg_color", self.bg_color)
                    self.clock_color = data.get("clock_color", self.clock_color)
            except Exception as e:
                pass

    def save_config(self):
        data = {
            "bg_color": self.bg_color,
            "clock_color": self.clock_color
        }
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f)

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
            
            if not self.show_seconds:
                sim_time = sim_time[:5]
                timer_time = timer_time[:5]

            self.sim_timer_label.config(text=sim_time)
            self.timer_display_label.config(text=timer_time)
            self.update_status_display()
            time.sleep(1)

    def format_time(self, seconds):
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        return f"{h:02}:{m:02}:{s:02}"

    def open_display(self):
        if self.display_window and self.display_window.winfo_exists():
            self.display_window.lift()
            return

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
                                      bd=3, relief=tk.GROOVE, padx=int(20 * scale), pady=int(20 * scale))  # Increased padding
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
                                      bd=3, relief=tk.GROOVE, padx=int(20 * scale), pady=int(20 * scale))  # Increased padding
        screen_section.pack(fill=tk.X)
        
        fullscreen_button_frame = tk.Frame(screen_section, bg=self.bg_color)
        fullscreen_button_frame.pack(fill=tk.X)
        
        tk.Button(fullscreen_button_frame, text="🔲 Enter Fullscreen", 
                 font=("Arial", self.get_scaled_font_size(16), "bold"),  # Increased from 12
                 bg="#FF9800", fg="white",
                 relief=tk.RAISED, bd=3,  # Increased border
                 padx=scaled_padding, pady=int(10 * scale),  # Increased padding
                 command=self.enter_fullscreen).pack(side=tk.LEFT, padx=(0, scaled_small_padding), fill=tk.X, expand=True)
        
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

    def open_configuration(self):
        if self.config_window and self.config_window.winfo_exists():
            self.config_window.lift()
            return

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
                                        bd=3, relief=tk.GROOVE, padx=int(20 * scale), pady=int(20 * scale))  # Increased padding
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
                                    bd=3, relief=tk.GROOVE, padx=int(20 * scale), pady=int(20 * scale))  # Increased padding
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
                                       bd=3, relief=tk.GROOVE, padx=int(20 * scale), pady=int(20 * scale))  # Increased padding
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

    def toggle_unified_timer(self):
        new_state = not (self.simulation_running or self.timer_running)
        self.simulation_running = new_state
        self.timer_running = new_state
        if new_state:
            self.timer_finished = False

    def reset_unified_timer(self):
        self.simulation_time = self.last_simulation_time
        self.timer_time = self.last_timer_time
        self.simulation_running = False
        self.timer_running = False
        self.timer_finished = False

    def toggle_seconds_display(self):
        self.show_seconds = not self.show_seconds

    def simulation_time_selector(self):
        self.create_time_selector("Simulation")

    def timer_time_selector(self):
        self.create_time_selector("Timer")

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
            h = time_digits[0]*10 + time_digits[1]
            m = time_digits[2]*10 + time_digits[3]
            s = time_digits[4]*10 + time_digits[5]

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
            h = time_digits[0]*10 + time_digits[1]
            m = time_digits[2]*10 + time_digits[3]
            s = time_digits[4]*10 + time_digits[5]
            total = h*3600 + m*60 + s
            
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

# --- Main Application ---
def main():
    root = tk.Tk()
    app = TimerApp(root)
    
    # Bind escape key to exit fullscreen
    root.bind('<Escape>', lambda e: app.exit_fullscreen())
    
    root.mainloop()

if __name__ == "__main__":
    main()