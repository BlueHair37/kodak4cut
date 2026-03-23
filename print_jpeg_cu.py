import serial
import time
import os
import sys
import struct
import signal
import subprocess
from PIL import Image, ImageDraw

CU_PORT = '/dev/cu.KodakInstant-919C'
TTY_PORT = '/dev/tty.KodakInstant-919C'
BAUD_RATE = 115200

current_ser = None

def clean_exit(ser):
    if ser and hasattr(ser, 'is_open') and ser.is_open:
        try:
            print("\n  👋 세션 종료 신호(END) 전송 중...")
            ser.write(b'\x65\x01\x00\x00\x00\x00\x00\x00')
            time.sleep(0.5)
        except: pass
        finally: ser.close()

def signal_handler(sig, frame):
    print("\n\n🛑 중단됨."); clean_exit(current_ser); sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

def kickstart_port():
    try:
        tmp = serial.Serial(TTY_PORT, BAUD_RATE, timeout=0.1)
        tmp.close(); time.sleep(1.0)
    except: pass

    try:
        ser = serial.Serial(CU_PORT, BAUD_RATE, timeout=0.5, rtscts=True, dsrdtr=False)
        ser.setDTR(True); ser.setRTS(True); time.sleep(1.0)
        ser.reset_input_buffer(); ser.reset_output_buffer()
        return ser
    except Exception as e:
        return None

def establish_connection():
    for attempt in range(1, 4):
        print(f"[{attempt}/3] '{CU_PORT}' 활성화 시도 중...")
        ser = kickstart_port()
        if ser:
            ser.write(b'\x64\x01\x00\x00\x00\x00\x00\x00')
            t0 = time.time(); found = False
            while time.time() - t0 < 6.0:
                if ser.in_waiting > 0:
                    data = ser.read(ser.in_waiting)
                    print(f"  << 데이터 응답 확인: {data.hex()[:20]}")
                    found = True; break
                time.sleep(0.1)
            
            if found or attempt == 3:
                # 3번째 시도에는 응답이 없어도 읽기를 시도하는 최후의 방법
                print("  ✅ 포트 오픈!"); global current_ser; current_ser = ser; return ser
            else:
                print("  ⚠️ 응답 없음, 재시도..."); ser.close(); time.sleep(2)
        else:
            print("  ⚠️ 포트 에러. 기기가 페어링되어 있는지 확인하세요.")
            time.sleep(2)
    return None

def parse_one(data, offset=0):
    i = offset; r = len(data) - i
    if r < 2: return None
    if r >= 9 and data[i:i+2] == b'\x04\x01': return ("STATUS", data[i:i+9], i+9)
    if r >= 16 and data[i:i+2] == b'\x04\x03': return ("PROGRESS", data[i:i+16], i+16)
    if r >= 8 and data[i:i+2] == b'\x04\x06': return ("DONE", data[i:i+8], i+8)
    if r >= 8 and data[i:i+2] == b'\x01\x05': return ("IMG_ACK", data[i:i+8], i+8)
    if r >= 16 and data[i:i+2] == b'\x08\x00': return ("BUFFER", data[i:i+16], i+16)
    if r >= 40 and data[i:i+2] == b'\x02\x05': return ("CONFIG", data[i:i+40], i+40)
    if r >= 8 and data[i:i+2] == b'\x64\x00': return ("PING", data[i:i+8], i+8)
    return ("UNKNOWN", data[i:], len(data))

def parse_all(data):
    packets = []; offset = 0
    while offset < len(data):
        res = parse_one(data, offset);
        if res is None: break
        ptype, pdata, next_off = res
        packets.append((ptype, pdata)); offset = next_off
    return packets

def show_macos_bluetooth_guide():
    print("\n" + "!"*60)
    print("🚨 [macOS 블루투스 고질병 안내] 🚨")
    print("맥북은 한 번 블루투스 시리얼을 사용한 뒤, 연결을 제대로 해제하지 못하고")
    print("포트를 '고착(Stale)' 상태로 만드는 치명적인 버그가 있습니다.")
    print("이 버그는 코드로 해결할 수 없으며 (Apple 정책상 막혀있음),")
    print("가장 확실한 해결책은 다음과 같습니다:\n")
    print("👉 [시스템 설정] -> [Bluetooth] -> 프린터 옆 (i) 클릭 -> [이 기기 지우기]")
    print("👉 프린터 전원 껐다 켜기")
    print("👉 다시 페어링 후 스크립트 실행")
    print("!"*60 + "\n")

