# Fibonacci by iteration. Result: a0 = fib(20) = 6765.
        li   t0, 20          # how many steps
        li   a0, 0           # fib(0)
        li   t1, 1           # fib(1)
loop:   beqz t0, done
        add  t2, a0, t1
        mv   a0, t1
        mv   t1, t2
        addi t0, t0, -1
        j    loop
done:   ecall
