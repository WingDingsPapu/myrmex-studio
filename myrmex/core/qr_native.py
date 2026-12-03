from __future__ import annotations

import socket

SVG_NS = "http:" + chr(47) * 2 + "www.w3.org/2000/svg"


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.3)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    try:
        host_ip = socket.gethostbyname(socket.gethostname())
        if host_ip and not host_ip.startswith("127."):
            return host_ip
    except Exception:
        pass
    return "127.0.0.1"


def make_qr_svg(text: str) -> str:
    data_bytes = text.encode("utf-8")[:53]
    ver = 3
    size = 17 + 4 * ver
    data_cap = 55
    ecc_len = 15

    bits = [0, 1, 0, 0]
    ln = len(data_bytes)
    for b in range(7, -1, -1):
        bits.append((ln >> b) & 1)
    for byte in data_bytes:
        for b in range(7, -1, -1):
            bits.append((byte >> b) & 1)
    for _ in range(min(4, data_cap * 8 - len(bits))):
        bits.append(0)
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords: list[int] = []
    for i in range(0, len(bits), 8):
        v = 0
        for b in range(8):
            v = (v << 1) | bits[i + b]
        codewords.append(v)

    pad_bytes = [0xEC, 0x11]
    p_idx = 0
    while len(codewords) < data_cap:
        codewords.append(pad_bytes[p_idx % 2])
        p_idx += 1

    gf_exp = [0] * 512
    gf_log = [0] * 256
    x = 1
    for i in range(255):
        gf_exp[i] = x
        gf_log[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        gf_exp[i] = gf_exp[i - 255]

    def gf_mul(a: int, b: int) -> int:
        if a == 0 or b == 0:
            return 0
        return gf_exp[gf_log[a] + gf_log[b]]

    gen = [1]
    for i in range(ecc_len):
        nxt = [0] * (len(gen) + 1)
        factor = gf_exp[i]
        for j, g in enumerate(gen):
            nxt[j] ^= g
            nxt[j + 1] ^= gf_mul(g, factor)
        gen = nxt

    rem = [0] * ecc_len
    for cw in codewords:
        lead = cw ^ rem[0]
        rem = rem[1:] + [0]
        if lead != 0:
            for j in range(ecc_len):
                rem[j] ^= gf_mul(gen[j + 1], lead)

    all_cw = codewords + rem
    all_bits: list[int] = []
    for cw in all_cw:
        for b in range(7, -1, -1):
            all_bits.append((cw >> b) & 1)
    all_bits.extend([0] * 7)

    mat: list[list[int | None]] = [[None] * size for _ in range(size)]
    func = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: bool, is_f: bool = True) -> None:
        if 0 <= r < size and 0 <= c < size:
            mat[r][c] = 1 if val else 0
            if is_f:
                func[r][c] = True

    def place_finder(r0: int, c0: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_inner = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_mod(r, c, in_outer and (on_border or in_inner), True)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    ar, ac = size - 7, size - 7
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            on_b = abs(dr) == 2 or abs(dc) == 2
            is_c = dr == 0 and dc == 0
            set_mod(ar + dr, ac + dc, on_b or is_c, True)

    for i in range(8, size - 8):
        set_mod(6, i, i % 2 == 0, True)
        set_mod(i, 6, i % 2 == 0, True)

    set_mod(size - 8, 8, True, True)

    for i in range(9):
        if i != 6:
            func[8][i] = True
            func[i][8] = True
    for i in range(8):
        func[8][size - 1 - i] = True
        func[size - 1 - i][8] = True

    bit_idx = 0
    up = True
    c = size - 1
    while c > 0:
        if c == 6:
            c -= 1
        rows_iter = range(size - 1, -1, -1) if up else range(size)
        for r in rows_iter:
            for dc in (0, -1):
                cc = c + dc
                if not func[r][cc]:
                    bit = all_bits[bit_idx] if bit_idx < len(all_bits) else 0
                    bit_idx += 1
                    if (r + cc) % 2 == 0:
                        bit ^= 1
                    mat[r][cc] = bit
        up = not up
        c -= 2

    fmt_val = 0x77C4
    fmt_bits = [(fmt_val >> i) & 1 for i in range(14, -1, -1)]
    coords1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    coords2 = [(size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8), (size - 5, 8), (size - 6, 8), (size - 7, 8), (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5), (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1)]
    for i in range(15):
        mat[coords1[i][0]][coords1[i][1]] = fmt_bits[i]
        mat[coords2[i][0]][coords2[i][1]] = fmt_bits[i]

    rects: list[str] = []
    for r in range(size):
        for c in range(size):
            if mat[r][c]:
                rects.append(f'<rect x="{c + 2}" y="{r + 2}" width="1" height="1"/>')
    vb = size + 4
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {vb} {vb}" shape-rendering="crispEdges">'
        f'<rect width="{vb}" height="{vb}" fill="#fffbeb"/>'
        f'<g fill="#140c07">{"".join(rects)}</g></svg>'
    )
