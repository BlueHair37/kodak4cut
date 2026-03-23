import time
import objc

try:
    import IOBluetooth
    HAS_IO_BT = True
except ImportError:
    HAS_IO_BT = False

def unpair_device(target_prefix="Kodak"):
    if not HAS_IO_BT:
        print("IOBluetooth framework is not available.")
        return False

    devices = IOBluetooth.IOBluetoothDevice.pairedDevices()
    if not devices:
        print("No paired devices found.")
        return False

    for device in devices:
        name = device.name()
        if name and name.startswith(target_prefix):
            print(f"Found target device: {name} (Address: {device.addressString()})")
            
            # Method 1: removeFromSystem (Common in older macOS)
            if hasattr(device, 'removeFromSystem'):
                print("Trying removeFromSystem()...")
                res = device.removeFromSystem()
                print(f"Result: {res}")
                return True
                
            # Method 2: performSelector for hidden methods
            print("Trying performSelector('removeFromSystem')...")
            try:
                device.performSelector_(objc.selector(b'removeFromSystem', signature=b'I@:'))
                print("Successfully called removeFromSystem via selector")
                return True
            except Exception as e:
                print(f"Failed via selector: {e}")

            # Method 3: Using IOBluetoothPreferences
            print("Trying IOBluetoothPreferences...")
            try:
                prefs = objc.lookUpClass("IOBluetoothPreferences").alloc().init()
                prefs.removeDevice_(device)
                print("Successfully called removeDevice_ on IOBluetoothPreferences")
                return True
            except Exception as e:
                print(f"Failed via IOBluetoothPreferences: {e}")

    print(f"Device starting with '{target_prefix}' not found.")
    return False

if __name__ == "__main__":
    unpair_device("Kodak")
