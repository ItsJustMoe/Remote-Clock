#include <Wire.h>
#include <Adafruit_LiquidCrystal.h>
#include <IRremote.h>

// LCD
Adafruit_LiquidCrystal lcd(0);

/************** Pin Assignments ****************/
const int u_pb = 12;
const int d_pb = 11;
const int r_pb = 10;
const int l_pb = 9;
const int start_pb = 4;
const int mode_pb = 2;
const int reset_pb = 3;
const int toggle_secs_pb = 5;
const int send_pb = 8;
const int toggle_date_pb = 6;
#define IR_PIN 7

// LIRC Protocol Settings - Fixed
#define LIRC_ADDRESS 0x0001
#define REPEAT_DELAY 500

/************** Time Variables ****************/
int hours = 0, minutes = 0, seconds = 0;
int saved_hours = 0, saved_minutes = 0, saved_seconds = 0;
int selected_digit = 0;
bool timer_running = false;
bool count_down = false;
unsigned long last_tick = 0;
bool show_seconds = true;

// Button state tracking
struct ButtonState {
  bool last_state = HIGH;
  unsigned long last_press = 0;
  bool pressed = false;
};

ButtonState btn_up, btn_down, btn_left, btn_right, btn_start, btn_mode, btn_reset, btn_send, btn_secs, btn_date;

bool debug_mode = true;

// Fixed LIRC Command Codes
enum LircCommands {
  CMD_SET_SIM_TIME = 0x10,
  CMD_SET_TIMER = 0x11,
  CMD_START_STOP = 0x12,
  CMD_RESET = 0x13,
  CMD_TOGGLE_SECONDS = 0x14,
  CMD_TOGGLE_DATE = 0x15,
  CMD_MODE_REAL = 0x20,
  CMD_MODE_SIM = 0x21,
  CMD_MODE_STOPWATCH = 0x22,
  CMD_MODE_TIMER = 0x23
};

/************** Setup ****************/
void setup() {
  if (debug_mode) {
    Serial.begin(9600);
    Serial.println("LIRC Remote Control Starting...");
  }
  
  lcd.begin(16, 2);
  lcd.setBacklight(HIGH);

  // Initialize button pins
  pinMode(u_pb, INPUT_PULLUP);
  pinMode(d_pb, INPUT_PULLUP);
  pinMode(l_pb, INPUT_PULLUP);
  pinMode(r_pb, INPUT_PULLUP);
  pinMode(start_pb, INPUT_PULLUP);
  pinMode(mode_pb, INPUT_PULLUP);
  pinMode(reset_pb, INPUT_PULLUP);
  pinMode(toggle_secs_pb, INPUT_PULLUP);
  pinMode(send_pb, INPUT_PULLUP);
  pinMode(toggle_date_pb, INPUT_PULLUP);

  // Initialize IR transmitter
  IrSender.begin(IR_PIN);
  
  display_time();
  
  if (debug_mode) {
    Serial.println("LIRC Remote Setup complete");
  }
}

/************** Main Loop ****************/
void loop() {
  update_button_states();
  
  if (btn_mode.pressed) {
    handle_mode_switch();
  }
  
  if (btn_secs.pressed) {
    send_lirc_command(CMD_TOGGLE_SECONDS, 0, 0, 0);
    if (debug_mode) Serial.println("Toggle seconds sent");
  }
  
  if (btn_date.pressed) {
    send_lirc_command(CMD_TOGGLE_DATE, 0, 0, 0);
    if (debug_mode) Serial.println("Toggle date sent");
  }
  
  if (btn_start.pressed) {
    timer_running = !timer_running;
    if (timer_running) last_tick = millis();
    send_lirc_command(CMD_START_STOP, 0, 0, 0);
    if (debug_mode) {
      Serial.print("Timer ");
      Serial.println(timer_running ? "started" : "stopped");
    }
  }

  if (btn_reset.pressed) {
    timer_running = false;
    load_saved_time();
    send_lirc_command(CMD_RESET, 0, 0, 0);
    if (debug_mode) Serial.println("Reset command sent");
  }

  if (btn_send.pressed) {
    send_current_time();
  }

  if (!timer_running) {
    handle_digit_selection();
    handle_time_update();
  } else {
    run_timer();
  }

  display_time();
  delay(50);
}

/************** Button Management - Unchanged ****************/
void update_button_states() {
  update_button(&btn_up, u_pb);
  update_button(&btn_down, d_pb);
  update_button(&btn_left, l_pb);
  update_button(&btn_right, r_pb);
  update_button(&btn_start, start_pb);
  update_button(&btn_mode, mode_pb);
  update_button(&btn_reset, reset_pb);
  update_button(&btn_send, send_pb);
  update_button(&btn_secs, toggle_secs_pb);
  update_button(&btn_date, toggle_date_pb);
}

void update_button(ButtonState* btn, int pin) {
  bool current_state = digitalRead(pin);
  btn->pressed = false;
  
  if (current_state == LOW && btn->last_state == HIGH) {
    if (millis() - btn->last_press > 200) {
      btn->pressed = true;
      btn->last_press = millis();
    }
  }
  btn->last_state = current_state;
}

/************** Mode and Time Functions - Unchanged ****************/
void handle_mode_switch() {
  count_down = !count_down;
  timer_running = false;
  hours = minutes = seconds = 0;
  save_time();
  
  if (count_down) {
    send_lirc_command(CMD_MODE_TIMER, 0, 0, 0);
  } else {
    send_lirc_command(CMD_MODE_SIM, 0, 0, 0);
  }
  
  if (debug_mode) {
    Serial.print("Mode switched to: ");
    Serial.println(count_down ? "Timer" : "Simulation");
  }
}

