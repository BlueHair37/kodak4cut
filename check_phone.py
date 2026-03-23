with open("spp_dump.txt") as f:
    phone_pkts = []
    for line in f:
        parts = line.strip().split()
        if len(parts) >= 3 and parts[0] == "0x00":
             phone_pkts.append(parts[2])

print("Phone sent the following sequence of packet lengths:")
lens = [len(x)//2 for x in phone_pkts]
print(lens[:50])

print("\nFirst few non-8-byte packets sent by Phone:")
for p in phone_pkts[:20]:
    if len(p)//2 != 8:
        print(f"Len {len(p)//2}: {p[:60]}")
        
print("\nLook for JPEG MAGIC (ffd8ffe0):")
for i, p in enumerate(phone_pkts[:20]):
    if "ffd8" in p:
        print(f"Index {i} contains JPEG header at offset {p.find('ffd8')//2}")
        print(f"Packet context: {p[:100]}")
