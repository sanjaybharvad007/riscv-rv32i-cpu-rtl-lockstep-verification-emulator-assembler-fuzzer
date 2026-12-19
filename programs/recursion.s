# Recursive factorial with a stack: call, ret, saved registers. Result: a0 = 10! = 3628800.
        li   sp, 0x8000
        li   a0, 10
        call fact
        ecall

fact:   addi sp, sp, -8
        sw   ra, 4(sp)
        sw   s0, 0(sp)
        mv   s0, a0
        li   t0, 2
        blt  a0, t0, base
        addi a0, a0, -1
        call fact                    # a0 = (n-1)!
        mv   a1, s0
        call times                   # a0 = a0 * n
        j    out
base:   li   a0, 1
out:    lw   s0, 0(sp)
        lw   ra, 4(sp)
        addi sp, sp, 8
        ret

times:  mv   t1, a0                  # a0 = a0 * a1 by shift and add
        li   a0, 0
tloop:  beqz a1, tdone
        andi t2, a1, 1
        beqz t2, tskip
        add  a0, a0, t1
tskip:  slli t1, t1, 1
        srli a1, a1, 1
        j    tloop
tdone:  ret
