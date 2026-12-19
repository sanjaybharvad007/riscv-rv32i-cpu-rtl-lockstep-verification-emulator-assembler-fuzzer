import { test } from "node:test";
import assert from "node:assert/strict";
import { disassemble, disassembleProgram, mnemonic } from "../src/disasm.ts";

test("the encodings used in the assembler's own tests", () => {
  assert.equal(disassemble(0x00500093, 0), "addi x1, x0, 5");
  assert.equal(disassemble(0xffd08113, 0), "addi x2, x1, -3");
  assert.equal(disassemble(0x002081b3, 0), "add x3, x1, x2");
  assert.equal(disassemble(0x402081b3, 0), "sub x3, x1, x2");
  assert.equal(disassemble(0x10202023, 0), "sw x2, 256(x0)");
  assert.equal(disassemble(0x10002183, 0), "lw x3, 256(x0)");
  assert.equal(disassemble(0x123452b7, 0), "lui x5, 0x12345");
  assert.equal(disassemble(0x4033d313, 0), "srai x6, x7, 3");
  assert.equal(disassemble(0x00000073, 0), "ecall");
  assert.equal(disassemble(0x00100073, 0), "ebreak");
});

test("branch and jump targets are absolute addresses", () => {
  assert.equal(disassemble(0x00218463, 0x10), "beq x3, x2, 24");
  assert.equal(disassemble(0xfe209ee3, 4), "bne x1, x2, 0"); // offset -4
  assert.equal(disassemble(0x008000ef, 0), "jal x1, 8");
  assert.equal(disassemble(0xffdff06f, 4), "jal x0, 0");
  assert.equal(disassemble(0x00008067, 0), "jalr x0, 0(x1)");
});

test("negative store offsets and unsigned loads", () => {
  assert.equal(disassemble(0xfe112e23, 0), "sw x1, -4(x2)");
  assert.equal(disassemble(0x00414083, 0), "lbu x1, 4(x2)");
  assert.equal(disassemble(0x00415083, 0), "lhu x1, 4(x2)");
});

test("words that are not RV32I come out as data", () => {
  for (const word of [0x00000000, 0xffffffff, 0x02208033 /* mul */, 0x00002063 /* branch funct3 2 */, 0x0200d093 /* srli with a stray bit */, 0x30200073 /* mret */]) {
    assert.equal(disassemble(word, 0), `.word 0x${word.toString(16)}`);
    assert.equal(mnemonic(word), "illegal");
  }
});

test("a jump to a negative address cannot be written, so it stays data", () => {
  assert.equal(disassemble(0xffdff06f, 0), ".word 0xffdff06f");
});

test("a program is one line per word, little-endian", () => {
  const bytes = new Uint8Array([0x93, 0x00, 0x50, 0x00, 0x73, 0x00, 0x00, 0x00, 0xaa]);
  assert.deepEqual(disassembleProgram(bytes), ["addi x1, x0, 5", "ecall"]);
});

test("mnemonics for coverage", () => {
  assert.equal(mnemonic(0x4033d313), "srai");
  assert.equal(mnemonic(0x00218463), "beq");
  assert.equal(mnemonic(0x0ff0000f), "fence");
});
