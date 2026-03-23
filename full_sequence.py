
# 프린터(0x01)와 폰(0x00)의 전체 통신 순서를 자세히 확인

with open("spp_dump.txt") as f:
    lines = f.readlines()

print("=" * 80)
print("전체 통신 시퀀스 (처음 70개 패킷)")
print("=" * 80)

for i, line in enumerate(lines[:70]):
    parts = line.strip().split()
    if len(parts) < 3:
        continue
    direction = parts[0]
    length = int(parts[1])
    data = parts[2]
    
    sender = "📱 PHONE  " if direction == "0x00" else "🖨️ PRINTER"
    
    # 650바이트 이미지 조각은 앞 20자만
    if length == 650:
        print(f"{i:3}: {sender} -> {length:4}B: {data[:40]}...")
    else:
        print(f"{i:3}: {sender} -> {length:4}B: {data}")

print("\n" + "=" * 80)
print("핵심: 20바이트 패킷 분석")
print("=" * 80)
for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) >= 3:
        length = int(parts[1])
        if length == 20:
            sender = "📱 PHONE  " if parts[0] == "0x00" else "🖨️ PRINTER"
            print(f"Index {i}: {sender} -> {parts[2]}")

print("\n" + "=" * 80)
print("핵심: 98바이트 패킷 분석")
print("=" * 80)
for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) >= 3:
        length = int(parts[1])
        if length == 98:
            sender = "📱 PHONE  " if parts[0] == "0x00" else "🖨️ PRINTER"
            print(f"Index {i}: {sender} -> {parts[2][:60]}...")

print("\n" + "=" * 80)
print("핵심: 196바이트 패킷 분석")
print("=" * 80)
for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) >= 3:
        length = int(parts[1])
        if length == 196:
            sender = "📱 PHONE  " if parts[0] == "0x00" else "🖨️ PRINTER"
            print(f"Index {i}: {sender} -> {parts[2][:60]}...")

print("\n" + "=" * 80)
print("핵심: 632바이트 패킷 분석")
print("=" * 80)
for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) >= 3:
        length = int(parts[1])
        if length == 632:
            sender = "📱 PHONE  " if parts[0] == "0x00" else "🖨️ PRINTER"
            print(f"Index {i}: {sender} -> {parts[2][:60]}...")

print("\n" + "=" * 80)
print("핵심: 80바이트 패킷 분석")
print("=" * 80)
for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) >= 3:
        length = int(parts[1])
        if length == 80:
            sender = "📱 PHONE  " if parts[0] == "0x00" else "🖨️ PRINTER"
            print(f"Index {i}: {sender} -> {parts[2][:60]}...")
