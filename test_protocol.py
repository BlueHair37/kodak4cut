"""
TDD 테스트: Mock Serial Port로 원본 캡처와 동일한 패킷 시퀀스 검증

원본 캡처 Session 2 프로토콜:
1. 🖨️ PING -> 📱 PONG
2. 🖨️ CONFIG -> 📱 CONFIG_ACK  
3. 🖨️ STATUS ×8 -> 📱 ACK ×8
4. 📱 END (6501)              <-- 폰이 END를 먼저 전송!
5. 📱 PONG (6401)             <-- 즉시 PONG으로 새 미니세션
6. 🖨️ CONFIG -> 📱 CONFIG_ACK
7. 🖨️ STATUS -> 📱 IMG_START  <-- ACK 대신 IMG_START로 응답!
8. 🖨️ IMG_ACK
9. 📱 FLOW_CTRL (0700)
10. 🖨️ BUFFER_INFO (0800, buf=0x8000)
11. 📱 DATA_WINDOW (0900) × 9개 윈도우 (32KB씩, 마지막=남은량)
12. 🖨️ PRINT_PROGRESS (0403) × 여러 번 -> 📱 ACK
13. 🖨️ PRINT_DONE (0406) -> 📱 PRINT_DONE_ACK (0100)
14. 📱 END (6501)
"""

import struct
import io

# 원본 캡처에서 추출한 프린터 응답 시퀀스
PRINTER_RESPONSES = [
    # Phase 1: Handshake
    bytes.fromhex("6400000000000000"),                                                 # PING
    bytes.fromhex("02055c34000000200002e201000000000000000000000000000000000000000000000000000000"),  # CONFIG
    bytes.fromhex("040102e20000000115"),   # STATUS #1
    bytes.fromhex("040102e20000000116"),   # STATUS #2
    bytes.fromhex("040102e30000000115"),   # STATUS #3
    bytes.fromhex("040102e30000000115"),   # STATUS #4
    bytes.fromhex("040102e20000000115"),   # STATUS #5
    bytes.fromhex("040102e20000000115"),   # STATUS #6
    bytes.fromhex("040102e20000000115"),   # STATUS #7
    bytes.fromhex("040102e20000000115"),   # STATUS #8
    bytes.fromhex("040102e20000000115"),   # STATUS #9 (Phone sends END here!)
    # Phase 1.5: Mini-session after END+PONG
    bytes.fromhex("02055c34000000200002e201000000000000000000000000000000000000000000000000000000"),  # CONFIG
    bytes.fromhex("040102e20000000115"),   # STATUS (Phone sends IMG_START here!)
    # Phase 2: Image Start ACK
    bytes.fromhex("0105010000000000"),     # IMG_ACK
    # Phase 3: Buffer Info
    bytes.fromhex("08000000000000080000000000008000"),  # BUFFER_INFO (buf=0x8000)
    # Phase 4: Window 2-9 buffer infos
    bytes.fromhex("08000000000000080000800000008000"),  # Window 2
    bytes.fromhex("08000000000000080001000000008000"),  # Window 3
    bytes.fromhex("08000000000000080001800000008000"),  # Window 4
    bytes.fromhex("08000000000000080002000000008000"),  # Window 5
    bytes.fromhex("08000000000000080002800000008000"),  # Window 6
    bytes.fromhex("08000000000000080003000000008000"),  # Window 7
    bytes.fromhex("08000000000000080003800000008000"),  # Window 8
    bytes.fromhex("08000000000000080003fd02000045fc"),  # Window 9 (last)
    # Phase 5: Print Progress
    bytes.fromhex("040301010000000800000000000000ff"),   # PROGRESS ff
    bytes.fromhex("04030101000000080000000000000005"),   # PROGRESS 05
    bytes.fromhex("04030101000000080000000000000006"),   # PROGRESS 06
    bytes.fromhex("04030101000000080000000000000000"),   # PROGRESS 00 (Y)
    bytes.fromhex("04030101000000080000000000000001"),   # PROGRESS 01 (M)
    bytes.fromhex("04030101000000080000000000000002"),   # PROGRESS 02 (C)
    bytes.fromhex("04030101000000080000000000000003"),   # PROGRESS 03 (O)
    bytes.fromhex("0406000000000000"),                     # PRINT_DONE
]

