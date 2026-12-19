# Shifts, comparisons and logic with negative numbers. Result: a0 = 0x0000a5c3, built from pieces that each
# go wrong under a different arithmetic mistake:
#   srai(-64, 3) = -8          -> low byte 0xf8 after andi 0xff ... combined below
        li   t0, -64
        srai t1, t0, 3               # -8  (arithmetic shift keeps the sign)
        srli t2, t0, 28              # 15  (logical shift does not)
        slt  t3, t0, zero            # 1   (-64 < 0 as signed)
        sltu t4, t0, zero            # 0   (nothing is below 0 as unsigned)
        slti t5, t0, -63             # 1
        sltiu t6, zero, -1           # 1   (the immediate is sign-extended, then compared as unsigned)
        andi a1, t1, 0xff            # 0xf8
        xori a2, t2, 0x55            # 0x5a
        add  a0, t3, t4              # 1
        add  a0, a0, t5              # 2
        add  a0, a0, t6              # 3
        slli a1, a1, 8               # 0xf800
        or   a0, a0, a1              # 0xf803
        slli a2, a2, 4               # 0x5a0
        xor  a0, a0, a2              # 0xfda3
        li   a3, 0x5860
        xor  a0, a0, a3              # 0xa5c3
        ecall
