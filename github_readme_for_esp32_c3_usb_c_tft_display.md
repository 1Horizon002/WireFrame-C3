# ESP32-C3 SuperMini USB-C Display (2.4" 8-Bit Parallel TFT Shield)

Turn an **ESP32-C3 SuperMini** and a standard **2.4" 8-bit parallel Arduino TFT LCD Shield** into a live **USB-C secondary display** for your laptop or Raspberry Pi over a single Type-C cable.

Because the ESP32-C3 exposes only 13 usable GPIOs, this project drives the 8-bit parallel shield in **write-only mode** using software bit-banging (`Arduino_SWPAR8`), receives framed JPEG images over USB-CDC Serial with an `ACK` handshake, and decodes them directly to the screen in RAM using `JPEGDEC`.

---

## Features & Limitations

* **Single-Cable Power & Data:** Powered and driven entirely over one USB-C cable (no Wi-Fi or external power supply required).
* **Cross-Platform Host Script:** Works on Windows, Linux, and Raspberry Pi (including Pi Zero 2 W) using Python.
* **Write-Only Mode:** Uses 12 of the 13 available GPIOs on the ESP32-C3 SuperMini, leaving no pins for the shield's resistive touchscreen or microSD card slot.
* **Expected Performance:** ~3–6 FPS at `240×320` due to single-core JPEG decoding and software bit-banging—ideal for dashboards, system monitors, maps, or terminal windows.

---

## Hardware Required

* **ESP32-C3 SuperMini**
* **2.4" 8-bit Parallel TFT LCD Shield** (Arduino Uno form factor, e.g., `ILI9341`, `ST7789`, `ILI9325`, or `ILI9342`)
* **15× Female-to-Female / Male-to-Female jumper wires** (keep under 15 cm to reduce parallel bus noise)
* **USB-C Data Cable**

---

## Wiring & Pinout

> **⚠️ WARNING: Check the 3.3V Rail First**
> Before connecting power, use a multimeter in continuity mode between the shield's `3V3` header pin and the center tab (output) of the shield's onboard `U1` 3.3V regulator.
> * **No continuity (most common):** Connect both `5V` and `3V3` between the ESP32-C3 and the shield so the onboard `74HC245` level-shifter buffers (`U2`, `U3`) are powered.
> * **Continuity present:** Connect **only** `5V` and `GND` from the ESP32-C3, and leave the ESP32-C3's `3V3` pin disconnected to avoid fighting two 3.3V regulators.
>
> **Boot-Strapping Note:** Keep `GPIO 9` (BOOT button) completely unconnected so the shield cannot pull the ESP32-C3 into download mode at startup.

| 2.4" TFT LCD Shield | ESP32-C3 SuperMini | Function & Notes |
| :--- | :--- | :--- |
| `GND` | `GND` | Common ground |
| `5V` | `5V` | Powers backlight and onboard `U1` regulator |
| `3V3` | `3V3` *(conditional)* | Powers `74HC245` buffers (see warning above) |
| `LCD_RD` | Shield `3V3` pin | Tied HIGH for write-only mode |
| `LCD_D0` | `GPIO 0` | Parallel data bit 0 *(lower right header)* |
| `LCD_D1` | `GPIO 1` | Parallel data bit 1 *(lower right header)* |
| `LCD_D2` | `GPIO 3` | Parallel data bit 2 *(upper right header)* |
| `LCD_D3` | `GPIO 4` | Parallel data bit 3 |
| `LCD_D4` | `GPIO 5` | Parallel data bit 4 |
| `LCD_D5` | `GPIO 6` | Parallel data bit 5 |
| `LCD_D6` | `GPIO 7` | Parallel data bit 6 |
| `LCD_D7` | `GPIO 10` | Parallel data bit 7 |
| `LCD_WR` | `GPIO 20` | Write strobe *(requires USB CDC On Boot)* |
| `LCD_RS` (DC) | `GPIO 21` | Register Select *(requires USB CDC On Boot)* |
| `LCD_CS` | `GPIO 8` | Chip Select (active-LOW) |
| `LCD_RST` | `GPIO 2` | Hardware Reset (active-LOW) |
| `SD_SS`, `SD_DI`, `SD_DO`, `SD_SCK` | *Not connected* | Unused |

---

## 1. Firmware Setup (ESP32-C3)

### Required Libraries (Arduino IDE)
Install these via **Tools → Manage Libraries**:
1. **GFX Library for Arduino** (by Moon On Our Nation)
2. **JPEGDEC** (by Larry Bank)

### Board Settings
* **Board:** `ESP32C3 Dev Module`
* **USB CDC On Boot:** `Enabled` *(Critical: frees `GPIO 20` & `GPIO 21` from UART0 and routes `Serial` over USB-C)*

### Receiver Sketch (`esp32c3_usb_display.ino`)
> **Note:** Replace `Arduino_ILI9341` with `Arduino_ST7789`, `Arduino_ILI9325`, or `Arduino_ILI9342` if your shield uses a different controller IC.

