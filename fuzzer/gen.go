// Package main generates random RV32I programs that are guaranteed to stop.
//
// A random stream of bytes is a poor processor test: almost every word is an illegal instruction, and the
// few legal ones jump into nowhere. These programs are random where it is useful (which instruction, which
// registers, which values) and constrained where it is necessary:
//
//   - branches and jumps only go forward, at most 8 instructions, so the program always reaches its end;
//   - loads and stores go through a base register that points at a data area away from the code;
//   - two registers are reserved (the data base and a scratch register for jalr) and never overwritten.
//
// With -traps, a small fraction of instructions deliberately break a rule (an undefined encoding, a
// misaligned access), to exercise the trap logic. Such a program stops early, at the first one.
package main

import "math/rand"

const (
	regBase    = 31     // points at the data area
	regScratch = 30     // target register for jalr sequences
	DataBase   = 0x8000 // where the data area starts
	DataWords  = 512    // its size in words; offsets stay within 0..2047
)

// Program is a generated program and what was put into it.
type Program struct {
	Words []uint32
	Kinds map[string]int // how many of each instruction, for coverage reports
}

func rType(funct7, rs2, rs1, funct3, rd, opcode uint32) uint32 {
	return funct7<<25 | rs2<<20 | rs1<<15 | funct3<<12 | rd<<7 | opcode
}

func iType(imm int32, rs1, funct3, rd, opcode uint32) uint32 {
	return (uint32(imm)&0xfff)<<20 | rs1<<15 | funct3<<12 | rd<<7 | opcode
}

func sType(imm int32, rs2, rs1, funct3 uint32) uint32 {
	u := uint32(imm)
	return ((u>>5)&0x7f)<<25 | rs2<<20 | rs1<<15 | funct3<<12 | (u&0x1f)<<7 | 0x23
}

func bType(offset int32, rs2, rs1, funct3 uint32) uint32 {
	o := uint32(offset)
	return ((o>>12)&1)<<31 | ((o>>5)&0x3f)<<25 | rs2<<20 | rs1<<15 | funct3<<12 | ((o>>1)&0xf)<<8 | ((o>>11)&1)<<7 | 0x63
}

func jType(offset int32, rd uint32) uint32 {
	o := uint32(offset)
	return ((o>>20)&1)<<31 | ((o>>1)&0x3ff)<<21 | ((o>>11)&1)<<20 | ((o>>12)&0xff)<<12 | rd<<7 | 0x6f
}

type generator struct {
	rng     *rand.Rand
	words   []uint32
	kinds   map[string]int
	traps   float64
	targets map[int]bool // instruction indexes that some earlier branch or jump lands on
}

func (g *generator) emit(kind string, word uint32) {
	g.words = append(g.words, word)
	g.kinds[kind]++
}

// A register that may be read: any of the 32.
func (g *generator) src() uint32 { return uint32(g.rng.Intn(32)) }

// A register that may be written: not the two reserved ones. x0 is allowed on purpose: writes to it must vanish.
func (g *generator) dst() uint32 { return uint32(g.rng.Intn(30)) }

// Interesting immediates: the edges matter more than the middle.
func (g *generator) imm12() int32 {
	switch g.rng.Intn(6) {
	case 0:
		return []int32{0, 1, -1, 2047, -2048, 31, 32, -32}[g.rng.Intn(8)]
	default:
		return int32(g.rng.Intn(4096)) - 2048
	}
}

// loadConstant sets a register to an arbitrary 32-bit value with lui and addi.
func (g *generator) loadConstant(rd uint32, value uint32) {
	lo := int32(value<<20) >> 20
	hi := (value - uint32(lo)) >> 12
	g.emit("lui", (hi&0xfffff)<<12|rd<<7|0x37)
	g.emit("addi", iType(lo, rd, 0, rd, 0x13))
}

func (g *generator) interestingValue() uint32 {
	switch g.rng.Intn(4) {
	case 0:
		return []uint32{0, 1, 0xffffffff, 0x80000000, 0x7fffffff, 0x80, 0xff, 0x8000, 0xffff, 31, 32}[g.rng.Intn(11)]
	default:
		return g.rng.Uint32()
	}
}

var opNames = []string{"add", "sll", "slt", "sltu", "xor", "srl", "or", "and"}
var opImmNames = map[uint32]string{0: "addi", 2: "slti", 3: "sltiu", 4: "xori", 6: "ori", 7: "andi"}
var branchNames = map[uint32]string{0: "beq", 1: "bne", 4: "blt", 5: "bge", 6: "bltu", 7: "bgeu"}