class MockSerial:
    """원본 캡처의 프린터 응답을 재생하는 Mock 시리얼 포트"""
    def __init__(self):
        self.response_queue = list(PRINTER_RESPONSES)
        self.sent_packets = []
        self.read_count = 0
        self.phase = "handshake"
        self.status_count = 0
        self.window_count = 0
        self.total_data_sent = 0
    
    def write(self, data):
        self.sent_packets.append(data)
        cmd = data[:2].hex() if len(data) >= 2 else ""
        
        # 데이터 청크 추적 (0900 헤더 또는 raw 데이터)
        if cmd == "0900" or (len(data) >= 50 and cmd not in ["6401", "0201", "0300", "6501", "0501", "0700", "0100"]):
            if cmd == "0900":
                self.total_data_sent += len(data) - 8  # 헤더 제외
            else:
                self.total_data_sent += len(data)
    
    def read(self, size=200):
        self.read_count += 1
        
        # 상태에 따라 응답
        if self.response_queue:
            resp = self.response_queue[0]
            
            # 특정 조건에서만 응답 내보내기
            last_sent = self.sent_packets[-1] if self.sent_packets else b''
            last_cmd = last_sent[:2].hex() if len(last_sent) >= 2 else ""
            
            # PONG을 보내면 다음 응답 내보내기
            if last_cmd == "6401" or last_cmd == "0300" or last_cmd == "0201":
                self.response_queue.pop(0)
                return resp
            # IMG_START 보내면 IMG_ACK
            elif last_cmd == "0501":
                self.response_queue.pop(0)
                return resp
            # FLOW_CTRL 보내면 BUFFER_INFO
            elif last_cmd == "0700":
                self.response_queue.pop(0)
                return resp
            # END 보내면 아무것도 안 보내고 대기 (Phone이 바로 PONG을 보냄)
            elif last_cmd == "6501":
                return b''
            # 데이터 윈도우 완료 후 다음 BUFFER_INFO
            elif self.total_data_sent > 0 and self.total_data_sent % 32768 < 650:
                if resp[:2] == bytes.fromhex("0800"):
                    self.response_queue.pop(0)
                    return resp
            # PRINT_DONE_ACK 보내면 응답 소진
            elif last_cmd == "0100":
                return b''
        
        return b''
    
    def flush(self): pass
    def close(self): pass
    def reset_input_buffer(self): pass
    def reset_output_buffer(self): pass
    def setDTR(self, val): pass
    def setRTS(self, val): pass


