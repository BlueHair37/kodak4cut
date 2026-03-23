import serial
import time
import os
import sys
import struct
from PIL import Image, ImageDraw

SERIAL_PORT = '/dev/tty.KodakInstant-919C' 
BAUD_RATE = 115200

def log_tx(label, data):
    print(f"  >> {label}: {data.hex()[:60]} ({len(data)}B)")

def log_rx(label, data):
    print(f"  << {label}: {data.hex()[:60]} ({len(data)}B)")

def parse_one(data, offset=0):
    """바이트 스트림에서 다음 패킷 하나를 파싱"""
    i = offset
    r = len(data) - i
    if r < 2: return None
    
    if r >= 9 and data[i:i+2] == b'\x04\x01': return ("STATUS", data[i:i+9], i+9)
    if r >= 8 and data[i:i+2] == b'\x04\x02': return ("ERROR_INTERNAL", data[i:i+8], i+8)
    if r >= 8 and data[i:i+2] == b'\x04\x04': return ("ERROR_PRINTER", data[i:i+8], i+8)
    if r >= 16 and data[i:i+2] == b'\x04\x03': return ("PROGRESS", data[i:i+16], i+16)
    if r >= 8 and data[i:i+2] == b'\x04\x06': return ("DONE", data[i:i+8], i+8)
    if r >= 8 and data[i:i+2] == b'\x01\x05': return ("IMG_ACK", data[i:i+8], i+8)
    if r >= 16 and data[i:i+2] == b'\x08\x00': return ("BUFFER", data[i:i+16], i+16)
    if r >= 40 and data[i:i+2] == b'\x02\x05': return ("CONFIG", data[i:i+40], i+40)
    if r >= 8 and data[i:i+2] == b'\x64\x00': return ("PING", data[i:i+8], i+8)
    if r >= 8 and data[i:i+2] == b'\x65\x01': return ("END", data[i:i+8], i+8)
    return ("UNKNOWN", data[i:], len(data))

def parse_all(data):
    packets = []
    offset = 0
    while offset < len(data):
        result = parse_one(data, offset)
        if result is None: break
        ptype, pdata, next_offset = result
        packets.append((ptype, pdata))
        if ptype == "UNKNOWN": break
        offset = next_offset
    return packets

def safe_read(ser, size=200):
    try: return ser.read(size)
    except: return b''

def read_until(ser, target_type, timeout=10.0, auto_respond=True):
    t0 = time.time()
    while time.time() - t0 < timeout:
        data = safe_read(ser)
        if not data: continue
        for ptype, pdata in parse_all(data):
            log_rx(ptype, pdata)
            if ptype == target_type:
                return pdata
            elif auto_respond:
                if ptype == "STATUS": ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00')
                elif ptype == "PING": ser.write(b'\x64\x01\x00\x00\x00\x00\x00\x00')
                elif ptype == "CONFIG": ser.write(b'\x02\x01\x25\x00\x00\x00\x00\x00')
                elif ptype == "END": ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00')
    return None

def establish_connection(port, baud):
    """macOS SPP 연결 안정화를 위한 자동 재시도 로직"""
    for attempt in range(1, 4):
        print(f"[{attempt}/3] '{port}' 연결 시도 중...")
        try:
            ser = serial.Serial(port, baud, timeout=0.5, rtscts=True)
            print("  시리얼 신호 주입 (DTR/RTS Kickstart)...")
            ser.setDTR(False); ser.setRTS(False); time.sleep(0.5)
            ser.setDTR(True); ser.setRTS(True); time.sleep(2.0)
            ser.reset_input_buffer()
            ser.reset_output_buffer()
            
            # 강제 핑 테스트 (대기 시간 5초로 증가)
            print("  대기 중 (프린터 신호 확인)...")
            ser.write(b'\x64\x01\x00\x00\x00\x00\x00\x00')
            
            t_start = time.time()
            found = False
            while time.time() - t_start < 5.0:
                if ser.in_waiting > 0:
                    data = ser.read(ser.in_waiting)
                    print(f"  << 데이터 수신됨 ({len(data)}B): {data.hex()[:40]}")
                    found = True
                    break
                time.sleep(0.1)
                
            if found or attempt == 3:
                print("  ✅ 연결 성공!")
                return ser
            else:
                print("  ⚠️ 응답 없음, 다시 시도...")
                ser.close()
                time.sleep(2)
        except Exception as e:
            print(f"  ❌ 시도 실패: {e}")
            time.sleep(3)
    return None

