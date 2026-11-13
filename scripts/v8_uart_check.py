import glob, time, serial   # pip install pyserial

port = glob.glob("/dev/cu.usbserial-*")[0]
print(f"port: {port}")

errs = []
with serial.Serial(port, 115200, timeout=1) as s:
    s.reset_input_buffer()
    prev, n = None, 0
    t0 = time.time()
    while time.time() - t0 < 60:              # 收 60 秒
        chunk = s.read(4096)
        for i, b in enumerate(chunk):
            if prev is not None:
                exp = (prev + 1) & 0xFF
                if b != exp:
                    # 記錄：第幾個 byte、時間、這次讀到多少、在 chunk 裡的位置、預期值、實際值
                    errs.append((n, time.time() - t0, len(chunk), i, exp, b))
            prev = b
            n += 1
    dt = time.time() - t0

print(f"{n} bytes, {len(errs)} errors, {n / dt:.0f} B/s")

# 印出前 30 個錯誤的細節
for idx, t, clen, pos, exp, got in errs[:30]:
    skip = (got - exp) & 0xFF                 # 跳了幾號：小的正數代表 byte 被丟掉
    print(f"#{idx:7d} t={t:6.2f}s chunk={clen:4d} pos={pos:4d} "
          f"exp={exp:02x} got={got:02x} skip={skip:3d} xor={exp ^ got:08b}")