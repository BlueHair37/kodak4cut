
# 원본 캡처 세션 분리 분석
# 6400(Ping)이나 6501(END)를 경계로 세션을 나누어 분석

with open("spp_dump.txt") as f:
    lines = f.readlines()

sessions = []
current_session = []

for i, line in enumerate(lines):
    parts = line.strip().split()
    if len(parts) < 3:
        continue
    direction = parts[0]
    length = int(parts[1])
    data = parts[2]
    sender = "PHONE" if direction == "0x00" else "PRINTER"
    
    # 세션 구분: 프린터의 Ping(6400)은 새 세션 시작
    if data.startswith("6400") and sender == "PRINTER" and current_session:
        sessions.append(current_session)
        current_session = []
    
    current_session.append((i, sender, length, data))

if current_session:
    sessions.append(current_session)

print(f"총 {len(sessions)}개 세션 발견\n")

for s_idx, session in enumerate(sessions):
    print(f"{'='*80}")
    print(f"세션 {s_idx + 1} ({len(session)}개 패킷)")
    print(f"{'='*80}")
    
    has_image = False
    has_print_progress = False
    
    for pkt_idx, sender, length, data in session:
        marker = ""
        if data.startswith("6400"): marker = " ◀ PING"
        elif data.startswith("6401"): marker = " ◀ PONG"
        elif data.startswith("020125"): marker = " ◀ CONFIG_ACK"
        elif data.startswith("0205"): marker = " ◀ CONFIG"
        elif data.startswith("0401"): marker = f" ◀ STATUS(byte4={data[6:8]})"
        elif data.startswith("6501"): marker = " ◀◀ END!!"
        elif data.startswith("0501") and length == 20: 
            marker = " ◀◀ IMG_START!!"
            has_image = True
        elif data.startswith("0105"): marker = " ◀◀ IMG_START_ACK"
        elif data.startswith("0700"): marker = " ◀◀ FLOW_CTRL"
        elif data.startswith("0800"): marker = f" ◀◀ BUFFER_INFO"
        elif data.startswith("0900"): marker = " ◀◀ DATA_WINDOW_START"
        elif data.startswith("0403"): 
            marker = f" ◀◀ PRINT_PROGRESS(last_byte={data[-2:]})"
            has_print_progress = True
        elif data.startswith("0406"): marker = " ◀◀ PRINT_DONE"
        elif data.startswith("0100"): marker = " ◀ PRINT_DONE_ACK"
        elif data.startswith("0300"): marker = " ◀ ACK"
        elif length >= 650: marker = " (img_chunk)"
        
        # 이미지 데이터 청크는 요약만
        if length >= 650 and not data.startswith("0900"):
            continue  # 스킵
        
        if length > 60:
            print(f"  #{pkt_idx:3} {sender:7} {length:4}B: {data[:40]}...{marker}")
        else:
            print(f"  #{pkt_idx:3} {sender:7} {length:4}B: {data}{marker}")
    
    # 세션 요약
    summary = []
    if has_image: summary.append("🖼️ 이미지전송")
    if has_print_progress: summary.append("🖨️ 인쇄진행")
    print(f"\n  >>> 이 세션: {', '.join(summary) if summary else '상태폴링/대기 세션'}")
    print()