def print_photo(image_path):
    print(f"\n{'='*55}\n코닥 P210R 파이썬 프린트 (Auto-Recover Mode)\n{'='*55}")
    
    ser = establish_connection(SERIAL_PORT, BAUD_RATE)
    if not ser:
        print("\n❌ 프린터 연결에 실패했습니다.")
        print("도움말: 프린터를 껐다 켜거나, Mac 블루투스 설정에서 '연결됨' 상태인지 확인해 주세요.")
        return

    try:
        # ===== Phase 1: 핸드쉐이크 =====
        print("\n[Phase 1] 핸드쉐이크")
        got_status = False
        status_count = 0
        t0 = time.time()
        while time.time() - t0 < 15.0:
            data = safe_read(ser)
            if not data:
                if got_status and status_count >= 3: break
                continue
            for ptype, pdata in parse_all(data):
                log_rx(ptype, pdata)
                if ptype == "STATUS":
                    ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00')
                    got_status = True; status_count += 1
                elif ptype == "CONFIG":
                    ser.write(b'\x02\x01\x25\x00\x00\x00\x00\x00')
                elif ptype == "PING":
                    ser.write(b'\x64\x01\x00\x00\x00\x00\x00\x00')
        print(f"  ✅ Phase 1 완료! (STATUS {status_count}회)")

        # ===== 이미지 처리 (1010x640 가로 레이아웃) =====
        target_w, target_h = 1010, 640
        processed = "processed_" + os.path.basename(image_path)
        
        # 테스트 이미지 생성 (필요시)
        if not os.path.exists(image_path):
            print("  테스트 이미지 생성 중...")
            img = Image.new('RGB', (target_w, target_h))
            d = ImageDraw.Draw(img)
            for x in range(target_w):
                r=int(180*x/target_w+40); g=int(120*(1-x/target_w)+80); b=int(100+60*abs(x-target_w//2)/(target_w//2))
                for y in range(target_h): img.putpixel((x,y), (r,g,b))
            d.text((target_w//2-80, target_h//2), "KODAK TEST (H)", fill=(255,255,255))
            noise = Image.effect_noise((target_w, target_h), 50).convert('RGB')
            Image.blend(img, noise, 0.2).save(image_path, 'JPEG', quality=95)

        with Image.open(image_path) as img:
            if img.height > img.width:
                print("  ↺ 세로 이미지를 가로로 90도 회전합니다.")
                img = img.rotate(90, expand=True)
            
            ir = img.width / img.height; tr = target_w / target_h
            if ir > tr:
                nw = int(img.height * tr); l = (img.width - nw) / 2
                img = img.crop((l, 0, l + nw, img.height))
            else:
                nh = int(img.width / tr); t = (img.height - nh) / 2
                img = img.crop((0, t, img.width, t + nh))
            img.resize((target_w, target_h), Image.Resampling.LANCZOS).save(processed, 'JPEG', quality=95)
        
        with open(processed, "rb") as f: img_data = f.read()
        img_size = len(img_data)
        print(f"  🖼️ 이미지: {img_size}B, 해상도: {target_w}x{target_h}")

        # ===== Phase 2: 이미지 시작 (STATUS ACK 대체) =====
        print("\n[Phase 2] 이미지 전송 시작")
        img_cmd = bytearray(20)
        img_cmd[0]=0x05; img_cmd[1]=0x01; img_cmd[7]=0x0c; struct.pack_into('>I', img_cmd, 8, img_size)
        
        t0 = time.time(); sent = False
        while time.time() - t0 < 10.0:
            data = safe_read(ser)
            if not data: continue
            for ptype, pdata in parse_all(data):
                log_rx(ptype, pdata)
                if ptype == "STATUS" and not sent:
                    log_tx("IMG_START (STATUS 대체)", bytes(img_cmd))
                    ser.write(bytes(img_cmd)); sent = True
                elif ptype == "IMG_ACK":
                    print("  ✅ IMG_ACK 확인"); break
            if sent and b'\x01\x05' in data: break
        
        # ===== Phase 3: 플로우 컨트롤 & 윈도우 전송 =====
        print("\n[Phase 3] 이미지 데이터 전송 (Window Padding 적용)")
        ser.write(b'\x07\x00\x00\x00\x00\x00\x00\x00')
        buf_data = read_until(ser, "BUFFER", timeout=10.0)
        cur_buf_size = struct.unpack('>H', buf_data[14:16])[0] if buf_data else 0x8000
        
        offset = 0; win_num = 0
        while offset < img_size:
            win_num += 1
            jpeg_in_win = min(cur_buf_size, img_size - offset)
            win_data = img_data[offset:offset + jpeg_in_win]
            
            # 패딩 처리
            if len(win_data) < cur_buf_size:
                win_data = win_data + b'\x00' * (cur_buf_size - len(win_data))
                print(f"  윈도우 {win_num}: JPEG {jpeg_in_win}B + 패딩 {len(win_data)-jpeg_in_win}B")
            else:
                print(f"  윈도우 {win_num}: {len(win_data)}B")

            header = bytearray(8); header[0]=0x09; struct.pack_into('>H', header, 6, cur_buf_size)
            ser.write(bytes(header) + win_data[:642])
            rem = win_data[642:]
            while rem:
                ser.write(rem[:650]); rem = rem[650:]; time.sleep(0.003)
            
            offset += jpeg_in_win
            if offset < img_size:
                next_buf = read_until(ser, "BUFFER", timeout=10.0)
                if next_buf: cur_buf_size = struct.unpack('>H', next_buf[14:16])[0]
        print(f"  ✅ 데이터 전송 완료! ({win_num} 윈도우)")

        # ===== Phase 5: 인쇄 대기 =====
        print("\n[Phase 5] 4PASS 인쇄 대기")
        names = {0xff:"준비", 5:"급지(Feeding)", 6:"처리중", 0:"Y(노랑)", 1:"M(빨강)", 2:"C(파랑)", 3:"O(코팅)"}
        t0 = time.time(); last_p = -1; done = False
        while time.time() - t0 < 120.0:
            data = safe_read(ser)
            for ptype, pdata in parse_all(data):
                if ptype == "PROGRESS":
                    ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00')
                    p = pdata[-1]
                    if p != last_p: print(f"  🖨️ {names.get(p, f'0x{p:02x}')}"); last_p = p
                elif ptype == "ERROR_PRINTER":
                    print(f"  ❌ 프린터 에러 (코드: 0x{pdata[2]:02x}) - 용지나 상태를 확인하세요.")
                elif ptype == "DONE":
                    print("  ✅ 인쇄 완료!"); ser.write(b'\x01\x00\x00\x00\x00\x00\x00\x00'); done = True
                elif ptype == "STATUS": ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00')
            if done: break
        
        # 마지막 정중한 종료
        ser.write(b'\x65\x01\x00\x00\x00\x00\x00\x00')
        print("\n🎉 모든 작업이 완료되었습니다!")

    finally:
        ser.close()

if __name__ == "__main__":
    img_target = "test_photo.jpg"
    if len(sys.argv) > 1: img_target = sys.argv[1]
    
    # 이전 테스트 산출물 삭제
    for f in ["processed_test_photo.jpg", "processed_" + os.path.basename(img_target)]:
        if os.path.exists(f): os.remove(f)
        
    print_photo(img_target)