```cpp
#include <Arduino.h>
#include <Arduino_GFX_Library.h>
#include <JPEGDEC.h>

#define LCD_RST 2
#define LCD_CS  8
#define LCD_RS  21
#define LCD_WR  20

Arduino_DataBus *bus = new Arduino_SWPAR8(
    LCD_RS, LCD_CS, LCD_WR, GFX_NOT_DEFINED,
    0, 1, 3, 4, 5, 6, 7, 10
);

// Rotation: 0 = Portrait (240x320), 1 = Landscape (320x240)
Arduino_GFX *gfx = new Arduino_ILI9341(bus, LCD_RST, 0);

JPEGDEC jpeg;
static uint8_t jpgBuf[25000]; // Max 25 KB per JPEG frame

int jpegDrawCallback(JPEGDRAW *pDraw) {
  gfx->draw16bitRGBBitmap(pDraw->x, pDraw->y, pDraw->pPixels, pDraw->iWidth, pDraw->iHeight);
  return 1;
}

bool readExact(uint8_t *dst, size_t len, uint32_t timeoutMs = 1500) {
  size_t got = 0;
  uint32_t start = millis();
  while (got < len) {
    if (Serial.available()) {
      got += Serial.readBytes(dst + got, len - got);
      start = millis();
    } else if (millis() - start > timeoutMs) {
      return false;
    }
  }
  return true;
}

void setup() {
  Serial.setRxBufferSize(32768); // Prevent dropping bytes on 8KB+ JPEG frames
  Serial.begin(115200);          // USB-CDC runs at full USB speed regardless of baud
  Serial.setTimeout(50);

  gfx->begin();
  gfx->fillScreen(RGB565_BLACK);
  gfx->setTextColor(RGB565_WHITE);
  gfx->setTextSize(2);
  gfx->setCursor(15, 140);
  gfx->println("USB Display Ready");
}

void loop() {
  // Wait for 2-byte sync header: 0xAA 0x55
  if (Serial.available() < 1) return;
  if (Serial.read() != 0xAA) return;

  uint8_t b2 = 0;
  if (!readExact(&b2, 1, 200) || b2 != 0x55) return;

  // Read 2-byte little-endian JPEG length
  uint8_t lenBytes[2];
  if (!readExact(lenBytes, 2, 200)) return;
  uint16_t jpgLen = lenBytes[0] | (lenBytes[1] << 8);

  if (jpgLen == 0 || jpgLen > sizeof(jpgBuf)) {
    Serial.write('E'); // Frame too big
    return;
  }

  // Read full JPEG payload and decode to TFT
  if (readExact(jpgBuf, jpgLen, 1500)) {
    if (jpeg.openRAM(jpgBuf, jpgLen, jpegDrawCallback)) {
      jpeg.decode(0, 0, 0);
      jpeg.close();
    }
    Serial.write('K'); // ACK: ready for next frame
  }
}
```

---

## 2. Host Script Setup (Laptop / Raspberry Pi)

### Install Dependencies
```bash
pip install pyserial mss pillow
```
*(On Windows with Python 3.12+, you can use `py -3.12 -m pip install pyserial mss pillow`.)*

### Streamer Script (`usb_display.py`)
Close the Arduino IDE Serial Monitor before running, update `PORT` to match your ESP32-C3 (`COMx` on Windows, `/dev/ttyACM0` on Linux/Raspberry Pi), and run `python usb_display.py`.

```python
import io
import struct
import time
import serial
import mss
from PIL import Image

PORT = "COM8"          # Windows: "COMx" | Linux / Pi: "/dev/ttyACM0"
WIDTH, HEIGHT = 240, 320
JPEG_QUALITY = 50      # Keep frames under 25 KB
CAPTURE_REGION = {"top": 100, "left": 100, "width": 480, "height": 640}

ser = serial.Serial()
ser.port = PORT
ser.baudrate = 115200
ser.timeout = 2
ser.dtr = True         # Required for ESP32-C3 native USB-CDC data flow
ser.rts = False        # Prevents resetting the board on port open
ser.open()
time.sleep(0.5)
ser.reset_input_buffer()

print(f"Streaming to {PORT}... Press Ctrl+C to stop.")

with mss.MSS() as sct:
    try:
        while True:
            raw = sct.grab(CAPTURE_REGION)
            img = Image.frombytes("RGB", raw.size, raw.rgb)
            img = img.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=JPEG_QUALITY, subsampling=2)
            data = buf.getvalue()

            if len(data) > 25000:
                print(f"Skipped: frame too large ({len(data)} bytes)")
                continue

            ser.write(struct.pack("<BBH", 0xAA, 0x55, len(data)) + data)
            ack = ser.read(1)
            print(f"Sent {len(data)} bytes -> ACK: {ack}")
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()
```

---

## Troubleshooting

* **Solid white screen after flashing:**
  1. Ensure **Tools → USB CDC On Boot** is set to **Enabled**.
  2. Verify `LCD_RD` is tied to `3V3` and that `3V3` actually measures ~3.3V on the shield.
  3. Try swapping `Arduino_ILI9341` for `Arduino_ST7789`, `Arduino_ILI9325`, or `Arduino_ILI9342`.
* **Stuck on `USB Display Ready` / `ACK: b''`:**
  * Make sure `Serial.setRxBufferSize(32768);` is called *before* `Serial.begin(115200);`.
  * Keep `ser.dtr = True` and `ser.rts = False` in `usb_display.py`.
* **Screen blinks when stopping the Python script:**
  * `ser.rts` is toggling the ESP32-C3 reset line. Confirm `ser.rts = False` is set before `ser.open()`.

---

## Future Upgrade Path (ESP32-S3)

Migrating this project to an **ESP32-S3** unlocks:
* **Hardware 8-bit Parallel DMA (`Arduino_ESP32LCD8`)** for 15–30 FPS rendering.
* **Programmable USB-OTG (TinyUSB)** to implement the **GUD (Generic USB Display)** protocol—allowing Linux and Raspberry Pi to recognize the 2.4" TFT as a native second monitor without any Python capture script.
* **Extra GPIOs** to re-enable the shield's resistive touchscreen and microSD card slot.