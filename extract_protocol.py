# 원본 캡처에서 정확한 PHONE→PRINTER 패킷 순서 추출
# Session 2 (실제 인쇄 세션) 만 분석

with open("spp_dump.txt") as f:
    lines = f.readlines()

# Session 2: 패킷 #18 ~ #540
print("=" * 80)
print("원본 캡처 Session 2 - PHONE이 보낸 모든 패킷 (정확한 순서)")
print("=" * 80)

phone_packets = []
printer_packets = []

for i, line in enumerate(lines):
    if i < 18 or i > 540:
        continue
    parts = line.strip().split()
    if len(parts) < 3:
        continue
    direction = parts[0]
    length = int(parts[1])
    data = parts[2]
    
    if direction == "0x00":  # PHONE
        phone_packets.append((i, length, data))
    else:  # PRINTER
        printer_packets.append((i, length, data))

print(f"\n총 Phone 패킷: {len(phone_packets)}개")
print(f"총 Printer 패킷: {len(printer_packets)}개")

# Phone이 보낸 비-데이터 패킷만 추출 (프로토콜 명령어)
print(f"\n{'='*80}")
print("PHONE이 보낸 프로토콜 명령어 (650B 이하 이미지 데이터 제외)")
print(f"{'='*80}")

for idx, length, data in phone_packets:
    if length <= 20:  # 프로토콜 명령어
        cmd = data[:4]
        labels = {
            "6401": "PONG", "0201": "CONFIG_ACK", "0300": "ACK",
            "6501": "END", "0501": "IMG_START", "0700": "FLOW_CTRL",
            "0100": "PRINT_DONE_ACK"
        }
        label = labels.get(cmd, f"UNKNOWN({cmd})")
        print(f"  #{idx:3}: {label:20} -> {data}")

# 정확한 전체 시퀀스 추출
print(f"\n{'='*80}")
print("전체 대화 시퀀스 (프로토콜 패킷만)")
print(f"{'='*80}")

for i, line in enumerate(lines):
    if i < 18 or i > 540:
        continue
    parts = line.strip().split()
    if len(parts) < 3:
        continue
    direction = parts[0]
    length = int(parts[1])
    data = parts[2]
    sender = "PHONE  " if direction == "0x00" else "PRINTER"
    
    # 프로토콜 패킷만 (650B 이상 데이터 청크 제외)
    if length <= 40 or data.startswith("0900"):
        print(f"  #{i:3} {sender} {length:4}B {data[:50]}")
    elif length >= 600:
        pass  # 이미지 데이터 생략
    else:
        # 98, 196, 632, 80 등의 이상한 크기 = JPEG 데이터 조각
        pass

# 핵심: 이미지 전송 전 Phone이 보낸 정확한 시퀀스
print(f"\n{'='*80}")
print("핵심 분석: 패킷 #38-#48 (이미지 전송 직전)")
print(f"{'='*80}")
for i, line in enumerate(lines):
    if i < 36 or i > 50:
        continue
    parts = line.strip().split()
    if len(parts) < 3:
        continue
    direction = parts[0]
    length = int(parts[1])
    data = parts[2]
    sender = "📱" if direction == "0x00" else "🖨️"
    print(f"  #{i:3} {sender} {length:4}B {data[:60]}")

# 윈도우별 정확한 바이트 수 계산
print(f"\n{'='*80}")
print("윈도우별 전송 바이트 수")
print(f"{'='*80}")
window_starts = []
buffer_infos = []
for i, line in enumerate(lines):
    if i < 18 or i > 540:
        continue
    parts = line.strip().split()
    if len(parts) < 3:
        continue
    direction = parts[0]
    length = int(parts[1])
    data = parts[2]
    
    if data.startswith("0900") and direction == "0x00":
        window_starts.append(i)
    elif data.startswith("0800") and direction == "0x01":
        buffer_infos.append((i, data))

for w_idx, w_start in enumerate(window_starts):
    # 이 윈도우의 마지막 패킷 찾기 (다음 윈도우 시작 또는 0800 전)
    if w_idx + 1 < len(window_starts):
        w_end = window_starts[w_idx + 1] - 1
    else:
        w_end = 540
    
    total_bytes = 0
    chunk_sizes = []
    for i, line in enumerate(lines):
        if i < w_start or i > w_end:
            continue
        parts = line.strip().split()
        if len(parts) < 3:
            continue
        direction = parts[0]
        length = int(parts[1])
        if direction == "0x00" and length >= 50:
            if i == w_start:
                total_bytes += length - 8  # 첫 청크에서 8바이트 헤더 제외
                chunk_sizes.append(f"{length}(H+{length-8})")
            else:
                total_bytes += length
                chunk_sizes.append(str(length))
    
    # 해당 윈도우의 헤더에서 선언된 크기
    line = lines[w_start].strip().split()
    header_hex = line[2][:16]
    declared_size = int(header_hex[12:16], 16)
    
    print(f"  윈도우 {w_idx+1} (#{w_start}): 헤더 선언={declared_size}(0x{declared_size:04x}), 실제 전송={total_bytes}B, 청크 수={len(chunk_sizes)}")
