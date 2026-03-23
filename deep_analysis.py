
# 원본 캡처의 전체 프로토콜 시퀀스를 패턴별로 분석

with open("spp_dump.txt") as f:
    lines = f.readlines()

print("=" * 90)
print("원본 캡처 전체 통신 시퀀스 (모든 패킷)")
print("=" * 90)

phase_markers = []

for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) < 3:
        continue
    direction = parts[0]
    length = int(parts[1])
    data = parts[2]
    
    sender = "📱 PHONE  " if direction == "0x00" else "🖨️ PRINTER"
    
    # 중요 이벤트 마킹
    marker = ""
    if data.startswith("6400"):
        marker = " ◀◀ PING (새 사이클 시작)"
    elif data.startswith("6401"):
        marker = " ◀◀ PONG"
    elif data.startswith("0205"):
        marker = " ◀◀ CONFIG"
    elif data.startswith("020125"):
        marker = " ◀◀ CONFIG ACK"
    elif data.startswith("6501"):
        marker = " ◀◀ END SIGNAL !!"
        phase_markers.append(("END", i))
    elif data.startswith("0501") and length == 20:
        marker = " ◀◀ IMAGE START CMD !!"
        phase_markers.append(("IMG_START", i))
    elif data.startswith("0105"):
        marker = " ◀◀ IMAGE START ACK !!"
    elif data.startswith("0700"):
        marker = " ◀◀ FLOW CTRL START !!"
        phase_markers.append(("FLOW", i))
    elif data.startswith("0800"):
        marker = " ◀◀ BUFFER INFO !!"
    elif data.startswith("0900"):
        marker = " ◀◀ FIRST IMAGE CHUNK !!"
        phase_markers.append(("FIRST_CHUNK", i))
    elif length == 650 and not data.startswith("0900"):
        marker = " (img chunk)"
    
    if length > 100:
        print(f"{i:4}: {sender} -> {length:4}B: {data[:40]}...{marker}")
    else:
        print(f"{i:4}: {sender} -> {length:4}B: {data}{marker}")

# 이미지 전송 이후 패킷도 분석
print("\n" + "=" * 90)
print("주요 이벤트 위치")
print("=" * 90)
for tag, idx in phase_markers:
    print(f"  {tag:20} at packet #{idx}")

# 0402 패킷이 원본 캡처에 있는지 확인
print("\n" + "=" * 90)
print("원본 캡처에 0402 패킷이 있나?")
print("=" * 90)
count_0402 = 0
for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) >= 3 and parts[2].startswith("0402"):
        count_0402 += 1
        print(f"  발견! 패킷 #{i}: {parts[2]}")
if count_0402 == 0:
    print("  없음! 원본 캡처에는 0402 패킷이 전혀 없습니다.")

# 마지막 이미지 청크 이후 무슨 패킷이 오는지 확인
print("\n" + "=" * 90)
print("마지막 이미지 청크 이후 패킷 (인쇄 트리거?)")
print("=" * 90)
last_650_idx = 0
for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) >= 3 and int(parts[1]) >= 650:
        last_650_idx = i

print(f"마지막 650B 청크: 패킷 #{last_650_idx}")
for i in range(last_650_idx + 1, min(last_650_idx + 20, len(lines))):
    parts = lines[i].strip().split()
    if len(parts) >= 3:
        direction = parts[0]
        length = int(parts[1])
        data = parts[2]
        sender = "📱 PHONE  " if direction == "0x00" else "🖨️ PRINTER"
        print(f"  {i:4}: {sender} -> {length:4}B: {data[:60]}")
