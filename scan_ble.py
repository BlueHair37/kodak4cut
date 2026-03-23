import asyncio
from bleak import BleakScanner

async def main():
    print("블루투스 기기 스캔을 시작합니다... (약 5초 소요)")
    devices = await BleakScanner.discover(timeout=5.0)
    print(f"\n총 {len(devices)}개의 기기가 발견되었습니다:\n")
    
    # 신호 강도(RSSI)가 높은 순(가까운 순)으로 정렬
    devices_sorted = sorted(devices, key=lambda d: getattr(d, 'rssi', -999), reverse=True)
    
    for d in devices_sorted:
        name = d.name if d.name else "알 수 없는 기기 (이름 없음)"
        print(f"- [이름]: {name}  |  [UUID 주소]: {d.address}  |  [신호 강도]: {getattr(d, 'rssi', 'N/A')}")

if __name__ == "__main__":
    asyncio.run(main())