// one emits one random instruction (or a short fixed sequence). remaining is how many instruction slots
// are left before the end of the body, which bounds how far a jump may go.
func (g *generator) one(remaining int) {
	if g.traps > 0 && g.rng.Float64() < g.traps {
		switch g.rng.Intn(4) {
		case 0:
			g.emit("trap_illegal", rType(0x01, g.src(), g.src(), uint32(g.rng.Intn(8)), g.dst(), 0x33)) // funct7 = 1 is the multiply extension, absent here
		case 1:
			g.emit("trap_misaligned_load", iType(int32(4*g.rng.Intn(100)+1+g.rng.Intn(3)), regBase, 2, g.dst(), 0x03))
		case 2:
			g.emit("trap_misaligned_store", sType(int32(4*g.rng.Intn(100)+1), g.src(), regBase, 1))
		default:
			g.emit("trap_illegal", 0xffffffff)
		}
		return
	}
	skip := func() int32 { // forward distance in bytes: 1..8 instructions, never past the padding
		distance := 1 + g.rng.Intn(min(8, max(1, remaining)))
		g.targets[len(g.words)+distance] = true
		return int32(4 * distance)
	}
	switch p := g.rng.Intn(100); {
	case p < 30: // register-register
		f3 := uint32(g.rng.Intn(8))
		name, f7 := opNames[f3], uint32(0)
		if (f3 == 0 || f3 == 5) && g.rng.Intn(2) == 0 {
			f7 = 0x20
			name = map[uint32]string{0: "sub", 5: "sra"}[f3]
		}
		g.emit(name, rType(f7, g.src(), g.src(), f3, g.dst(), 0x33))
	case p < 50: // register-immediate
		f3 := []uint32{0, 2, 3, 4, 6, 7}[g.rng.Intn(6)]
		g.emit(opImmNames[f3], iType(g.imm12(), g.src(), f3, g.dst(), 0x13))
	case p < 58: // shifts by a constant
		switch g.rng.Intn(3) {
		case 0:
			g.emit("slli", rType(0, uint32(g.rng.Intn(32)), g.src(), 1, g.dst(), 0x13))
		case 1:
			g.emit("srli", rType(0, uint32(g.rng.Intn(32)), g.src(), 5, g.dst(), 0x13))
		default:
			g.emit("srai", rType(0x20, uint32(g.rng.Intn(32)), g.src(), 5, g.dst(), 0x13))
		}
	case p < 62:
		g.emit("lui", uint32(g.rng.Intn(1<<20))<<12|g.dst()<<7|0x37)
	case p < 65:
		g.emit("auipc", uint32(g.rng.Intn(1<<20))<<12|g.dst()<<7|0x17)
	case p < 75: // loads through the base register, aligned for their size
		switch g.rng.Intn(5) {
		case 0:
			g.emit("lb", iType(int32(g.rng.Intn(4*DataWords)), regBase, 0, g.dst(), 0x03))
		case 1:
			g.emit("lbu", iType(int32(g.rng.Intn(4*DataWords)), regBase, 4, g.dst(), 0x03))
		case 2:
			g.emit("lh", iType(int32(2*g.rng.Intn(2*DataWords)), regBase, 1, g.dst(), 0x03))
		case 3:
			g.emit("lhu", iType(int32(2*g.rng.Intn(2*DataWords)), regBase, 5, g.dst(), 0x03))
		default:
			g.emit("lw", iType(int32(4*g.rng.Intn(DataWords)), regBase, 2, g.dst(), 0x03))
		}
	case p < 85: // stores
		switch g.rng.Intn(3) {
		case 0:
			g.emit("sb", sType(int32(g.rng.Intn(4*DataWords)), g.src(), regBase, 0))
		case 1:
			g.emit("sh", sType(int32(2*g.rng.Intn(2*DataWords)), g.src(), regBase, 1))
		default:
			g.emit("sw", sType(int32(4*g.rng.Intn(DataWords)), g.src(), regBase, 2))
		}
	case p < 95: // forward branches; sometimes compare a register with itself so that "equal" really happens
		f3 := []uint32{0, 1, 4, 5, 6, 7}[g.rng.Intn(6)]
		a, b := g.src(), g.src()
		if g.rng.Intn(4) == 0 {
			b = a
		}
		g.emit(branchNames[f3], bType(skip(), b, a, f3))
	case p < 98:
		g.emit("jal", jType(skip(), g.dst()))
	default: // jalr: take the address of this instruction, then jump relative to it
		// The pair must run as a unit. If an earlier branch lands on the jalr itself, it would jump through a
		// stale scratch register, possibly backward, and the program might never stop. So when the second
		// slot is somebody's target, emit something harmless instead.
		if g.targets[len(g.words)+1] {
			g.emit("addi", iType(g.imm12(), g.src(), 0, g.dst(), 0x13))
			return
		}
		distance := 1 + g.rng.Intn(min(8, max(1, remaining-1))) // instructions skipped after the jalr
		g.targets[len(g.words)+1+distance] = true
		g.emit("auipc", 0<<12|regScratch<<7|0x17)
		// the scratch register holds the address of the auipc; the jalr is 4 bytes after it. An odd offset
		// now and then: the processor must clear bit 0 of the target.
		g.emit("jalr", iType(int32(4+4*distance+g.rng.Intn(2)), regScratch, 0, g.dst(), 0x67))
	}
}

// Generate builds a program with about `length` random instructions.
func Generate(seed int64, length int, traps float64) Program {
	g := &generator{rng: rand.New(rand.NewSource(seed)), kinds: map[string]int{}, traps: traps, targets: map[int]bool{}}
	g.loadConstant(regBase, DataBase)
	for r := uint32(1); r < 30; r++ { // start from interesting register values, not zeros
		g.loadConstant(r, g.interestingValue())
	}
	for i := 0; i < 16; i++ { // and from some data in memory
		g.emit("sw", sType(int32(4*g.rng.Intn(DataWords)), uint32(1+g.rng.Intn(29)), regBase, 2))
	}
	end := len(g.words) + length
	for len(g.words) < end {
		g.one(end - len(g.words))
	}
	for i := 0; i < 12; i++ { // padding: every forward jump lands on an ecall at the latest
		g.emit("ecall", 0x00000073)
	}
	return Program{Words: g.words, Kinds: g.kinds}
}
