#include <Arduino.h>
#include <Wire.h>
#define NO_LED_FEEDBACK_CODE
#include <IRremote.hpp>
#include <driver/gpio.h>

namespace {
constexpr uint8_t sensorAddress = 0x10;
constexpr uint8_t alsRegister = 0x04;
constexpr unsigned long sampleInterval = 1000;
constexpr uint8_t restartAfterFailures = 5;
constexpr unsigned long debounceInterval = 70;
constexpr double luxPerCount = 0.5376;

struct DigitalInput {
    DigitalInput(uint8_t pin, const char* name, bool activeHigh = false)
        : pin(pin), name(name), activeHigh(activeHigh) {}

    uint8_t pin;
    const char* name;
    bool activeHigh;
    bool raw = false;
    bool active = false;
    unsigned long changedAt = 0;

    bool read() const {
        return digitalRead(pin) == (activeHigh ? HIGH : LOW);
    }

    void begin() {
        pinMode(pin, activeHigh ? INPUT_PULLDOWN : INPUT_PULLUP);
        active = raw = read();
    }

    bool changed(unsigned long now) {
        const bool value = read();
        if (value != raw) {
            raw = value;
            changedAt = now;
        }
        if (raw == active || now - changedAt < debounceInterval) return false;
        active = raw;
        return true;
    }

    void report() const {
        Serial.printf("{\"input\":\"%s\",\"pin\":%u,\"active\":%s}\n",
                      name, pin, read() ? "true" : "false");
    }
};

DigitalInput buttons[] = {
    {INPUT_PREVIOUS_PIN, "previous"},
    {INPUT_NEXT_PIN, "next"},
    {INPUT_POWER_PIN, "power"},
};
#ifdef INPUT_PIR_PIN
#if defined(CONFIG_IDF_TARGET_ESP32C3)
static_assert(INPUT_PIR_PIN < 12 || INPUT_PIR_PIN > 19,
              "ESP32-C3 GPIOs 12-17 are used for flash and 18-19 for USB.");
#endif
DigitalInput pir(INPUT_PIR_PIN, "pir", true);

void reportMotion() {
    Serial.printf("{\"motion\":%s}\n", pir.active ? "true" : "false");
}
#endif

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

void pollInfrared() {
    if (!IrReceiver.decode()) return;
    const auto& data = IrReceiver.decodedIRData;
    if (data.flags & IRDATA_FLAGS_WAS_OVERFLOW) {
        Serial.println("{\"ir\":\"overflow\"}");
    } else if (data.protocol == UNKNOWN || data.protocol == PULSE_WIDTH || data.protocol == PULSE_DISTANCE) {
        Serial.printf("{\"ir\":\"%s\",\"intervals\":%u}\n", IrReceiver.getProtocolString(),
                      data.rawlen > 0 ? data.rawlen - 1 : 0);
        // Keep every JSON line below 128 bytes. Index zero is reserved for the gap.
        for (unsigned i = 1; i < data.rawlen; i += 12) {
            Serial.printf("{\"offset\":%u,\"ir_us\":[", i - 1);
            for (unsigned j = i; j < data.rawlen && j < i + 12; ++j) {
                Serial.printf("%s%u", j == i ? "" : ",", IrReceiver.irparams.rawbuf[j] * MICROS_PER_TICK);
            }
            Serial.println("]}");
        }
    } else {
        Serial.printf("{\"ir\":\"%s\",\"address\":\"0x%02X\",\"command\":\"0x%02X\",\"repeat\":%s}\n",
                      IrReceiver.getProtocolString(), data.address, data.command,
                      data.flags & IRDATA_FLAGS_IS_REPEAT ? "true" : "false");
    }
    IrReceiver.resume();
}

void reportInputs() {
    for (const auto& button : buttons) button.report();
#ifdef INPUT_PIR_PIN
    pir.report();
#endif
    Serial.printf("{\"input\":\"ir\",\"pin\":%d,\"level\":\"%s\"}\n",
                  INPUT_IR_PIN, digitalRead(INPUT_IR_PIN) ? "HIGH" : "LOW");
}
}

void setup() {
#ifdef INPUT_RGB_PIN
    rgbLedWrite(INPUT_RGB_PIN, 0, 0, 0);
#endif
    Serial.begin(115200);
    for (auto& button : buttons) button.begin();
    IrReceiver.begin(INPUT_IR_PIN, DISABLE_LED_FEEDBACK);
    pinMode(INPUT_IR_PIN, INPUT_PULLUP);
#ifdef INPUT_PIR_PIN
    pir.begin();
    reportMotion();
#endif
    reportInputs();
    sensorReady = configureSensor(true);
    lastSample = millis();
}

void loop() {
    pollInfrared();
    if (Serial.available() && Serial.read() == 's') {
        reportInputs();
        sensorReady = configureSensor(true);
        lastSample = millis();
    }
    const unsigned long now = millis();
    for (auto& button : buttons) {
        if (button.changed(now) && button.active) {
            Serial.printf("{\"button\":\"%s\"}\n", button.name);
        }
    }
    const bool sampleDue = now - lastSample >= sampleInterval;
#ifdef INPUT_PIR_PIN
    // Repeat the state so a newly connected receiver need not wait for motion.
    if (pir.changed(now) || sampleDue) reportMotion();
#endif
    if (sampleDue) {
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
