// rvfuzz -seed 1 -n 500 -o program.bin [-traps 0.002] [-stats]
package main

import (
	"encoding/binary"
	"encoding/json"
	"flag"
	"fmt"
	"os"
)

func main() {
	seed := flag.Int64("seed", 1, "random seed; the same seed always gives the same program")
	n := flag.Int("n", 500, "number of random instructions")
	out := flag.String("o", "", "output file (flat little-endian binary)")
	traps := flag.Float64("traps", 0, "probability that an instruction deliberately causes a trap")
	stats := flag.Bool("stats", false, "print how many of each instruction were generated, as JSON")
	flag.Parse()
	if *out == "" || *n < 1 || *n > 7000 || *traps < 0 || *traps > 1 {
		fmt.Fprintln(os.Stderr, "usage: rvfuzz -seed S -n 1..7000 -o program.bin [-traps p] [-stats]")
		os.Exit(2)
	}
	program := Generate(*seed, *n, *traps)
	raw := make([]byte, 4*len(program.Words))
	for i, w := range program.Words {
		binary.LittleEndian.PutUint32(raw[4*i:], w)
	}
	if err := os.WriteFile(*out, raw, 0o644); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if *stats {
		_ = json.NewEncoder(os.Stdout).Encode(program.Kinds)
	}
}
