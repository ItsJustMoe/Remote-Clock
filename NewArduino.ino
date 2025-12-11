#include <Wire.h>
#include <Adafruit_LiquidCrystal.h>
#include <IRremote.h> 
// IR tutorial 
/*https://mschoeffler.com/2021/05/01/arduino-
tutorial-ir-transmitter-and-ir-
receiver-hx-m121-hx-53-ky-005-ky-022-keyes-iduino-open-smart/*/

// Initialize LCD
Adafruit_LiquidCrystal lcd(0);

/************** Pin Assignments ****************/
const int u_pb = 12;   // up
const int d_pb = 11;   // down 
const int r_pb = 10;   // right
const int l_pb = 9;    // left
const int start_pb = 4; // start/stop
const int mode_pb = 2;  // mode switch
const int reset_pb = 3; // reset
const int toggle_secs_pb = 5; // enable/disable seconds
 const int send_pb = 8; // IR
 #define IR_PIN 7 // IR 

/************** Time Variables ****************/
int hours = 0, minutes = 0, seconds = 0;
int saved_hours = 0, saved_minutes = 0, saved_seconds = 0;
int selected_digit = 0;  // 0-5: each digit of HHMMSS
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

  IrSender.begin(IR_PIN); // EXAMPLE SEND 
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
  IrSender.sendNEC(0x0102, 0x34, 0); // the address 0x0102 with the command 0x34 is sent 
  display_time();
}

/************** Utility Functions ****************/
// wait for push button press
void waitPbPress(int pin) {
  while (digitalRead(pin) == LOW);
  delay(50);
}

// enable/disable seconds
void toggle_seconds() { 
  static bool last_state = HIGH;
  bool curr_state = digitalRead(toggle_secs_pb);
  if (curr_state == LOW && last_state == HIGH) {
    show_seconds = !show_seconds;
    delay(200);
  }
  last_state = curr_state;
}

// switch between sim time and timer
void switch_mode() {
  if (digitalRead(mode_pb) == LOW) {
    waitPbPress(mode_pb);
    count_down = !count_down;
    timer_running = false;
    hours = minutes = seconds = 0;
    delay(200);
  }
}

// select digit to set
void sel_digit() {
  if (digitalRead(r_pb) == LOW) {
    waitPbPress(r_pb);
    selected_digit = (selected_digit + 1) % 6;
  }

  if (digitalRead(l_pb) == LOW) {
    waitPbPress(l_pb);
    selected_digit = (selected_digit + 5) % 6; // move back
  }
}

// update selected digit
// void update_digit() {
//   if (digitalRead(u_pb) == LOW) {
//     waitPbPress(u_pb);
//     increment_selected_digit();
//     save_time();
//   }

//   if (digitalRead(d_pb) == LOW) {
//     waitPbPress(d_pb);
//     decrement_selected_digit();
//     save_time();
//   }
// }

void update_digit() {
  static bool time_updated = false; // Track if time was changed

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
    IrSender.sendNEC(0x0102, 0x34, 0); // SEND 0x34 AFTER TIME IS UPDATED
    time_updated = false; // Reset flag
  }
}

void increment_selected_digit() {
  switch (selected_digit) {
    case 0: // Tens of hours
      hours = ((hours + 10) % 30);
      if (hours > 23) hours = hours % 10;
      break;
    case 1: // Units of hours
      hours = (hours / 10) * 10 + ((hours % 10 + 1) % 10);
      if (hours > 23) hours = 0;
      break;
    case 2: // Tens of minutes
      minutes = (minutes % 10) + (((minutes / 10 + 1) % 6) * 10);
      break;
    case 3: // Units of minutes
      minutes = (minutes / 10) * 10 + ((minutes % 10 + 1) % 10);
      break;
    case 4: // Tens of seconds
      seconds = (seconds % 10) + (((seconds / 10 + 1) % 6) * 10);
      break;
    case 5: // Units of seconds
      seconds = (seconds / 10) * 10 + ((seconds % 10 + 1) % 10);
      break;
  }
}

void decrement_selected_digit() {
  switch (selected_digit) {
    case 0: // Tens of hours
      hours = (hours % 10) + (((hours / 10 + 2) % 3) * 10);
      if (hours > 23) hours = 23;
      break;
    case 1: // Units of hours
      hours = (hours / 10) * 10 + ((hours % 10 + 9) % 10);
      if (hours > 23) hours = 23;
      break;
    case 2: // Tens of minutes
      minutes = (minutes % 10) + (((minutes / 10 + 5) % 6) * 10);
      break;
    case 3: // Units of minutes
      minutes = (minutes / 10) * 10 + ((minutes % 10 + 9) % 10);
      break;
    case 4: // Tens of seconds
      seconds = (seconds % 10) + (((seconds / 10 + 5) % 6) * 10);
      break;
    case 5: // Units of seconds
      seconds = (seconds / 10) * 10 + ((seconds % 10 + 9) % 10);
      break;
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



  // Blink on selected digit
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




