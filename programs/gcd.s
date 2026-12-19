# Greatest common divisor by repeated subtraction. Result: a0 = gcd(1071, 462) = 21.
        li   a0, 1071
        li   a1, 462
loop:   beq  a0, a1, done
        bltu a0, a1, less
        sub  a0, a0, a1
        j    loop
less:   sub  a1, a1, a0
        j    loop
done:   ecall
