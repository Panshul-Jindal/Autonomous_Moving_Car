import serial
import serial.rs485
import struct
import crcmod.predefined
import time


class MotorControl:

    def __init__(self, device="/dev/ttyACM0", baud=115200):

        self.ser = serial.rs485.RS485(device, baud, timeout=0)
        self.ser.rs485_mode = serial.rs485.RS485Settings()

        self.crc8 = crcmod.predefined.mkPredefinedCrcFun('crc-8-maxim')

        self.str_10 = ">BBBBBBBBBB"
        self.str_9 = ">BBBBBBBBB"

        self.prev = {
            i: {"speed": 0, "current": 0, "fault": 0}
            for i in range(1, 5)
        }

    def close(self):
        self.ser.close()

    # ==============================
    # Helpers
    # ==============================

    def int16_to_bytes(self, val):
        return [(val >> 8) & 0xFF, val & 0xFF]

    def bytes_to_int16(self, hi, lo):
        val = (hi << 8) | lo
        if val >= 0x8000:
            val -= 0x10000
        return val

    def crc_attach(self, data):
        return data + bytes([self.crc8(data)])

    # ==============================
    # Read feedback
    # ==============================

    def read_reply(self, _id, timeout=0.02):

        start = time.time()

        while time.time() - start < timeout:

            if self.ser.in_waiting >= 10:
                data = self.ser.read(10)

                if len(data) != 10:
                    continue

                if self.crc8(data[:-1]) != data[9]:
                    continue

                if data[1] != 0x64:
                    continue

                speed = self.bytes_to_int16(data[2], data[3])
                current = self.bytes_to_int16(data[4], data[5])
                temp = data[7]
                fault = data[8]

                self.prev[_id] = {
                    "speed": speed,
                    "current": current,
                    "temp": temp,
                    "fault": fault
                }

                return {"type": "motion", **self.prev[_id]}

        return {"type": "timeout", **self.prev[_id]}

    # ==============================
    # Commands
    # ==============================

    def set_drive_mode(self, _id, mode):

        cmd = struct.pack(
            self.str_9,
            _id, 0xA0, mode,
            0, 0, 0, 0, 0, 0
        )

        self.ser.write(self.crc_attach(cmd))

    def send_rpm(self, _id, rpm):

        hi, lo = self.int16_to_bytes(int(rpm))

        cmd = struct.pack(
            self.str_9,
            _id, 0x64,
            hi, lo,
            0, 0, 0, 0, 0
        )

        self.ser.write(self.crc_attach(cmd))

        return self.read_reply(_id)

    def stop(self, _id):
        return self.send_rpm(_id, 0)
