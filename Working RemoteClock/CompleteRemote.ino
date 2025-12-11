#include <Wire.h>
#include <Adafruit_LiquidCrystal.h>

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
#define IR_PIN 7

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

/************** Custom IR Timing (microseconds) ****************/
const int IR_CARRIER_FREQ = 38000;  // 38kHz carrier frequency
const int IR_HEADER_MARK = 9000;    // 9ms header mark
const int IR_HEADER_SPACE = 4500;   // 4.5ms header space
const int IR_BIT_MARK = 560;        // 560μs bit mark
const int IR_ONE_SPACE = 1690;      // 1.69ms for bit '1'
const int IR_ZERO_SPACE = 560;      // 560μs for bit '0'
const int IR_STOP_MARK = 560;       // Final stop bit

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

  // Setup IR pin
  pinMode(IR_PIN, OUTPUT);
  digitalWrite(IR_PIN, LOW);
  
  display_time();
  
  if (debug_mode) {
    Serial.println("Setup complete");
  }
}

/************** Main Loop ****************/
void loop() {
  switch_mode();
  toggle_seconds();
  start_stop();

  if (!timer_running) {
    sel_digit();
    update_digit();
  } else {
    run_timer();
  }

  // Reset button - sends reset command
  if (digitalRead(reset_pb) == LOW) {
    waitPbPress(reset_pb);
    timer_running = false;
    load_saved_time();
    send_command(0x35, 0, 0, 0); // Send reset command
    if (debug_mode) Serial.println("Reset command sent");
  }

  // Send button - sends current time/timer
  if (digitalRead(send_pb) == LOW) {
    waitPbPress(send_pb);
    if (count_down) {
      send_command(0x37, hours, minutes, seconds); // Timer mode
      if (debug_mode) Serial.println("Timer command sent");
    } else {
      send_command(0x34, hours, minutes, seconds); // Simulation time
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

void toggle_seconds() {
  static bool last_state = HIGH;
  static unsigned long last_press = 0;
  
  bool curr_state = digitalRead(toggle_secs_pb);
  
  if (curr_state == LOW && last_state == HIGH) {
    if (millis() - last_press > 300) { // Debounce
      show_seconds = !show_seconds;
      send_command(0x38, 0, 0, 0); // Send toggle seconds command
      last_press = millis();
      if (debug_mode) Serial.println("Toggle seconds sent");
    }
  }
  last_state = curr_state;
}

void switch_mode() {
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
}

void sel_digit() {
  static unsigned long last_move = 0;
  
  if (digitalRead(r_pb) == LOW && millis() - last_move > 200) {
    selected_digit = (selected_digit + 1) % 6;
    last_move = millis();
    delay(150);
  }
  if (digitalRead(l_pb) == LOW && millis() - last_move > 200) {
    selected_digit = (selected_digit + 5) % 6;
    last_move = millis();
    delay(150);
  }
}

void update_digit() {
  static unsigned long last_update = 0;
  bool time_updated = false;
  
  if (digitalRead(u_pb) == LOW && millis() - last_update > 200) {
    increment_selected_digit();
    save_time();
    time_updated = true;
    last_update = millis();
  }
  if (digitalRead(d_pb) == LOW && millis() - last_update > 200) {
    decrement_selected_digit();
    save_time();
    time_updated = true;
    last_update = millis();
  }
  
  // Auto-send when time is updated via buttons
  if (time_updated) {
    delay(100); // Small delay before sending
    if (count_down) {
      send_command(0x37, hours, minutes, seconds); // Timer
    } else {
      send_command(0x34, hours, minutes, seconds); // Simulation
    }
    if (debug_mode) {
      Serial.print("Auto-sent time: ");
      Serial.print(hours); Serial.print(":");
      Serial.print(minutes); Serial.print(":");
      Serial.println(seconds);
    }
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

bool last_startbutton_state = HIGH;
void start_stop() {
  bool current_state = digitalRead(start_pb);
  static unsigned long last_press = 0;
  
  if (current_state == LOW && last_startbutton_state == HIGH) {
    if (millis() - last_press > 300) { // Debounce
      timer_running = !timer_running;
      if (timer_running) last_tick = millis();
      send_command(0x36, 0, 0, 0); // Send start/stop command
      last_press = millis();
      if (debug_mode) {
        Serial.print("Timer ");
        Serial.println(timer_running ? "started" : "stopped");
      }
    }
  }
  last_startbutton_state = current_state;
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

// Generate 38kHz carrier signal for specified duration (microseconds)
void ir_mark(int duration_us) {
    unsigned long start_time = micros();
    unsigned long end_time = start_time + duration_us;
    int half_period = 13; // 1000000/(38000*2) ≈ 13.16μs
    
    while (micros() < end_time) {
        digitalWrite(IR_PIN, HIGH);
        delayMicroseconds(half_period);
        digitalWrite(IR_PIN, LOW);
        delayMicroseconds(half_period);
    }
}

// Generate space (IR LED off) for specified duration (microseconds)
void ir_space(int duration_us) {
  digitalWrite(IR_PIN, LOW);
  delayMicroseconds(duration_us);
}

// Send NEC protocol header
void send_nec_header() {
  ir_mark(IR_HEADER_MARK);
  ir_space(IR_HEADER_SPACE);
}

// Send a single bit using NEC protocol timing
void send_nec_bit(bool bit) {
  ir_mark(IR_BIT_MARK);
  if (bit) {
    ir_space(IR_ONE_SPACE);  // Bit '1'
  } else {
    ir_space(IR_ZERO_SPACE); // Bit '0'
  }
}

// Send NEC stop bit
void send_nec_stop() {
  ir_mark(IR_STOP_MARK);
  ir_space(1000); // Extra space to end transmission
}

// Send 32-bit data using NEC protocol
void send_nec_data(uint32_t data) {
  // Send bits MSB first
  for (int i = 31; i >= 0; i--) {
    bool bit = (data >> i) & 1;
    send_nec_bit(bit);
  }
}

// Main command sending function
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
  
  // Send NEC protocol transmission
  send_nec_header();
  send_nec_data(packet);
  send_nec_stop();
  
  delay(100); // Give time for transmission and prevent rapid repeats
}