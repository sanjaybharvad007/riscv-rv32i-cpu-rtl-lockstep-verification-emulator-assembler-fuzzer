package main

import (
	"reflect"
	"testing"
)

func TestSameSeedSameProgram(t *testing.T) {
	a, b := Generate(7, 300, 0), Generate(7, 300, 0)
	if !reflect.DeepEqual(a.Words, b.Words) {
		t.Fatal("the same seed gave different programs")
	}
	if reflect.DeepEqual(a.Words, Generate(8, 300, 0).Words) {
		t.Fatal("different seeds gave the same program")
	}
}

// Decode just enough to check the promises the generator makes.
func TestStructuralGuarantees(t *testing.T) {
	for seed := int64(1); seed <= 40; seed++ {
		p := Generate(seed, 400, 0)
		n := len(p.Words)
		for i, w := range p.Words {
			opcode, rd, f3, rs1 := w&0x7f, (w>>7)&31, (w>>12)&7, (w>>15)&31
			writes := opcode == 0x37 || opcode == 0x17 || opcode == 0x6f || opcode == 0x67 || opcode == 0x03 || opcode == 0x13 || opcode == 0x33
			if writes && rd == regBase && i > 1 {
				t.Fatalf("seed %d word %d (%08x) overwrites the data base register", seed, i, w)
			}
			if writes && rd == regScratch && !(opcode == 0x17 && w>>12 == 0) {
				t.Fatalf("seed %d word %d (%08x) overwrites the scratch register", seed, i, w)
			}
			switch opcode {
			case 0x63:
				off := int32((w>>31)<<12|((w>>7)&1)<<11|((w>>25)&63)<<5|((w>>8)&15)<<1) << 19 >> 19
				if off < 4 || off > 32 || off%4 != 0 || i+int(off)/4 >= n {
					t.Fatalf("seed %d word %d: branch offset %d", seed, i, off)
				}
			case 0x6f:
				off := int32((w>>31)<<20|((w>>12)&255)<<12|((w>>20)&1)<<11|((w>>21)&1023)<<1) << 11 >> 11
				if off < 4 || off > 32 || i+int(off)/4 >= n {
					t.Fatalf("seed %d word %d: jal offset %d", seed, i, off)
				}
			case 0x03, 0x23:
				imm := int32(w) >> 20
				if opcode == 0x23 {
					imm = int32((w>>25)<<5|((w>>7)&31)) << 20 >> 20
				}
				size := int32(1) << (f3 & 3)
				if rs1 != regBase || imm < 0 || imm+size > 4*DataWords || imm%size != 0 {
					t.Fatalf("seed %d word %d (%08x): memory access offset %d size %d base x%d", seed, i, w, imm, size, rs1)
				}
			}
		}
		for _, w := range p.Words[n-12:] {
			if w != 0x73 {
				t.Fatalf("seed %d: the program does not end in ecall padding", seed)
			}
		}
	}
}

// A jalr reads the scratch register that the auipc just before it set. No branch or jump may land between them.
func TestNothingLandsBetweenAuipcAndJalr(t *testing.T) {
	for seed := int64(1); seed <= 200; seed++ {
		p := Generate(seed, 600, 0)
		landed := map[int]bool{}
		for i, w := range p.Words {
			switch w & 0x7f {
			case 0x63:
				landed[i+int(int32((w>>31)<<12|((w>>7)&1)<<11|((w>>25)&63)<<5|((w>>8)&15)<<1)<<19>>19)/4] = true
			case 0x6f:
				landed[i+int(int32((w>>31)<<20|((w>>12)&255)<<12|((w>>20)&1)<<11|((w>>21)&1023)<<1)<<11>>11)/4] = true
			case 0x67:
				landed[i-1+int((int32(w)>>20)&^1)/4] = true
			}
		}
		for i, w := range p.Words {
			if w&0x7f == 0x67 && landed[i] {
				t.Fatalf("seed %d: something jumps straight to the jalr at word %d", seed, i)
			}
		}
	}
}

func TestEveryInstructionAppearsAcrossSeeds(t *testing.T) {
	seen := map[string]int{}
	for seed := int64(1); seed <= 30; seed++ {
		for k, v := range Generate(seed, 500, 0).Kinds {
			seen[k] += v
		}
	}
	for _, name := range []string{"lui", "auipc", "jal", "jalr", "beq", "bne", "blt", "bge", "bltu", "bgeu", "lb", "lh", "lw", "lbu", "lhu", "sb", "sh", "sw",
		"addi", "slti", "sltiu", "xori", "ori", "andi", "slli", "srli", "srai", "add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and", "ecall"} {
		if seen[name] == 0 {
			t.Errorf("%s was never generated", name)
		}
	}
	if seen["trap_illegal"] != 0 {
		t.Error("traps were generated although they were switched off")
	}
}

func TestTrapModeGeneratesTraps(t *testing.T) {
	kinds := Generate(3, 2000, 0.05).Kinds
	if kinds["trap_illegal"] == 0 || kinds["trap_misaligned_load"] == 0 || kinds["trap_misaligned_store"] == 0 {
		t.Fatalf("%v", kinds)
	}
}

func TestLoadConstantCoversTheSignCarry(t *testing.T) {
	for _, v := range []uint32{0, 0x7ff, 0x800, 0xfff, 0x12345800, 0x80000000, 0xffffffff, DataBase} {
		g := &generator{kinds: map[string]int{}, targets: map[int]bool{}}
		g.loadConstant(5, v)
		hi := g.words[0] >> 12
		lo := int32(g.words[1]) >> 20
		if hi<<12+uint32(lo) != v {
			t.Errorf("%#x: lui %#x, addi %d", v, hi, lo)
		}
	}
}
