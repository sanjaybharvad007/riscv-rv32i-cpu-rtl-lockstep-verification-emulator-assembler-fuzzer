// node src/cli.ts program.bin          prints assembly, one line per word
import { readFileSync } from "node:fs";
import { disassembleProgram } from "./disasm.ts";

const path = process.argv[2];
if (!path) {
  process.stderr.write("usage: node src/cli.ts program.bin\n");
  process.exit(2);
}
process.stdout.write(disassembleProgram(new Uint8Array(readFileSync(path))).join("\n") + "\n");
