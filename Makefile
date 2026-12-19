# `make build` compiles the emulator (C), the assembler (Rust) and the program generator (Go) into build/.
.PHONY: build emulator assembler fuzzer programs test experiments report verilog clean

PROGRAMS := $(patsubst programs/%.s,build/programs/%.bin,$(wildcard programs/*.s))

build: emulator assembler fuzzer programs

emulator:
	mkdir -p build
	$(CC) -O2 -Wall -Wextra -o build/rvemu emulator/rvemu.c

assembler:
	cd assembler && cargo build --release
	mkdir -p build && cp assembler/target/release/rvasm build/

fuzzer:
	mkdir -p build
	cd fuzzer && go build -o ../build/rvfuzz .

programs: assembler $(PROGRAMS)

build/programs/%.bin: programs/%.s
	mkdir -p build/programs
	build/rvasm $< -o $@

test: build
	cd assembler && cargo test --release
	cd fuzzer && go vet ./... && go test ./...
	cd disassembler && node --test test/*.test.ts
	python -m pytest -q

verilog:                      ## write rtl/cpu.v from the Amaranth description
	mkdir -p rtl
	python -m rvcore.synth rtl/cpu.v

experiments: build
	python experiments/run_all.py

report:
	python scripts/report.py

clean:
	rm -rf build assembler/target
