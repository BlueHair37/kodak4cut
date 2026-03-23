#!/usr/bin/env python3
"""BTSnoop HCI log parser - extracts SPP/RFCOMM application data."""
import struct
import sys

BTSNOOP_MAGIC = b'btsnoop\x00'
HCI_COMMAND   = 0x01
HCI_ACL_DATA  = 0x02
HCI_SCO_DATA  = 0x03
HCI_EVENT     = 0x04

def parse_btsnoop(path):
    with open(path, 'rb') as f:
        data = f.read()

    if not data.startswith(BTSNOOP_MAGIC):
        print("Not a btsnoop file!")
        return

    # Header: 8 magic + 4 version + 4 datalink
    version, datalink = struct.unpack('>II', data[8:16])
    print(f"BTSnoop version={version}, datalink={datalink}")
    # datalink 1002 = H4, 1001 = UNENCAPSULATED

    pos = 16
    packets = []
    while pos + 24 <= len(data):
        # BTSnoop record: orig_len(4) inc_len(4) flags(4) drops(4) timestamp(8) = 24 bytes
        orig_len, inc_len, flags, drops = struct.unpack('>IIII', data[pos:pos+16])
        ts = struct.unpack('>q', data[pos+16:pos+24])[0]
        pos += 24

        payload = data[pos:pos+inc_len]
        pos += inc_len

        # flags bit0: 0=sent(host->controller), 1=received(controller->host)
        # flags bit1: 1=data lost
        direction = 'RECV' if (flags & 1) else 'SENT'
        packets.append((ts, direction, payload, orig_len))

    print(f"Total packets: {len(packets)}\n")

    # Filter for RFCOMM/SPP application data
    # In H4 format, first byte is packet type indicator
    # ACL: type=0x02, then handle(2B little-endian), total_length(2B)
    # L2CAP: channel_id(2B), length(2B), data
    # RFCOMM: address(1), control(1), length, [FCS]

    rfcomm_sessions = []

    # Track L2CAP channel -> protocol mapping
    # CID 0x0001 = signaling, 0x0040+ = dynamic
    l2cap_cids = {}  # cid -> 'rfcomm' etc

    rfcomm_data = {'SENT': [], 'RECV': []}

    for i, (ts, direction, payload, orig_len) in enumerate(packets):
        if len(payload) < 5:
            continue

        ptype = payload[0]
        if ptype != HCI_ACL_DATA:
            continue

        # ACL header
        if len(payload) < 5:
            continue
        handle_flags = struct.unpack('<H', payload[1:3])[0]
        handle = handle_flags & 0x0FFF
        pb_flag = (handle_flags >> 12) & 0x03
        total_len = struct.unpack('<H', payload[3:5])[0]
        acl_data = payload[5:]

        if len(acl_data) < 4:
            continue

        # L2CAP header
        l2cap_len = struct.unpack('<H', acl_data[0:2])[0]
        cid = struct.unpack('<H', acl_data[2:4])[0]
        l2cap_payload = acl_data[4:]

        if len(l2cap_payload) == 0:
            continue

        # RFCOMM is typically on dynamic CIDs (0x0040-0xFFFF) but not L2CAP signaling
        # PSM 0x0003 = RFCOMM
        # We look for RFCOMM framing: UIH frames carry data
        if cid >= 0x0040:
            # Try parse as RFCOMM UIH frame
            # RFCOMM: Address(1) Control(1) Length(1 or 2) [Credits(1)] Data FCS(1)
            if len(l2cap_payload) < 4:
                continue

            addr = l2cap_payload[0]
            ctrl = l2cap_payload[1]

            # UIH frame: control = 0xEF (or with P/F bit: 0xFF)
            # EA bit in length byte
            if ctrl in (0xEF, 0xFF):
                length_byte = l2cap_payload[2]
                ea = length_byte & 1
                if ea:
                    length = length_byte >> 1
                    data_start = 3
                else:
                    if len(l2cap_payload) < 5:
                        continue
                    length = ((l2cap_payload[3] << 7) | (length_byte >> 1))
                    data_start = 4

                # Credits byte present if control = 0xFF
                if ctrl == 0xFF:
                    data_start += 1

                # DLCI from address
                dlci = addr >> 2

                if dlci > 0 and data_start < len(l2cap_payload):
                    app_data = l2cap_payload[data_start:-1]  # exclude FCS
                    if len(app_data) > 0:
                        rfcomm_data[direction].append((ts, dlci, app_data))

    print(f"RFCOMM app data chunks - SENT: {len(rfcomm_data['SENT'])}, RECV: {len(rfcomm_data['RECV'])}")
    print()

    # Merge and sort by timestamp to reconstruct conversation
    all_chunks = [(ts, 'SENT', dlci, d) for ts, dlci, d in rfcomm_data['SENT']]
    all_chunks += [(ts, 'RECV', dlci, d) for ts, dlci, d in rfcomm_data['RECV']]
    all_chunks.sort(key=lambda x: x[0])

    print("=== RECONSTRUCTED SPP CONVERSATION ===\n")

    # Accumulate and show hex + try to identify packet types
    PACKET_TYPES = {
        0x64: 'PING/CONFIG_REQ',
        0x01: 'ACK/CONFIG_RESP',
        0x9B: 'STATUS',
        0x05: 'IMG_START',
        0x07: 'FLOW_CTRL_REQ',
        0x08: 'BUFFER_INFO',
        0x09: 'DATA_WINDOW',
        0x04: 'PROGRESS',
        0x65: 'END',
    }

    # Buffer to accumulate incomplete packets
    sent_buf = b''
    recv_buf = b''

    for ts, direction, dlci, chunk in all_chunks:
        if direction == 'SENT':
            sent_buf += chunk
        else:
            recv_buf += chunk

        marker = '>>>' if direction == 'SENT' else '<<<'
        hex_str = chunk.hex()
        label = PACKET_TYPES.get(chunk[0], f'0x{chunk[0]:02X}') if chunk else '?'
        print(f"{marker} [{direction}] DLCI={dlci} len={len(chunk):4d} type={label}")
        # Show first 32 bytes
        preview = ' '.join(f'{b:02x}' for b in chunk[:48])
        if len(chunk) > 48:
            preview += f' ... (+{len(chunk)-48} bytes)'
        print(f"    {preview}")

    print(f"\n=== SUMMARY ===")
    print(f"Total SENT bytes: {sum(len(d) for _, _, _, d in all_chunks if _ == _ and True)}")
    sent_total = sum(len(d) for _, dir, _, d in all_chunks if dir == 'SENT')
    recv_total = sum(len(d) for _, dir, _, d in all_chunks if dir == 'RECV')
    print(f"Total SENT bytes: {sent_total}")
    print(f"Total RECV bytes: {recv_total}")

if __name__ == '__main__':
    parse_btsnoop('/Users/Kang/Desktop/kodakprinter/btsnoop_hci.log.filtered')
