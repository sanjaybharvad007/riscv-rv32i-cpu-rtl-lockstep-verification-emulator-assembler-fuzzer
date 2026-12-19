# Bubble sort of eight signed words in memory, then a position-weighted checksum that is only right if the
# order is right. Sorted: -9 -2 0 3 5 7 11 40. Result: a0 = sum of (i+1) * value[i] = 463.
        la   s0, data
        li   s1, 8                   # n
outer:  li   t0, 0                   # swapped = 0
        li   t1, 1                   # i = 1
inner:  bge  t1, s1, check
        slli t2, t1, 2
        add  t2, t2, s0              # &data[i]
        lw   t3, -4(t2)
        lw   t4, 0(t2)
        ble  t3, t4, next            # signed comparison
        sw   t4, -4(t2)
        sw   t3, 0(t2)
        li   t0, 1
next:   addi t1, t1, 1
        j    inner
check:  bnez t0, outer
        li   a0, 0
        li   t1, 0
sum:    bge  t1, s1, done
        slli t2, t1, 2
        add  t2, t2, s0
        lw   t3, 0(t2)
        addi t4, t1, 1               # weight i + 1, applied by repeated addition
wloop:  beqz t4, wdone
        add  a0, a0, t3
        addi t4, t4, -1
        j    wloop
wdone:  addi t1, t1, 1
        j    sum
done:   ecall
        .align 4
data:   .word 5, -2, 40, 0, 11, -9, 7, 3
