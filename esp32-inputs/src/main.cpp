#include <Arduino.h>
#include <Wire.h>
#include <driver/gpio.h>

namespace {
constexpr uint8_t sensorAddress = 0x10;
constexpr uint8_t alsRegister = 0x04;
constexpr unsigned long sampleInterval = 1000;
constexpr uint8_t restartAfterFailures = 5;
constexpr unsigned long debounceInterval = 70;
constexpr double luxPerCount = 0.5376;

struct Button {
    Button(uint8_t pin, const char* action) : pin(pin), action(action) {}

    uint8_t pin;
    const char* action;
    bool rawPressed = false;
    bool pressed = false;
    unsigned long changedAt = 0;
};

Button buttons[] = {
    {INPUT_PREVIOUS_PIN, "previous"},
    {INPUT_NEXT_PIN, "next"},
    {INPUT_POWER_PIN, "power"},
};
bool busReady = false;
bool sensorReady = false;
uint8_t failedSamples = 0;
unsigned long lastSample = 0;

void reportBusStatus(const char* status) {
    Serial.printf("{\"i2c\":\"%s\",\"sda_pin\":%d,\"scl_pin\":%d}\n",
                  status, INPUT_SDA_PIN, INPUT_SCL_PIN);
}

bool configureSensor(bool scan) {
    if (!busReady) {
        busReady = Wire.begin(INPUT_SDA_PIN, INPUT_SCL_PIN, 100000);
    }
    if (scan) {
        reportBusStatus(busReady ? "initialized" : "init failed");
    }
    if (!busReady) return false;

    // Sample the input levels without changing the I2C pin functions.
    const int sda = gpio_get_level(static_cast<gpio_num_t>(INPUT_SDA_PIN));
    const int scl = gpio_get_level(static_cast<gpio_num_t>(INPUT_SCL_PIN));
    if (scan) {
        Serial.printf("{\"i2c\":\"%s\",\"sda\":\"%s\",\"scl\":\"%s\"}\n",
                      sda && scl ? "scanning" : "bus low", sda ? "HIGH" : "LOW", scl ? "HIGH" : "LOW");
    }
    if (!sda || !scl) return false;

    // Skip reserved addresses. Automatic retries only probe the sensor.
    bool found = false;
    for (int address = scan ? 0x08 : sensorAddress; address <= (scan ? 0x77 : sensorAddress); ++address) {
        Wire.beginTransmission(address);
        const uint8_t status = Wire.endTransmission();
        if (status == 2) continue;  // Address not acknowledged.
        if (status != 0) {
            if (scan) {
                Serial.printf("{\"i2c\":\"probe failed\",\"address\":\"0x%02X\",\"wire_error\":%u}\n",
                              address, status);
            }
            return false;
        }
        if (scan) Serial.printf("{\"i2c\":\"found\",\"address\":\"0x%02X\"}\n", address);
        if (address == sensorAddress) found = true;
    }
    if (!found) {
        if (scan) Serial.println("{\"i2c\":\"no response at 0x10\"}");
        return false;
    }

    // ALS configuration 0x1000, with 1/8 gain and 100 ms integration.
    Wire.beginTransmission(sensorAddress);
    Wire.write(0x00);
    Wire.write(0x00);
    Wire.write(0x10);
    const uint8_t status = Wire.endTransmission();
    if (status == 0) {
        Serial.println("{\"i2c\":\"VEML7700 configured\"}");
    } else if (scan) {
        Serial.printf("{\"i2c\":\"configuration failed\",\"wire_error\":%u}\n", status);
    }
    return status == 0;
}

bool readSensor(uint16_t& counts) {
    Wire.beginTransmission(sensorAddress);
    Wire.write(alsRegister);
    if (Wire.endTransmission(false) != 0 || Wire.requestFrom(sensorAddress, uint8_t{2}) != 2) {
        return false;
    }
    const uint8_t low = Wire.read();
    const uint8_t high = Wire.read();
    counts = (static_cast<uint16_t>(high) << 8) | low;
    return true;
}

void pollButton(Button& button, unsigned long now) {
    const bool rawPressed = digitalRead(button.pin) == LOW;
    if (rawPressed != button.rawPressed) {
        button.rawPressed = rawPressed;
        button.changedAt = now;
    }
    if (button.rawPressed != button.pressed && now - button.changedAt >= debounceInterval) {
        button.pressed = button.rawPressed;
        if (button.pressed) {
            Serial.printf("{\"button\":\"%s\"}\n", button.action);
        }
    }
}
}

void setup() {
    Serial.begin(115200);
    for (Button& button : buttons) {
        pinMode(button.pin, INPUT_PULLUP);
        button.pressed = button.rawPressed = digitalRead(button.pin) == LOW;
    }
    sensorReady = configureSensor(true);
    lastSample = millis();
}

void loop() {
    if (Serial.available() && Serial.read() == 's') {
        sensorReady = configureSensor(true);
        lastSample = millis();
    }
    const unsigned long now = millis();
    for (Button& button : buttons) {
        pollButton(button, now);
    }
    if (now - lastSample >= sampleInterval) {
        lastSample = now;
        uint16_t counts = 0;
        if (sensorReady && readSensor(counts)) {
            failedSamples = 0;
            Serial.printf("{\"lux\":%.2f}\n", counts * luxPerCount);
        } else {
            if (sensorReady) Serial.println("{\"i2c\":\"read failed\"}");
            Serial.println("{\"lux\":null}");
            // Count once per missed sample, even if reconfiguration succeeds.
            if (++failedSamples >= restartAfterFailures) {
                failedSamples = 0;
                reportBusStatus("restarting bus");
                Wire.end();
                busReady = false;
            }
            sensorReady = configureSensor(false);
        }
    }
    delay(2);
}
