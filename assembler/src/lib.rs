//! A two-pass assembler for the RV32I base instruction set.
//!
//! Pass one walks the source to learn the address of every label. Pass two encodes. Every pseudo-instruction
//! has a size that is known from its own text alone, so addresses never change between the passes.
//!
//! Syntax: one statement per line; `label:`; `#` starts a comment; registers `x0`..`x31` or ABI names;
//! numbers in decimal, hex (`0x`) or binary (`0b`), optionally negative; `offset(register)` for loads and
//! stores; `.word value, ...`, `.space bytes`, `.align bytes`. The program is linked at address 0.

use std::collections::HashMap;

#[derive(Debug, PartialEq)]
pub struct AsmError {
    pub line: usize,
    pub message: String,
}

impl std::fmt::Display for AsmError {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        write!(f, "line {}: {}", self.line, self.message)
    }
}

const ABI: [&str; 32] = ["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2", "s0", "s1", "a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "s2", "s3", "s4", "s5", "s6", "s7", "s8",
    "s9", "s10", "s11", "t3", "t4", "t5", "t6"];

pub fn register(name: &str) -> Option<u32> {
    if let Some(n) = name.strip_prefix('x') {
        if let Ok(v) = n.parse::<u32>() {
            if v < 32 && n == v.to_string() {
                return Some(v);
            }
        }
    }
    if name == "fp" {
        return Some(8);
    }
    ABI.iter().position(|a| *a == name).map(|i| i as u32)
}

pub fn number(text: &str) -> Option<i64> {
    let (negative, body) = match text.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, text),
    };
    let value = if let Some(hex) = body.strip_prefix("0x") {
        i64::from_str_radix(hex, 16).ok()?
    } else if let Some(bin) = body.strip_prefix("0b") {
        i64::from_str_radix(bin, 2).ok()?
    } else if !body.is_empty() && body.bytes().all(|b| b.is_ascii_digit()) {
        body.parse().ok()?
    } else {
        return None;
    };
    Some(if negative { -value } else { value })
}

fn r_type(funct7: u32, rs2: u32, rs1: u32, funct3: u32, rd: u32, opcode: u32) -> u32 {
    funct7 << 25 | rs2 << 20 | rs1 << 15 | funct3 << 12 | rd << 7 | opcode
}

fn i_type(imm: i64, rs1: u32, funct3: u32, rd: u32, opcode: u32) -> u32 {
    ((imm as u32) & 0xfff) << 20 | rs1 << 15 | funct3 << 12 | rd << 7 | opcode
}

fn s_type(imm: i64, rs2: u32, rs1: u32, funct3: u32) -> u32 {
    let imm = imm as u32;
    ((imm >> 5) & 0x7f) << 25 | rs2 << 20 | rs1 << 15 | funct3 << 12 | (imm & 0x1f) << 7 | 0x23
}

fn b_type(offset: i64, rs2: u32, rs1: u32, funct3: u32) -> u32 {
    let o = offset as u32;
    ((o >> 12) & 1) << 31 | ((o >> 5) & 0x3f) << 25 | rs2 << 20 | rs1 << 15 | funct3 << 12 | ((o >> 1) & 0xf) << 8 | ((o >> 11) & 1) << 7 | 0x63
}

fn j_type(offset: i64, rd: u32) -> u32 {
    let o = offset as u32;
    ((o >> 20) & 1) << 31 | ((o >> 1) & 0x3ff) << 21 | ((o >> 11) & 1) << 20 | ((o >> 12) & 0xff) << 12 | rd << 7 | 0x6f
}

/// Split a 32-bit value into the upper 20 bits for lui and a signed 12-bit remainder for addi.
/// The remainder is sign-extended by the processor, so when its top bit is set the upper part is rounded up.
pub fn split_hi_lo(value: u32) -> (u32, i64) {
    let lo = ((value & 0xfff) as i64) << 52 >> 52;
    let hi = (value.wrapping_sub(lo as u32)) >> 12;
    (hi, lo)
}

struct Line<'a> {
    number: usize,
    mnemonic: &'a str,
    operands: Vec<&'a str>,
}

