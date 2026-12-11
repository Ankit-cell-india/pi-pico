import asyncio
import uuid
import serial
from winrt.windows.devices.bluetooth import BluetoothError
from winrt.windows.devices.bluetooth.genericattributeprofile import (
    GattServiceProvider,
    GattServiceProviderAdvertisingParameters,
    GattLocalCharacteristicParameters,
    GattCharacteristicProperties,
    GattProtectionLevel,
)
from winrt.windows.storage.streams import DataWriter

WOKWI_PORT = "rfc2217://localhost:4000"
BAUD = 115200

SERVICE_UUID = uuid.UUID("0000ffe0-0000-1000-8000-00805f9b34fb")
CHAR_UUID    = uuid.UUID("0000ffe1-0000-1000-8000-00805f9b34fb")

def make_ibuffer(data: bytes):
    writer = DataWriter()
    writer.write_bytes(list(data))
    return writer.detach_buffer()

async def main():
    ser = serial.serial_for_url(WOKWI_PORT, baudrate=BAUD, timeout=0.05)
    print(f"Connected to Wokwi on {WOKWI_PORT}")

    sp_result = await GattServiceProvider.create_async(SERVICE_UUID)
    if sp_result.error != BluetoothError.SUCCESS:
        raise RuntimeError(f"Bluetooth adapter error: {sp_result.error} (is Bluetooth ON?)")

    provider = sp_result.service_provider

    params = GattLocalCharacteristicParameters()
    params.characteristic_properties = (
        GattCharacteristicProperties.READ
        | GattCharacteristicProperties.WRITE_WITHOUT_RESPONSE
        | GattCharacteristicProperties.NOTIFY
    )
    params.read_protection_level = GattProtectionLevel.PLAIN

    char_result = await provider.service.create_characteristic_async(CHAR_UUID, params)
    if char_result.error != BluetoothError.SUCCESS:
        raise RuntimeError(f"Characteristic error: {char_result.error}")

    char = char_result.characteristic

    adv = GattServiceProviderAdvertisingParameters()
    adv.is_discoverable = True
    adv.is_connectable = True
    provider.start_advertising(adv)

    print("Laptop Bluetooth advertising Khata GATT service (0xFFE0)!")
    print("On Android Chrome: tap 'Sync Device' -> select your laptop's name.")

    buf = b""
    try:
        while True:
            chunk = ser.read(256)
            if chunk:
                buf += chunk
                while b"@@SYNC:" in buf:
                    start = buf.find(b"@@SYNC:")
                    end = buf.find(b"@@", start + 7)
                    if end == -1:
                        break
                    packet = buf[start:end + 2]
                    buf = buf[end + 2:]

                    # Stream in 20-byte BLE chunks
                    for i in range(0, len(packet), 20):
                        ibuf = make_ibuffer(packet[i:i + 20])
                        await char.notify_value_async(ibuf)
                        await asyncio.sleep(0.02)

                    print(f"Sent {len(packet)} bytes over Bluetooth to Android!")
            await asyncio.sleep(0.05)
    finally:
        provider.stop_advertising()
        ser.close()

if __name__ == "__main__":
    asyncio.run(main())