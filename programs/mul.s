# Multiplication by shift and add (RV32I has no multiply instruction). Result: a0 = 1234 * 5678 = 7006652.
        li   a1, 1234
        li   a2, 5678
        li   a0, 0
loop:   beqz a2, done
        andi t0, a2, 1
        beqz t0, skip
        add  a0, a0, a1
skip:   slli a1, a1, 1
        srli a2, a2, 1
        j    loop
done:   ecall
