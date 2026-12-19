// RV32I disassembler.
//
// The output is assembly that the Rust assembler in this repository accepts, with jump and branch targets
// written as absolute addresses. Assembling it again must give back exactly the input bytes; the test suite
// checks that on random programs. A word that is not a valid RV32I instruction becomes `.word 0x...`.

const OP = ["add", "sll", "slt", "sltu", "xor", "srl", "or", "and"];
const OP_IMM: Record<number, string> = { 0: "addi", 2: "slti", 3: "sltiu", 4: "xori", 6: "ori", 7: "andi" };
const BRANCH: Record<number, string> = { 0: "beq", 1: "bne", 4: "blt", 5: "bge", 6: "bltu", 7: "bgeu" };
const LOAD: Record<number, string> = { 0: "lb", 1: "lh", 2: "lw", 4: "lbu", 5: "lhu" };
const STORE: Record<number, string> = { 0: "sb", 1: "sh", 2: "sw" };

const signExtend = (value: number, bits: number): number => (value << (32 - bits)) >> (32 - bits);
const hex = (value: number): string => "0x" + (value >>> 0).toString(16);
const raw = (word: number): string => `.word ${hex(word)}`;

/** One instruction word at one address, as text. */
export function disassemble(word: number, address: number): string {
  word >>>= 0;
  const opcode = word & 0x7f;
  const rd = (word >>> 7) & 31;
  const funct3 = (word >>> 12) & 7;
  const rs1 = (word >>> 15) & 31;
  const rs2 = (word >>> 20) & 31;
  const funct7 = word >>> 25;
  const immI = signExtend(word >>> 20, 12);
  switch (opcode) {
    case 0x37:
      return `lui x${rd}, ${hex(word >>> 12)}`;
    case 0x17:
      return `auipc x${rd}, ${hex(word >>> 12)}`;
    case 0x6f: {
      const offset = signExtend(((word >>> 31) << 20) | (((word >>> 12) & 0xff) << 12) | (((word >>> 20) & 1) << 11) | (((word >>> 21) & 0x3ff) << 1), 21);
      const target = address + offset;
      return target >= 0 ? `jal x${rd}, ${target}` : raw(word);
    }
    case 0x67:
      return funct3 === 0 ? `jalr x${rd}, ${immI}(x${rs1})` : raw(word);
    case 0x63: {
      const name = BRANCH[funct3];
      const offset = signExtend(((word >>> 31) << 12) | (((word >>> 7) & 1) << 11) | (((word >>> 25) & 0x3f) << 5) | (((word >>> 8) & 0xf) << 1), 13);
      const target = address + offset;
      return name && target >= 0 ? `${name} x${rs1}, x${rs2}, ${target}` : raw(word);
    }
    case 0x03: {
      const name = LOAD[funct3];
      return name ? `${name} x${rd}, ${immI}(x${rs1})` : raw(word);
    }
    case 0x23: {
      const name = STORE[funct3];
      const imm = signExtend((funct7 << 5) | rd, 12);
      return name ? `${name} x${rs2}, ${imm}(x${rs1})` : raw(word);
    }
    case 0x13: {
      if (funct3 === 1) return funct7 === 0 ? `slli x${rd}, x${rs1}, ${rs2}` : raw(word);
      if (funct3 === 5) return funct7 === 0 ? `srli x${rd}, x${rs1}, ${rs2}` : funct7 === 0x20 ? `srai x${rd}, x${rs1}, ${rs2}` : raw(word);
      return `${OP_IMM[funct3]} x${rd}, x${rs1}, ${immI}`;
    }
    case 0x33: {
      if (funct7 === 0) return `${OP[funct3]} x${rd}, x${rs1}, x${rs2}`;
      if (funct7 === 0x20 && funct3 === 0) return `sub x${rd}, x${rs1}, x${rs2}`;
      if (funct7 === 0x20 && funct3 === 5) return `sra x${rd}, x${rs1}, x${rs2}`;
      return raw(word);
    }
    case 0x0f:
      return word === 0x0ff0000f ? "fence" : raw(word);
    case 0x73:
      return word === 0x00000073 ? "ecall" : word === 0x00100073 ? "ebreak" : raw(word);
    default:
      return raw(word);
  }
}

/** A flat little-endian binary as assembly, one line per word. A trailing 1 to 3 bytes are ignored. */
export function disassembleProgram(bytes: Uint8Array): string[] {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const lines: string[] = [];
  for (let address = 0; address + 4 <= bytes.byteLength; address += 4) lines.push(disassemble(view.getUint32(address, true), address));
  return lines;
}

/** The mnemonic of a word, or "illegal": what coverage reports group by. */
export function mnemonic(word: number): string {
  const text = disassemble(word, 0x40000000);
  return text.startsWith(".word") ? "illegal" : text.split(" ")[0]!;
}
