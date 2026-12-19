# Sieve of Eratosthenes over one byte per number. Result: a0 = how many primes are below 200 = 46.
        la   s0, sieve
        li   s1, 200
        li   t0, 2
outer:  bge  t0, s1, count
        add  t1, s0, t0
        lbu  t2, 0(t1)
        bnez t2, nexti               # already crossed out
        add  t3, t0, t0              # first multiple
mark:   bge  t3, s1, nexti
        add  t1, s0, t3
        li   t2, 1
        sb   t2, 0(t1)
        add  t3, t3, t0
        j    mark
nexti:  addi t0, t0, 1
        j    outer
count:  li   a0, 0
        li   t0, 2
cloop:  bge  t0, s1, done
        add  t1, s0, t0
        lbu  t2, 0(t1)
        seqz t2, t2
        add  a0, a0, t2
        addi t0, t0, 1
        j    cloop
done:   ecall
        .align 4
sieve:  .space 200