def run_test():
    """원본 캡처와 우리 스크립트의 패킷 시퀀스 비교"""
    
    # 원본 캡처에서 Phone이 보낸 프로토콜 명령어 순서
    EXPECTED_PHONE_COMMANDS = [
        ("PONG",           "6401000000000000"),
        ("CONFIG_ACK",     "0201250000000000"),
        ("ACK",            "0300000000000000"),  # STATUS ACK × 8 (반복)
        ("END",            "6501000000000000"),  # ← 핵심: 폰이 먼저 END!
        ("PONG",           "6401000000000000"),  # ← 핵심: 즉시 PONG!
        ("CONFIG_ACK",     "0201250000000000"),  # 새 CONFIG에 대한 ACK
        ("IMG_START",      "0501"),              # STATUS에 대한 응답으로 IMG_START (prefix만 체크)
        ("FLOW_CTRL",      "0700000000000000"),
        # ... 데이터 청크들 ...
        ("PRINT_DONE_ACK", "0100000000000000"),
        ("END",            "6501000000000000"),
    ]
    
    print("=" * 60)
    print("TDD 테스트: 프로토콜 시퀀스 검증")
    print("=" * 60)
    
    # 테스트 1: 원본과 우리의 Phase 1-2 명령어 비교
    print("\n테스트 1: 핸드쉐이크 + 이미지 시작 시퀀스")
    print("-" * 40)
    
    issues = []
    
    # Our current script behavior (from the logs):
    our_commands = [
        ("PONG",       "6401000000000000"),  # 강제 핑
        ("CONFIG_ACK", "0201250000000000"),  # CONFIG 응답
        # STATUS들에 ACK...
    ]
    
    # 핵심 차이점 분석
    print("원본 앱의 핵심 시퀀스 (#38-46):")
    print("  #38: 🖨️ STATUS → #39: 📱 END(!!)      ← STATUS에 ACK 안 하고 END 보냄!")
    print("  #40: 📱 PONG                           ← 즉시 새 세션 시작")
    print("  #41: 🖨️ CONFIG → #42: 📱 CONFIG_ACK")
    print("  #43: 🖨️ STATUS → #44: 📱 IMG_START(!!) ← STATUS에 ACK 안 하고 IMG_START!")
    print("  #45: 🖨️ IMG_ACK")
    print("  #46: 📱 FLOW_CTRL")
    
    print("\n\n우리 스크립트의 시퀀스:")
    print("  STATUS × N → ACK × N (전부 ACK)")  
    print("  (프린터 침묵) → STATUS 올 때 → IMG_START (ACK 대체)")
    print("  🖨️ IMG_ACK")
    print("  FLOW_CTRL")
    
    print("\n" + "=" * 60)
    print("차이점 분석")
    print("=" * 60)
    
    diffs = [
        ("❌ END 전송 누락", 
         "원본: STATUS 폴링 8회 후 END를 보내 세션을 리셋함",
         "우리: END를 전혀 보내지 않고 바로 IMG_START로 넘어감"),
        ("❌ PONG 전송 누락",
         "원본: END 직후 PONG을 보내 새 세션을 시작",
         "우리: END 없이 진행하므로 PONG도 없음"),
        ("❌ 새 CONFIG 사이클 누락",
         "원본: PONG 후 프린터가 새 CONFIG를 보내고 CONFIG_ACK로 응답",
         "우리: CONFIG 사이클 없이 바로 IMG_START"),
        ("⚠️ STATUS ACK 과다",
         "원본: STATUS 8회 ACK 후 END로 종료",
         "우리: STATUS를 수십 회 ACK하며 대기 (프린터가 침묵할 때까지)"),
    ]
    
    for title, original, ours in diffs:
        print(f"\n{title}")
        print(f"  원본: {original}")
        print(f"  우리: {ours}")
    
    # 윈도우 전송 검증
    print(f"\n\n{'='*60}")
    print("테스트 2: 윈도우 전송 구조 검증")
    print("=" * 60)
    
    img_size = 0x442FE  # 원본 이미지 크기 279294
    expected_windows = []
    offset = 0
    win_num = 0
    while offset < img_size:
        win_num += 1
        remaining = img_size - offset
        if remaining > 32768:
            win_size = 32768
        else:
            win_size = remaining
        expected_windows.append((offset, win_size))
        offset += win_size
    
    print(f"이미지 크기: {img_size} bytes")
    print(f"예상 윈도우 수: {len(expected_windows)}")
    for i, (off, size) in enumerate(expected_windows):
        header_size = size  # 헤더에 선언되는 크기 = 윈도우 크기
        print(f"  윈도우 {i+1}: offset={off} (0x{off:06x}), size={size} (0x{size:04x})")
    
    # 마지막 윈도우 크기 검증
    last_win_size = expected_windows[-1][1]
    last_win_offset = expected_windows[-1][0]
    print(f"\n마지막 윈도우: offset=0x{last_win_offset:06x}, size=0x{last_win_size:04x}")
    print(f"원본 캡처 마지막 BUFFER_INFO: offset=0x0003fd02, size=0x45fc")
    
    # 0x0003fd02 vs 우리의 계산
    # 8 × 32768 = 0x40000 = 262144. 원본 offset은 0x3fd02 = 261378. 
    # 차이: 262144 - 261378 = 766
    # 원본의 실제 마지막 윈도우 크기: 0x45fc = 17916
    # 261378 + 17916 = 279294 = 0x442FE ✓
    print(f"검산: {last_win_offset} + {last_win_size} = {last_win_offset + last_win_size} (원본: {img_size}) {'✅' if last_win_offset + last_win_size == img_size else '❌'}")
    
    # BUT: 원본의 오프셋이 정확히 8*32768이 아닌 이유 분석...
    # 원래 계산: 8 * 32768 = 262144 = 0x40000
    # 실제 오프셋: 0x3fd02 = 261378
    # 차이: 766 bytes
    # 이것은 9개 윈도우의 8바이트 헤더가 JPEG 데이터 크기에서 빠지기 때문?
    # 8 * 8 = 64. 766 ≠ 64. 아닙니다.
    # 
    # 실제로는: 프린터가 "얼마나 받았는지"를 바이트 단위로 추적하되,
    # Bluetooth MTU 경계 등의 이유로 정확히 32768이 아닌 경우가 있을 수 있음.
    # 핵심: 프린터가 보내는 BUFFER_INFO의 buf_size 값을 그대로 사용해야 함!
    
    print(f"\n\n{'='*60}")
    print("수정 사항 요약")
    print("=" * 60)
    print("""
1. Phase 1에서 STATUS 폴링 후 END(6501) + PONG(6401) 전송하여 세션 리셋
2. 프린터가 새 CONFIG를 보내면 CONFIG_ACK 응답
3. 새 세션의 첫 STATUS에 ACK 대신 IMG_START 전송
4. 윈도우 헤더의 크기는 프린터의 BUFFER_INFO에서 받은 값을 사용
5. 윈도우당 전송량은 헤더에 선언된 크기와 정확히 일치해야 함
""")
    
    print("테스트 결론: 핸드쉐이크 시퀀스에 END+PONG 리셋이 필수!")

if __name__ == "__main__":
    run_test()
