#include <Wire.h>
#include <Adafruit_LiquidCrystal.h>
#include <IRremote.h>

// LCD and IR setup
Adafruit_LiquidCrystal lcd(0);
#define IR_PIN 10
IRsend irsend(IR_PIN);

// --- Pushbuttons ---
const int u_pb = 7;
const int d_pb = 5;
const int r_pb = 2;
const int l_pb = 8;
const int start_pb = 9;
const int mode_pb = 12;
const int reset_pb = 4;
const int toggle_secs_pb = 3;
const int send_pb = 6;

// --- Time Tracking ---
int sim_hours = 0, sim_minutes = 0, sim_seconds = 0;
int timer_hours = 0, timer_minutes = 0, timer_seconds = 0;

int saved_sim_hours = 0, saved_sim_minutes = 0, saved_sim_seconds = 0;
int saved_timer_hours = 0, saved_timer_minutes = 0, saved_timer_seconds = 0;

bool sim_show_seconds = true;
bool timer_show_seconds = true;

bool editing_sim = true;  // true = editing sim, false = editing timer
int selected_digit = 0;
bool timer_running = false;
bool debug_mode = true;
unsigned long last_tick = 0;

// --- Function Declarations ---
void display_time();
void sel_digit();
void update_digit();
void increment_selected_digit();
void decrement_selected_digit();
void waitPbPress(int pin);
void save_time();
void load_saved_times();
void send_command(uint8_t command, uint8_t h, uint8_t m, uint8_t s);
void run_timers();

