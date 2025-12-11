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
#define IR_PIN 7

/************** Time Variables ****************/
int hours = 0, minutes = 0, seconds = 0;
int saved_hours = 0, saved_minutes = 0, saved_seconds = 0;
int selected_digit = 0;
bool timer_running = false;
bool count_down = false;
unsigned long last_tick = 0;
bool show_seconds = true;

/************** Setup ****************/
void setup() {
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

  IrSender.begin(IR_PIN);
  display_time();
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

  if (digitalRead(reset_pb) == LOW) {
    waitPbPress(reset_pb);
    timer_running = false;
    load_saved_time();
  }

  // Manual "Send" button
  if (digitalRead(send_pb) == LOW) {
    waitPbPress(send_pb);
    send_time_command(0x34, hours, minutes, seconds); // Manual send current time
  }

  display_time();
}

/************** Utility Functions ****************/
void waitPbPress(int pin) {
  while (digitalRead(pin) == LOW);
  delay(50);
}

void toggle_seconds() {
  static bool last_state = HIGH;
  bool curr_state = digitalRead(toggle_secs_pb);
  if (curr_state == LOW && last_state == HIGH) {
    show_seconds = !show_seconds;
    delay(200);
  }
  last_state = curr_state;
}

void switch_mode() {
  if (digitalRead(mode_pb) == LOW) {
    waitPbPress(mode_pb);
    count_down = !count_down;
    timer_running = false;
    hours = minutes = seconds = 0;
    delay(200);
  }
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
  if (time_updated) {
    send_time_command(0x34, hours, minutes, seconds);
    time_updated = false;
  }
}

void increment_selected_digit() {
  switch (selected_digit) {
    case 0: hours = ((hours + 10) % 30); if (hours > 23) hours %= 10; break;
    case 1: hours = (hours / 10) * 10 + ((hours % 10 + 1) % 10); if (hours > 23) hours = 0; break;
    case 2: minutes = (minutes % 10) + (((minutes / 10 + 1) % 6) * 10); break;
    case 3: minutes = (minutes / 10) * 10 + ((minutes % 10 + 1) % 10); break;
    case 4: seconds = (seconds % 10) + (((seconds / 10 + 1) % 6) * 10); break;
    case 5: seconds = (seconds / 10) * 10 + ((seconds % 10 + 1) % 10); break;
  }
}

void decrement_selected_digit() {
  switch (selected_digit) {
    case 0: hours = (hours % 10) + (((hours / 10 + 2) % 3) * 10); if (hours > 23) hours = 23; break;
    case 1: hours = (hours / 10) * 10 + ((hours % 10 + 9) % 10); if (hours > 23) hours = 23; break;
    case 2: minutes = (minutes % 10) + (((minutes / 10 + 5) % 6) * 10); break;
    case 3: minutes = (minutes / 10) * 10 + ((minutes % 10 + 9) % 10); break;
    case 4: seconds = (seconds % 10) + (((seconds / 10 + 5) % 6) * 10); break;
    case 5: seconds = (seconds / 10) * 10 + ((seconds % 10 + 9) % 10); break;
  }
}

bool last_startbutton_state = HIGH;
void start_stop() {
  bool current_state = digitalRead(start_pb);
  if (current_state == LOW && last_startbutton_state == HIGH) {
    timer_running = !timer_running;
    if (timer_running) last_tick = millis();
    delay(200);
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
  lcd.setCursor(selected_digit + selected_digit / 2, 1);
  lcd.blink();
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

void send_time_command(uint8_t command, uint8_t hours, uint8_t minutes, uint8_t seconds) {
  uint32_t packet = 0;
  packet |= (command & 0xFF) << 24;
  packet |= (hours & 0x3F) << 18;
  packet |= (minutes & 0x3F) << 12;
  packet |= (seconds & 0x3F) << 6;
  IrSender.sendNEC(0x0102, packet, 0);
}