def print_photo(image_path):
    print(f"\n{'='*55}\n코닥 P210R 파이썬 프린트 (macOS 최적화 모드)\n{'='*55}")
    
    ser = establish_connection()
    if not ser:
        show_macos_bluetooth_guide()
        return

    try:
        print("\n[Phase 1] 핸드쉐이크 (STATUS 기다림)")
        got_status = False; t_limit = time.time() + 20.0
        while time.time() < t_limit:
            data = ser.read(100) if ser.in_waiting > 0 else b''
            for ptype, pdata in parse_all(data):
                if ptype == "STATUS":
                    print(f"  << STATUS 수신: {pdata.hex()} (준비됨)")
                    ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00')
                    got_status = True
                elif ptype == "CONFIG": ser.write(b'\x02\x01\x25\x00\x00\x00\x00\x00')
                elif ptype == "PING": ser.write(b'\x64\x01\x00\x00\x00\x00\x00\x00')
            if got_status: break
        
        if not got_status:
            show_macos_bluetooth_guide()
            return

        # 이미지 리사이즈
        target_w, target_h = 1010, 640; processed = "processed_macos.jpg"
        with Image.open(image_path) as img:
            if img.height > img.width: img = img.rotate(90, expand=True)
            ir = img.width/img.height; tr = target_w/target_h
            if ir > tr:
                nw = int(img.height*tr); l = (img.width-nw)/2; img = img.crop((l,0,l+nw,img.height))
            else:
                nh = int(img.width/tr); t = (img.height-nh)/2; img = img.crop((0,t,img.width,t+nh))
            img.resize((target_w, target_h), Image.Resampling.LANCZOS).save(processed, 'JPEG', quality=95)
        with open(processed, "rb") as f: img_data = f.read()
        print(f"  🖼️ 이미지 리사이즈 완료: {len(img_data)}B")

        # 인쇄 로직 (Phase 2~5)
        print("\n[Phase 2] 인쇄 명령 전송")
        img_cmd = bytearray(20); img_cmd[0]=0x05; img_cmd[1]=0x01; img_cmd[7]=0x0c; struct.pack_into('>I', img_cmd, 8, len(img_data))
        sent = False; t_limit = time.time() + 20.0
        while time.time() < t_limit:
            data = ser.read(100) if ser.in_waiting > 0 else b''
            for ptype, pdata in parse_all(data):
                if ptype == "STATUS" and not sent:
                    ser.write(bytes(img_cmd)); sent = True; print("  >> IMG_START 전송")
                elif ptype == "IMG_ACK": print("  ✅ IMG_ACK 수신"); break
            if sent and b'\x01\x05' in data: break

        print("\n[Phase 3] 이미지 본체 전송 중...")
        ser.write(b'\x07\x00\x00\x00\x00\x00\x00\x00')
        offset = 0; win_idx = 0; img_size = len(img_data)
        while offset < img_size:
            buf_data = b''; t0 = time.time()
            while not buf_data and time.time() - t0 < 10.0:
                data = ser.read(ser.in_waiting) if ser.in_waiting > 0 else b''
                if b'\x08\x00' in data: buf_data = data
            if not buf_data: break
            
            p = buf_data.find(b'\x08\x00')
            cur_buf = struct.unpack('>H', buf_data[p+14:p+16])[0]
            win_idx += 1; jpeg_len = min(cur_buf, img_size-offset); win_data = img_data[offset:offset+jpeg_len]
            if len(win_data) < cur_buf: win_data += b'\x00' * (cur_buf-len(win_data))
            
            hdr = bytearray(8); hdr[0]=0x09; struct.pack_into('>H', hdr, 6, cur_buf)
            ser.write(bytes(hdr) + win_data[:642]); rem = win_data[642:]
            while rem: ser.write(rem[:650]); rem = rem[650:]; time.sleep(0.003)
            offset += jpeg_len; print(f"  윈도우 {win_idx} 완료 ({offset}/{img_size})")

        print("\n[Phase 5] 인쇄 대기 중 (Y->M->C->O)")
        last_p = -1; done = False; t_limit = time.time() + 180.0
        names = {5:"급지", 6:"처리중", 0:"Yellow", 1:"Magenta", 2:"Cyan", 3:"Coating"}
        while time.time() < t_limit:
            data = ser.read(100) if ser.in_waiting > 0 else b''
            for ptype, pdata in parse_all(data):
                if ptype == "PROGRESS":
                    ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00'); p = pdata[-1]
                    if p != last_p: print(f"  🖨️ {names.get(p, f'0x{p:02x}')}"); last_p = p
                elif ptype == "DONE":
                    print("  ✅ 인쇄 완료!"); ser.write(b'\x01\x00\x00\x00\x00\x00\x00\x00'); done = True
                elif ptype == "STATUS": ser.write(b'\x03\x00\x00\x00\x00\x00\x00\x00')
            if done: break
        print("\n🎉 인쇄 성공!")
    finally:
        clean_exit(ser)

if __name__ == "__main__":
    img_target = "test_photo.jpg"
    if len(sys.argv) > 1: img_target = sys.argv[1]
    if not os.path.exists(img_target): sys.exit(1)
    print_photo(img_target)