/// How many bytes a statement occupies. Must agree with `encode`.
fn size_of(line: &Line, address: u32) -> Result<u32, String> {
    Ok(match line.mnemonic {
        ".word" => 4 * line.operands.len().max(1) as u32,
        ".space" => number(line.operands.first().copied().unwrap_or("")).filter(|n| *n >= 0 && *n <= 0x10000).ok_or(".space needs a size from 0 to 65536")? as u32,
        ".align" => {
            let n = number(line.operands.first().copied().unwrap_or("")).filter(|n| *n > 0 && (*n & (*n - 1)) == 0 && *n <= 4096).ok_or(".align needs a power of two up to 4096")? as u32;
            (n - address % n) % n
        }
        "la" => 8,
        "li" => {
            let value = number(line.operands.get(1).copied().unwrap_or("")).ok_or("li needs a number")?;
            if (-2048..=2047).contains(&value) { 4 } else { 8 }
        }
        _ => 4,
    })
}

fn encode(line: &Line, address: u32, labels: &HashMap<String, u32>, out: &mut Vec<u8>) -> Result<(), String> {
    let ops = &line.operands;
    let need = |n: usize| if ops.len() == n { Ok(()) } else { Err(format!("{} takes {} operand{}, found {}", line.mnemonic, n, if n == 1 { "" } else { "s" }, ops.len())) };
    let reg = |i: usize| register(ops[i]).ok_or(format!("unknown register '{}'", ops[i]));
    let value = |text: &str| -> Result<i64, String> { number(text).or_else(|| labels.get(text).map(|a| *a as i64)).ok_or(format!("'{}' is neither a number nor a known label", text)) };
    let imm12 = |text: &str| -> Result<i64, String> {
        let v = value(text)?;
        if (-2048..=2047).contains(&v) { Ok(v) } else { Err(format!("immediate {} does not fit in 12 signed bits", v)) }
    };
    let branch = |text: &str| -> Result<i64, String> {
        let offset = value(text)? - address as i64;
        if offset % 2 != 0 || !(-4096..=4094).contains(&offset) { Err(format!("branch target is {} bytes away; the range is -4096 to 4094 in steps of 2", offset)) } else { Ok(offset) }
    };
    let jump = |text: &str| -> Result<i64, String> {
        let offset = value(text)? - address as i64;
        if offset % 2 != 0 || !(-1048576..=1048574).contains(&offset) { Err(format!("jump target is {} bytes away, outside the range of jal", offset)) } else { Ok(offset) }
    };
    // "offset(register)" for loads, stores and jalr
    let memory = |text: &str| -> Result<(i64, u32), String> {
        let open = text.find('(').ok_or(format!("expected offset(register), found '{}'", text))?;
        if !text.ends_with(')') {
            return Err(format!("expected offset(register), found '{}'", text));
        }
        let offset = if open == 0 { 0 } else { imm12(&text[..open])? };
        let base = register(&text[open + 1..text.len() - 1]).ok_or(format!("unknown register in '{}'", text))?;
        Ok((offset, base))
    };
    let mut emit = |word: u32| out.extend_from_slice(&word.to_le_bytes());

    let op = |name: &str| -> Option<(u32, u32)> {
        Some(match name {
            "add" => (0, 0), "sub" => (0x20, 0), "sll" => (0, 1), "slt" => (0, 2), "sltu" => (0, 3), "xor" => (0, 4), "srl" => (0, 5), "sra" => (0x20, 5), "or" => (0, 6), "and" => (0, 7),
            _ => return None,
        })
    };
    let op_imm = |name: &str| -> Option<u32> { Some(match name { "addi" => 0, "slti" => 2, "sltiu" => 3, "xori" => 4, "ori" => 6, "andi" => 7, _ => return None }) };
    let branches = |name: &str| -> Option<(u32, bool)> {
        Some(match name {
            "beq" => (0, false), "bne" => (1, false), "blt" => (4, false), "bge" => (5, false), "bltu" => (6, false), "bgeu" => (7, false),
            "bgt" => (4, true), "ble" => (5, true), "bgtu" => (6, true), "bleu" => (7, true),          // the same comparison with the operands swapped
            _ => return None,
        })
    };
    let loads = |name: &str| -> Option<u32> { Some(match name { "lb" => 0, "lh" => 1, "lw" => 2, "lbu" => 4, "lhu" => 5, _ => return None }) };
    let stores = |name: &str| -> Option<u32> { Some(match name { "sb" => 0, "sh" => 1, "sw" => 2, _ => return None }) };

    let m = line.mnemonic;
    if let Some((funct7, funct3)) = op(m) {
        need(3)?;
        emit(r_type(funct7, reg(2)?, reg(1)?, funct3, reg(0)?, 0x33));
    } else if let Some(funct3) = op_imm(m) {
        need(3)?;
        emit(i_type(imm12(ops[2])?, reg(1)?, funct3, reg(0)?, 0x13));
    } else if m == "slli" || m == "srli" || m == "srai" {
        need(3)?;
        let shamt = value(ops[2])?;
        if !(0..=31).contains(&shamt) {
            return Err(format!("shift amount {} is outside 0..31", shamt));
        }
        let funct7 = if m == "srai" { 0x20 } else { 0 };
        emit(r_type(funct7, shamt as u32, reg(1)?, if m == "slli" { 1 } else { 5 }, reg(0)?, 0x13));
    } else if let Some((funct3, swap)) = branches(m) {
        need(3)?;
        let (a, b) = if swap { (reg(1)?, reg(0)?) } else { (reg(0)?, reg(1)?) };
        emit(b_type(branch(ops[2])?, b, a, funct3));
    } else if let Some(funct3) = loads(m) {
        need(2)?;
        let (offset, base) = memory(ops[1])?;
        emit(i_type(offset, base, funct3, reg(0)?, 0x03));
    } else if let Some(funct3) = stores(m) {
        need(2)?;
        let (offset, base) = memory(ops[1])?;
        emit(s_type(offset, reg(0)?, base, funct3));
    } else {
        match m {
            "lui" | "auipc" => {
                need(2)?;
                let v = value(ops[1])?;
                if !(0..=0xfffff).contains(&v) {
                    return Err(format!("{} takes a 20-bit value, found {}", m, v));
                }
                emit((v as u32) << 12 | reg(0)? << 7 | if m == "lui" { 0x37 } else { 0x17 });
            }
            "jal" => {
                let (rd, target) = match ops.len() { 1 => (1, ops[0]), 2 => (reg(0)?, ops[1]), _ => return Err("jal takes a target, or a register and a target".into()) };
                emit(j_type(jump(target)?, rd));
            }
            "jalr" => match ops.len() {
                1 => emit(i_type(0, reg(0)?, 0, 1, 0x67)),
                2 => {
                    let (offset, base) = memory(ops[1])?;
                    emit(i_type(offset, base, 0, reg(0)?, 0x67));
                }
                _ => return Err("jalr takes a register, or a register and offset(register)".into()),
            },
            "ecall" => { need(0)?; emit(0x0000_0073) }
            "ebreak" => { need(0)?; emit(0x0010_0073) }
            "fence" => { need(0)?; emit(0x0ff0_000f) }
            // ---- pseudo-instructions ----
            "nop" => { need(0)?; emit(i_type(0, 0, 0, 0, 0x13)) }
            "mv" => { need(2)?; emit(i_type(0, reg(1)?, 0, reg(0)?, 0x13)) }
            "not" => { need(2)?; emit(i_type(-1, reg(1)?, 4, reg(0)?, 0x13)) }
            "neg" => { need(2)?; emit(r_type(0x20, reg(1)?, 0, 0, reg(0)?, 0x33)) }
            "seqz" => { need(2)?; emit(i_type(1, reg(1)?, 3, reg(0)?, 0x13)) }
            "snez" => { need(2)?; emit(r_type(0, reg(1)?, 0, 3, reg(0)?, 0x33)) }
            "beqz" => { need(2)?; emit(b_type(branch(ops[1])?, 0, reg(0)?, 0)) }
            "bnez" => { need(2)?; emit(b_type(branch(ops[1])?, 0, reg(0)?, 1)) }
            "j" => { need(1)?; emit(j_type(jump(ops[0])?, 0)) }
            "jr" => { need(1)?; emit(i_type(0, reg(0)?, 0, 0, 0x67)) }
            "ret" => { need(0)?; emit(i_type(0, 1, 0, 0, 0x67)) }
            "call" => { need(1)?; emit(j_type(jump(ops[0])?, 1)) }
            "li" => {
                need(2)?;
                let v = number(ops[1]).ok_or("li needs a number")?;
                if !(-(1i64 << 31)..(1i64 << 32)).contains(&v) {
                    return Err(format!("{} does not fit in 32 bits", v));
                }
                let rd = reg(0)?;
                if (-2048..=2047).contains(&v) {
                    emit(i_type(v, 0, 0, rd, 0x13));
                } else {
                    let (hi, lo) = split_hi_lo(v as u32);
                    emit((hi & 0xfffff) << 12 | rd << 7 | 0x37);
                    emit(i_type(lo, rd, 0, rd, 0x13));
                }
            }
            "la" => {
                need(2)?;
                let rd = reg(0)?;
                let (hi, lo) = split_hi_lo(value(ops[1])? as u32);
                emit((hi & 0xfffff) << 12 | rd << 7 | 0x37);
                emit(i_type(lo, rd, 0, rd, 0x13));
            }
            ".word" => {
                if ops.is_empty() {
                    return Err(".word needs at least one value".into());
                }
                for o in ops {
                    let v = value(o)?;
                    if !(-(1i64 << 31)..(1i64 << 32)).contains(&v) {
                        return Err(format!("{} does not fit in 32 bits", v));
                    }
                    emit(v as u32);
                }
            }
            ".space" | ".align" => {
                let n = size_of(line, address)?;
                drop(emit);
                out.extend(std::iter::repeat(0u8).take(n as usize));
            }
            _ => return Err(format!("unknown instruction '{}'", m)),
        }
    }
    Ok(())
}

