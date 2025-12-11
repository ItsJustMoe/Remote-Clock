import tkinter as tk
from tkinter import font

class NursingSimulationDisplay:
    def __init__(self, root):
        self.root = root
        root.title("Nursing Simulation Clock")
        root.geometry("800x480")  # Typical Raspberry Pi display resolution
        root.configure(bg='black')

        # Custom fonts
        self.time_font = font.Font(family="Courier", size=48, weight="bold")
        self.label_font = font.Font(family="Arial", size=16)

        # Main Frame
        main_frame = tk.Frame(root, bg='black')
        main_frame.pack(expand=True, fill='both', padx=20, pady=20)

        # Fake Time Display
        self.fake_time_label = tk.Label(
            main_frame, 
            text="Fake Time: 12:00:00", 
            font=self.time_font, 
            fg='green', 
            bg='black'
        )
        self.fake_time_label.pack(pady=10)

        # Timer Display
        self.timer_label = tk.Label(
            main_frame, 
            text="Timer: 00:00", 
            font=self.time_font, 
            fg='red', 
            bg='black'
        )
        self.timer_label.pack(pady=10)

        # Control Section
        control_frame = tk.Frame(root, bg='black')
        control_frame.pack(fill='x', padx=20, pady=10)

        # Placeholder Control Buttons
        mode_label = tk.Label(
            control_frame, 
            text="Mode: Clock | IR Status: Waiting", 
            font=self.label_font, 
            fg='white', 
            bg='black'
        )
        mode_label.pack(side='top', pady=10)

        # Button Area (Placeholders)
        button_frame = tk.Frame(root, bg='black')
        button_frame.pack(fill='x', padx=20, pady=10)

        buttons = [
            ("Set Time", 'lightblue'),
            ("Start Timer", 'lightgreen'),
            ("IR Sync", 'orange'),
            ("Reset", 'pink')
        ]

        for text, color in buttons:
            btn = tk.Button(
                button_frame, 
                text=text, 
                bg=color, 
                font=self.label_font, 
                state='normal'
            )
            btn.pack(side='left', expand=True, fill='x', padx=5)

def main():
    root = tk.Tk()
    app = NursingSimulationDisplay(root)
    root.mainloop()

if __name__ == "__main__":
    main()