void setup() {
  if (debug_mode) {
    Serial.begin(9600);
    Serial.println("Starting...");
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

  irsend.begin(IR_PIN);
  display_time();
}

void loop() {
  if (!timer_running) {
    sel_digit();
    update_digit();
  } else {
    run_timers();
  }

  if (digitalRead(start_pb) == LOW) {
    waitPbPress(start_pb);
    timer_running = !timer_running;
    send_command(0x36, 0, 0, 0);
    last_tick = millis();
    if (debug_mode) Serial.println(timer_running ? "Timers started" : "Timers stopped");
  }

  if (digitalRead(mode_pb) == LOW) {
    waitPbPress(mode_pb);
    editing_sim = !editing_sim;
    selected_digit = 0;
    if (debug_mode) Serial.println(editing_sim ? "Editing SIM time" : "Editing TIMER time");
  }

  // ✅ Toggle seconds only when timer is NOT running
  if (!timer_running && digitalRead(toggle_secs_pb) == LOW) {
    waitPbPress(toggle_secs_pb);
    if (editing_sim) {
      sim_show_seconds = !sim_show_seconds;
      if (debug_mode) Serial.print("SIM ");
    } else {
      timer_show_seconds = !timer_show_seconds;
      if (debug_mode) Serial.print("TIMER ");
    }
    if (debug_mode) Serial.println("seconds toggled");
  }

  if (digitalRead(reset_pb) == LOW) {
    waitPbPress(reset_pb);
    timer_running = false;
    load_saved_times();
    send_command(0x35, 0, 0, 0);
    if (debug_mode) Serial.println("Reset to saved times");
  }

  if (digitalRead(send_pb) == LOW) {
    waitPbPress(send_pb);

    uint8_t sim_secs = sim_show_seconds ? sim_seconds : 0x3F;
    uint8_t timer_secs = timer_show_seconds ? timer_seconds : 0x3F;

    send_command(0x34, sim_hours, sim_minutes, sim_secs);     // Send SIM time
    delay(100);
    send_command(0x37, timer_hours, timer_minutes, timer_secs); // Send TIMER time

    if (debug_mode) Serial.println("Both times sent via IR");
  }

  display_time();
  delay(50);
}

// --- Input & Editing ---
void waitPbPress(int pin) {
  while (digitalRead(pin) == LOW) delay(10);
  delay(50);  // debounce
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
  if (digitalRead(u_pb) == LOW) {
    waitPbPress(u_pb);
    increment_selected_digit();
    save_time();
  }
  if (digitalRead(d_pb) == LOW) {
    waitPbPress(d_pb);
    decrement_selected_digit();
    save_time();
  }
}

void increment_selected_digit() {
  int &h = editing_sim ? sim_hours : timer_hours;
  int &m = editing_sim ? sim_minutes : timer_minutes;
  int &s = editing_sim ? sim_seconds : timer_seconds;

  switch (selected_digit) {
    case 0: h = (h % 10) + (((h / 10 + 1) % 3) * 10); if (h > 23) h = h % 10; break;
    case 1: h = (h / 10) * 10 + ((h % 10 + 1) % 10); if (h > 23) h = (h / 10) * 10; break;
    case 2: m = (m % 10) + (((m / 10 + 1) % 6) * 10); break;
    case 3: m = (m / 10) * 10 + ((m % 10 + 1) % 10); break;
    case 4: s = (s % 10) + (((s / 10 + 1) % 6) * 10); break;
    case 5: s = (s / 10) * 10 + ((s % 10 + 1) % 10); break;
  }
}

void decrement_selected_digit() {
  int &h = editing_sim ? sim_hours : timer_hours;
  int &m = editing_sim ? sim_minutes : timer_minutes;
  int &s = editing_sim ? sim_seconds : timer_seconds;

  switch (selected_digit) {
    case 0: h = (h % 10) + (((h / 10 + 2) % 3) * 10); if (h > 23) h = 20 + (h % 10); break;
    case 1: h = (h / 10) * 10 + ((h % 10 + 9) % 10); break;
    case 2: m = (m % 10) + (((m / 10 + 5) % 6) * 10); break;
    case 3: m = (m / 10) * 10 + ((m % 10 + 9) % 10); break;
    case 4: s = (s % 10) + (((s / 10 + 5) % 6) * 10); break;
    case 5: s = (s / 10) * 10 + ((s % 10 + 9) % 10); break;
  }
}

// --- Time Logic ---
void run_timers() {
  if (millis() - last_tick >= 1000) {
    last_tick = millis();

    // --- Simulation time counts up ---
    sim_seconds++;
    if (sim_seconds == 60) {
      sim_seconds = 0;
      sim_minutes++;
      if (sim_minutes == 60) {
        sim_minutes = 0;
        sim_hours++;
        if (sim_hours == 24) sim_hours = 0;
      }
    }

    // --- Timer countdown ---
    if (timer_seconds > 0) {
      timer_seconds--;
    } else {
      if (timer_minutes > 0) {
        timer_minutes--;
        timer_seconds = 59;
      } else {
        if (timer_hours > 0) {
          timer_hours--;
          timer_minutes = 59;
          timer_seconds = 59;
        }
      }
    }
  }
}

// --- LCD Display ---
void display_time() {
  lcd.setCursor(0, 0);
  lcd.print("S:");
  lcd.print(sim_hours < 10 ? "0" : ""); lcd.print(sim_hours); lcd.print(":");
  lcd.print(sim_minutes < 10 ? "0" : ""); lcd.print(sim_minutes);
  if (sim_show_seconds) {
    lcd.print(":"); lcd.print(sim_seconds < 10 ? "0" : ""); lcd.print(sim_seconds);
  } else {
    lcd.print("     ");
  }

  lcd.setCursor(0, 1);
  lcd.print("T:");
  lcd.print(timer_hours < 10 ? "0" : ""); lcd.print(timer_hours); lcd.print(":");
  lcd.print(timer_minutes < 10 ? "0" : ""); lcd.print(timer_minutes);
  if (timer_show_seconds) {
    lcd.print(":"); lcd.print(timer_seconds < 10 ? "0" : ""); lcd.print(timer_seconds);
  } else {
    lcd.print("     ");
  }

  if (!timer_running) {
    int pos = selected_digit + selected_digit / 2 + 2;
    lcd.setCursor(pos, editing_sim ? 0 : 1);
    lcd.blink();
  } else {
    lcd.noBlink();
  }
}

// --- Save/Reset ---
void save_time() {
  if (editing_sim) {
    saved_sim_hours = sim_hours;
    saved_sim_minutes = sim_minutes;
    saved_sim_seconds = sim_seconds;
  } else {
    saved_timer_hours = timer_hours;
    saved_timer_minutes = timer_minutes;
    saved_timer_seconds = timer_seconds;
  }
}

void load_saved_times() {
  sim_hours = saved_sim_hours;
  sim_minutes = saved_sim_minutes;
  sim_seconds = saved_sim_seconds;

  timer_hours = saved_timer_hours;
  timer_minutes = saved_timer_minutes;
  timer_seconds = saved_timer_seconds;
}

// --- IR Command Format ---
void send_command(uint8_t command, uint8_t hours, uint8_t minutes, uint8_t seconds) {
  uint32_t packet = 0;
  packet |= ((uint32_t)command & 0xFF) << 24;
  packet |= ((uint32_t)hours & 0x3F) << 18;
  packet |= ((uint32_t)minutes & 0x3F) << 12;
  packet |= ((uint32_t)seconds & 0x3F) << 6;
  char timebuf[9];
  if (debug_mode) {
    Serial.print("Sending - Cmd: 0x");
    Serial.print(command, HEX);
    Serial.print(", Time: ");
    sprintf(timebuf, "%02d:%02d:%02d", hours, minutes, seconds);
    Serial.print(timebuf);
    Serial.print(", Packet: 0x"); Serial.println(packet, HEX);
  }

  irsend.sendNEC(packet, 32);
  delay(100);
}
