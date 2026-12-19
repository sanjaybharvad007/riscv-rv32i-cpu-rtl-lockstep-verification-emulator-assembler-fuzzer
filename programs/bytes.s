# Byte and half-word memory access: copy a string byte by byte, then read it back with signed and unsigned
# loads. Result: a0 = 0x0000ff93: unsigned sum of the 11 bytes (0x493 = 1171) plus (lbu of 0xff) * 256 - 256
# ... kept simple below: a0 = number of bytes copied (11) + lb(0x80 byte) + lhu(0x8001 half) = 11 - 128 + 32769 = 32652.
        la   s0, src
        la   s1, dst
        li   a0, 0
copy:   lbu  t0, 0(s0)
        sb   t0, 0(s1)
        beqz t0, copied
        addi s0, s0, 1
        addi s1, s1, 1
        addi a0, a0, 1
        j    copy
copied: la   s2, odd
        lb   t1, 0(s2)               # 0x80 read as signed: -128
        add  a0, a0, t1
        lhu  t2, 2(s2)               # 0x8001 read as unsigned: 32769
        add  a0, a0, t2
        lh   t3, 2(s2)               # the same half read as signed, stored for the trace
        sh   t3, 4(s2)
        ecall
        .align 4
src:    .word 0x6c6c6568, 0x6f77206f, 0x00646c72      # "hello world" and a zero byte
dst:    .space 12
odd:    .word 0x80010080, 0
