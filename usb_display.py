import io
import struct
import time
import serial
import mss
from PIL import Image

PORT = "COM8"
WIDTH, HEIGHT = 240, 320
JPEG_QUALITY = 50
CAPTURE_REGION = {"top": 100, "left": 100, "width": 480, "height": 640}

ser = serial.Serial()
ser.port = PORT
ser.baudrate = 115200
ser.timeout = 2
ser.dtr = True
ser.rts = False
ser.open()
time.sleep(0.5)
ser.reset_input_buffer()

print(f"Streaming to {PORT} (DTR/RTS off)... Press Ctrl+C to stop.")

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