void handle_digit_selection() {
  if (btn_right.pressed) {
    selected_digit = (selected_digit + 1) % 6;
  }
  if (btn_left.pressed) {
    selected_digit = (selected_digit + 5) % 6;
  }
}

void handle_time_update() {
  bool time_updated = false;
  
  if (btn_up.pressed) {
    increment_selected_digit();
    save_time();
    time_updated = true;
  }
  if (btn_down.pressed) {
    decrement_selected_digit();
    save_time();
    time_updated = true;
  }
  
  if (time_updated) {
    delay(50);
    send_current_time();
  }
}

void increment_selected_digit() {
  switch (selected_digit) {
    case 0: // Hours tens
      hours = (hours % 10) + (((hours / 10 + 1) % 3) * 10);
      if (hours > 23) hours = hours % 10;
      break;
    case 1: // Hours ones
      hours = (hours / 10) * 10 + ((hours % 10 + 1) % 10);
      if (hours > 23) hours = (hours / 10) * 10;
      break;
    case 2: // Minutes tens
      minutes = (minutes % 10) + (((minutes / 10 + 1) % 6) * 10);
      break;
    case 3: // Minutes ones
      minutes = (minutes / 10) * 10 + ((minutes % 10 + 1) % 10);
      break;
    case 4: // Seconds tens
      seconds = (seconds % 10) + (((seconds / 10 + 1) % 6) * 10);
      break;
    case 5: // Seconds ones
      seconds = (seconds / 10) * 10 + ((seconds % 10 + 1) % 10);
      break;
  }
}

void decrement_selected_digit() {
  switch (selected_digit) {
    case 0: // Hours tens
      hours = (hours % 10) + (((hours / 10 + 2) % 3) * 10);
      if (hours > 23) hours = 20 + (hours % 10);
      break;
    case 1: // Hours ones
      hours = (hours / 10) * 10 + ((hours % 10 + 9) % 10);
      break;
    case 2: // Minutes tens
      minutes = (minutes % 10) + (((minutes / 10 + 5) % 6) * 10);
      break;
    case 3: // Minutes ones
      minutes = (minutes / 10) * 10 + ((minutes % 10 + 9) % 10);
      break;
    case 4: // Seconds tens
      seconds = (seconds % 10) + (((seconds / 10 + 5) % 6) * 10);
      break;
    case 5: // Seconds ones
      seconds = (seconds / 10) * 10 + ((seconds % 10 + 9) % 10);
      break;
  }
}

void run_timer() {
  if (millis() - last_tick >= 1000) {
    last_tick = millis();
    if (count_down) {
      if (hours == 0 && minutes == 0 && seconds == 0) {
        timer_running = false;
        return;
      }
      if (seconds == 0) {
        seconds = 59;
        if (minutes == 0) {
          minutes = 59;
          if (hours > 0) hours--;
        } else {
          minutes--;
        }
      } else {
        seconds--;
      }
    } else {
      seconds++;
      if (seconds == 60) {
        seconds = 0;
        minutes++;
        if (minutes == 60) {
          minutes = 0;
          hours++;
          if (hours == 24) hours = 0;
        }
      }
    }
  }
}

void display_time() {
  lcd.setCursor(0, 0);
  lcd.print("Mode:         ");
  lcd.setCursor(6, 0);
  lcd.print(count_down ? "Timer" : "Sim   ");
  
  lcd.setCursor(12, 0);
  lcd.print(timer_running ? "RUN" : "   ");
  
  lcd.setCursor(0, 1);
  if (show_seconds) {
    char buf[9];
    sprintf(buf, "%02d:%02d:%02d", hours, minutes, seconds);
    lcd.print(buf);
  } else {
    char buf[6];
    sprintf(buf, "%02d:%02d", hours, minutes);
    lcd.print(buf);
    lcd.print("     ");
  }
  
  if (!timer_running) {
    int cursor_pos = selected_digit + selected_digit / 2;
    if (!show_seconds && selected_digit >= 4) {
      lcd.noBlink();
    } else {
      lcd.setCursor(cursor_pos, 1);
      lcd.blink();
    }
  } else {
    lcd.noBlink();
  }
}

/************** Fixed LIRC Communication ****************/
void send_current_time() {
  if (count_down) {
    send_lirc_command(CMD_SET_TIMER, hours, minutes, seconds);
    if (debug_mode) Serial.println("Timer command sent");
  } else {
    send_lirc_command(CMD_SET_SIM_TIME, hours, minutes, seconds);
    if (debug_mode) Serial.println("Sim time command sent");
  }
}

void send_lirc_command(uint8_t command, uint8_t hours, uint8_t minutes, uint8_t seconds) {
  // Fixed LIRC-compatible data packet
  // Use command as the main code, encode time in data if needed
  uint32_t data = command;
  
  // For time-setting commands, encode time in upper bits
  if (command == CMD_SET_SIM_TIME || command == CMD_SET_TIMER) {
    data = (command << 24) | (hours << 16) | (minutes << 8) | seconds;
  }
  
  if (debug_mode) {
    Serial.print("LIRC - Command: 0x");
    Serial.print(command, HEX);
    Serial.print(", Time: ");
    Serial.print(hours); Serial.print(":");
    Serial.print(minutes); Serial.print(":");
    Serial.print(seconds);
    Serial.print(", Data: 0x");
    Serial.println(data, HEX);
  }
  
  // Send using NEC protocol - Fixed for LIRC compatibility
  IrSender.sendNEC(LIRC_ADDRESS, data, 0);
  delay(150); // Increased delay for reliability
}

void save_time() {
  saved_hours = hours;
  saved_minutes = minutes;
  saved_seconds = seconds;
}

void load_saved_time() {
  hours = saved_hours;
  minutes = saved_minutes;
  seconds = saved_seconds;
}