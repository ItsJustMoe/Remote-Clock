#include <Wire.h>
#include <Adafruit_LiquidCrystal.h>
#include <IRremote.h>  // IRremote library for IR sending

// LCD
Adafruit_LiquidCrystal lcd(0);

/************** Pin Assignments ****************/ // MAI match PCB layout 
const int u_pb = 7;
const int d_pb = 5;
const int r_pb = 2;
const int l_pb = 8;
const int start_pb = 9;
const int mode_pb = 10;
const int reset_pb = 4;
const int toggle_secs_pb = 12;  // Changed from 3 to 12
const int send_pb = 6;
#define IR_PIN 3  // Changed from 12 to 3 (PWM capable pin)

// Create IRsend object for IR transmission
IRsend irsend(IR_PIN);

/************** Time Variables ****************/
int hours = 0, minutes = 0, seconds = 0;
int saved_hours = 0, saved_minutes = 0, saved_seconds = 0;
int selected_digit = 0;
bool timer_running = false;
bool count_down = false;
unsigned long last_tick = 0;
bool show_seconds = true;

// Debug flag
bool debug_mode = true;

/************** Function Declarations ****************/
void display_time();
void run_timer();
void load_saved_time();
void send_command(uint8_t command, uint8_t hours, uint8_t minutes, uint8_t seconds);
void sel_digit();
void update_digit();
void save_time();
void increment_selected_digit();
void decrement_selected_digit();
void waitPbPress(int pin);

/************** Setup ****************/
void setup() {
  if (debug_mode) {
    Serial.begin(9600);
    Serial.println("Custom IR Remote Starting...");
  }
  
  lcd.begin(16, 2);
  lcd.setBacklight(HIGH);

  pinMode(u_pb, INPUT_PULLUP);
  pinMode(d_pb, INPUT_PULLUP);
  pinMode(l_pb, INPUT_PULLUP);
  pinMode(r_pb, INPUT_PULLUP);
  pinMode(start_pb, INPUT_PULLUP);
  pinMode(mode_pb, INPUT_PULLUP);
  pinMode(reset_pb, INPUT_PULLUP);
  pinMode(toggle_secs_pb, INPUT_PULLUP);
  pinMode(send_pb, INPUT_PULLUP);

  irsend.begin(IR_PIN);  // Initialize IR PWM output on IR_PIN (D3)
  
  display_time();
  
  if (debug_mode) {
    Serial.println("Setup complete");
  }
}

/************** Main Loop ****************/
void loop() {
  if (!timer_running) { // only change time when timer is not running
    sel_digit();
    update_digit();
  } else {
    run_timer();
  }

  // Start/Stop toggle
  if (digitalRead(start_pb) == LOW) {
    waitPbPress(start_pb);
    timer_running = !timer_running;
    if (timer_running) last_tick = millis();
    send_command(0x36, 0, 0, 0); // Send start/stop command
  }
  
  // Mode switch toggle (countdown or simulation)
  if (digitalRead(mode_pb) == LOW) {
    waitPbPress(mode_pb);
    count_down = !count_down;
    timer_running = false;
    hours = minutes = seconds = 0;
    save_time();
    if (debug_mode) {
      Serial.print("Mode switched to: ");
      Serial.println(count_down ? "Timer" : "Simulation");
    }
  }

  // Toggle showing seconds
  if (digitalRead(toggle_secs_pb) == LOW) {
    waitPbPress(toggle_secs_pb);
    show_seconds = !show_seconds;
    send_command(0x38, 0, 0, 0); // Send toggle seconds command
    if (debug_mode) Serial.println("Toggle seconds sent");
  }

  // Reset button
  if (digitalRead(reset_pb) == LOW) {
    waitPbPress(reset_pb);
    timer_running = false;
    load_saved_time();
    send_command(0x35, 0, 0, 0); // Send reset command
    if (debug_mode) Serial.println("Reset command sent");
  }

  // Send button sends current time/timer values
  if (digitalRead(send_pb) == LOW) {
    waitPbPress(send_pb);
    if (count_down) {
      send_command(0x37, hours, minutes, seconds); // Timer mode
      if (debug_mode) Serial.println("Timer command sent");
    } else {
      send_command(0x34, hours, minutes, seconds); // Simulation mode
      if (debug_mode) Serial.println("Sim time command sent");
    }
  }

  display_time();
  delay(50); // Small delay to prevent overwhelming the system
}

/************** Utility Functions ****************/
void waitPbPress(int pin) {
  while (digitalRead(pin) == LOW) {
    delay(10);
  }
  delay(50); // Debounce
}

void sel_digit() {
  if (digitalRead(r_pb) == LOW) {
    waitPbPress(r_pb);
    selected_digit = (selected_digit + 1) % 6;
  }
  if (digitalRead(l_pb) == LOW) {
    waitPbPress(l_pb);
    selected_digit = (selected_digit + 5) % 6;
  }
}

void update_digit() {
  static bool time_updated = false;
  if (digitalRead(u_pb) == LOW) {
    waitPbPress(u_pb);
    increment_selected_digit();
    save_time();
    time_updated = true;
  }
  if (digitalRead(d_pb) == LOW) {
    waitPbPress(d_pb);
    decrement_selected_digit();
    save_time();
    time_updated = true;
  }
  time_updated = false;  // Prevent auto-send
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
  
  // Show running status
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
  
  // Show cursor position when not running
  if (!timer_running) {
    int cursor_pos = selected_digit + selected_digit / 2;
    if (!show_seconds && selected_digit >= 4) {
      // Don't show cursor on seconds if seconds are hidden
      lcd.noBlink();
    } else {
      lcd.setCursor(cursor_pos, 1);
      lcd.blink();
    }
  } else {
    lcd.noBlink();
  }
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

/************** Custom IR Functions ****************/
// Send NEC protocol packet using IRremote
void send_command(uint8_t command, uint8_t hours, uint8_t minutes, uint8_t seconds) {
  // Create 32-bit packet: command(8) + hours(6) + minutes(6) + seconds(6) + padding(6)
  uint32_t packet = 0;
  packet |= ((uint32_t)command & 0xFF) << 24;
  packet |= ((uint32_t)hours & 0x3F) << 18;
  packet |= ((uint32_t)minutes & 0x3F) << 12;
  packet |= ((uint32_t)seconds & 0x3F) << 6;
  // Bottom 6 bits left as 0 for padding
  
  if (debug_mode) {
    Serial.print("Sending - Command: 0x");
    Serial.print(command, HEX);
    Serial.print(", Data: ");
    Serial.print(hours); Serial.print(":");
    Serial.print(minutes); Serial.print(":");
    Serial.print(seconds);
    Serial.print(", Packet: 0x");
    Serial.println(packet, HEX);
  }

  irsend.sendNEC(packet, 32);  // Send NEC protocol 32-bit packet
  
  delay(100); // Give time for transmission and prevent rapid repeats
}
