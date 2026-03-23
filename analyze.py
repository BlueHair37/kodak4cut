import sys
from collections import Counter

phone_to_printer = []
printer_to_phone = []

with open("spp_dump.txt") as f:
    for line in f:
        parts = line.strip().split()
        if len(parts) >= 3:
            direction, length, data = parts[0], int(parts[1]), parts[2]
            if direction == "0x01":
                phone_to_printer.append(data)
            else:
                printer_to_phone.append(data)

print(f"Total Sent (Phone -> Printer): {len(phone_to_printer)} packets")
print(f"Total Received (Printer -> Phone): {len(printer_to_phone)} packets")

sent_lens = Counter([len(x)//2 for x in phone_to_printer])
recv_lens = Counter([len(x)//2 for x in printer_to_phone])
print("Sent packet lengths (Bytes):", dict(sent_lens))
print("Recv packet lengths (Bytes):", dict(recv_lens))

# Let's see the first few large packets
large_packets = [x for x in phone_to_printer if len(x)//2 > 50]
if large_packets:
    print("\nFirst 3 large packets sent (hex):")
    for i, pkt in enumerate(large_packets[:3]):
        print(f"[{i}] Length: {len(pkt)//2} => {pkt[:60]}...")
else:
    print("No large packets > 50 bytes found.")
    
# Check command sequences
print("\nUnique 8-byte commands sent by Phone:", len(set([x for x in phone_to_printer if len(x)//2 == 8])))
print("Unique 8-byte responses from Printer:", len(set([x for x in printer_to_phone if len(x)//2 == 8])))
