with open("spp_dump.txt") as f:
    for i, line in enumerate(f):
        parts = line.strip().split()
        if len(parts) >= 3:
            dir_str, length, data = parts[0], int(parts[1]), parts[2]
            sender = "PHONE" if dir_str == "0x00" else "PRINTER"
            print(f"{i:2}: {sender:7} -> {length:^4} bytes: {data}")
        if i >= 30:
            break