fn valid_label(name: &str) -> bool {
    let mut chars = name.chars();
    matches!(chars.next(), Some(c) if c.is_ascii_alphabetic() || c == '_' || c == '.') && chars.all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '.') && register(name).is_none()
}

/// Assemble a whole source text into a flat little-endian binary linked at address 0.
pub fn assemble(source: &str) -> Result<Vec<u8>, AsmError> {
    let mut lines: Vec<(Line, u32)> = Vec::new();
    let mut labels: HashMap<String, u32> = HashMap::new();
    let mut address = 0u32;
    for (index, raw) in source.lines().enumerate() {
        let number = index + 1;
        let fail = |message: String| AsmError { line: number, message };
        let mut text = raw.split('#').next().unwrap_or("").trim();
        while let Some(colon) = text.find(':') {
            let name = text[..colon].trim();
            if !valid_label(name) {
                return Err(fail(format!("'{}' is not a valid label name", name)));
            }
            if labels.insert(name.to_string(), address).is_some() {
                return Err(fail(format!("label '{}' is defined twice", name)));
            }
            text = text[colon + 1..].trim();
        }
        if text.is_empty() {
            continue;
        }
        let (mnemonic, rest) = match text.find(char::is_whitespace) {
            Some(space) => (&text[..space], text[space..].trim()),
            None => (text, ""),
        };
        let operands: Vec<&str> = if rest.is_empty() { Vec::new() } else { rest.split(',').map(str::trim).collect() };
        if operands.iter().any(|o| o.is_empty()) {
            return Err(fail("empty operand".into()));
        }
        let line = Line { number, mnemonic, operands };
        let size = size_of(&line, address).map_err(|m| fail(m.to_string()))?;
        lines.push((line, address));
        address = address.checked_add(size).filter(|a| *a <= 0x10000).ok_or_else(|| fail("the program does not fit in 64 KiB".into()))?;
    }
    let mut out = Vec::with_capacity(address as usize);
    for (line, address) in &lines {
        debug_assert_eq!(out.len() as u32, *address);
        encode(line, *address, &labels, &mut out).map_err(|message| AsmError { line: line.number, message })?;
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn words(source: &str) -> Vec<u32> {
        assemble(source).unwrap().chunks(4).map(|c| u32::from_le_bytes([c[0], c[1], c[2], c[3]])).collect()
    }

    fn error(source: &str) -> AsmError {
        assemble(source).unwrap_err()
    }

    #[test]
    fn encodings_from_the_specification() {
        // each of these was checked by hand against the instruction formats in the RISC-V manual
        assert_eq!(words("addi x1, x0, 5"), [0x00500093]);
        assert_eq!(words("addi x2, x1, -3"), [0xffd08113]);
        assert_eq!(words("add x3, x1, x2"), [0x002081b3]);
        assert_eq!(words("sub x3, x1, x2"), [0x402081b3]);
        assert_eq!(words("sw x2, 256(x0)"), [0x10202023]);
        assert_eq!(words("lw x3, 256(x0)"), [0x10002183]);
        assert_eq!(words("lui x5, 0x12345"), [0x123452b7]);
        assert_eq!(words("srai x6, x7, 3"), [0x4033d313]);
        assert_eq!(words("ecall\nebreak"), [0x00000073, 0x00100073]);
    }

    #[test]
    fn branches_and_jumps_use_label_distances() {
        assert_eq!(words("beq x3, x2, skip\naddi x4, x0, 1\nskip: ecall"), [0x00218463, 0x00100213, 0x00000073]);
        assert_eq!(words("loop: addi x1, x1, 1\nbne x1, x2, loop"), [0x00108093, 0xfe209ee3]);          // -4
        assert_eq!(words("jal x1, f\nnop\nf: ret"), [0x008000ef, 0x00000013, 0x00008067]);
        assert_eq!(words("j 0"), [0x0000006f]);
    }

    #[test]
    fn abi_register_names() {
        assert_eq!(words("add a0, sp, t6"), words("add x10, x2, x31"));
        assert_eq!(register("fp"), Some(8));
        assert_eq!(register("x32"), None);
        assert_eq!(register("x01"), None);
    }

    #[test]
    fn li_picks_one_or_two_instructions() {
        assert_eq!(words("li x1, 2047").len(), 1);
        assert_eq!(words("li x1, 2048").len(), 2);
        assert_eq!(words("li x1, 0x12345678"), [0x123450b7, 0x67808093]);
        // low part 0x800 is negative as a 12-bit number, so the upper part is one more than the naive split
        assert_eq!(words("li x1, 0x12345800"), [0x123460b7, 0x80008093]);
        assert_eq!(words("li x1, -1"), [0xfff00093]);
        assert_eq!(words("li x1, 0xffffffff"), [0x000000b7, 0xfff08093]);
    }

    #[test]
    fn split_always_recombines() {
        for value in [0u32, 1, 0x7ff, 0x800, 0xfff, 0x1000, 0x12345678, 0x7fffffff, 0x80000000, 0xfffff800, 0xffffffff] {
            let (hi, lo) = split_hi_lo(value);
            assert_eq!((hi << 12).wrapping_add(lo as u32), value, "{value:#x}");
            assert!((-2048..=2047).contains(&lo));
        }
    }

    #[test]
    fn swapped_branches_and_other_pseudo_instructions() {
        assert_eq!(words("bgt x1, x2, 0"), words("blt x2, x1, 0"));
        assert_eq!(words("bleu x1, x2, 0"), words("bgeu x2, x1, 0"));
        assert_eq!(words("mv x1, x2"), words("addi x1, x2, 0"));
        assert_eq!(words("not x1, x2"), words("xori x1, x2, -1"));
        assert_eq!(words("neg x1, x2"), words("sub x1, x0, x2"));
        assert_eq!(words("beqz x5, 0"), words("beq x5, x0, 0"));
        assert_eq!(words("nop"), [0x00000013]);
    }

    #[test]
    fn data_directives_and_la() {
        let bin = assemble("la x1, data\necall\n.align 16\ndata: .word 1, -1, 0xdeadbeef\n.space 3\nend:").unwrap();
        assert_eq!(bin.len(), 16 + 12 + 3);
        assert_eq!(&bin[16..28], &[1, 0, 0, 0, 0xff, 0xff, 0xff, 0xff, 0xef, 0xbe, 0xad, 0xde]);
        assert_eq!(words("la x1, data\nnop\nnop\ndata: .word 7")[..2], [0x000000b7, 0x01008093]);
    }

    #[test]
    fn comments_blank_lines_and_stacked_labels() {
        assert_eq!(words("# only a comment\n\n a: b:  addi x1, x0, 1   # trailing\n j a\n j b"), [0x00100093, 0xffdff06f, 0xff9ff06f]);
    }

    #[test]
    fn errors_name_the_line_and_the_problem() {
        assert_eq!(error("nop\nfrob x1").line, 2);
        assert!(error("frob x1").message.contains("unknown instruction"));
        assert!(error("addi x1, x0, 5000").message.contains("12 signed bits"));
        assert!(error("addi x1, x0").message.contains("takes 3 operands"));
        assert!(error("add x1, x2, q9").message.contains("unknown register"));
        assert!(error("beq x1, x2, nowhere").message.contains("neither a number nor a known label"));
        assert!(error("a: nop\na: nop").message.contains("defined twice"));
        assert!(error("slli x1, x1, 32").message.contains("0..31"));
        assert!(error("x1: nop").message.contains("not a valid label"));
        assert!(error("lw x1, 4[x2]").message.contains("offset(register)"));
        assert!(error("beq x0, x0, far\n.space 8000\nfar: nop").message.contains("range"));
        assert!(error(".space 70000").message.contains(".space"));
    }
}
