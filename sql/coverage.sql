-- Instruction coverage of a test campaign, computed in SQL (DuckDB) from retire traces.
-- Table trace(program VARCHAR, seq BIGINT, pc BIGINT, insn BIGINT, rd INTEGER, rd_value BIGINT, store_size INTEGER).
-- The instruction word is decoded here with bit operations; nothing is taken from the tools under test.

CREATE OR REPLACE VIEW decoded AS
SELECT *,
       insn & 127            AS opcode,
       (insn >> 12) & 7      AS funct3,
       (insn >> 25) & 127    AS funct7,
       lead(pc) OVER (PARTITION BY program ORDER BY seq) AS next_pc
FROM trace;

CREATE OR REPLACE VIEW named AS
SELECT *,
       CASE
         WHEN opcode = 55  THEN 'lui'
         WHEN opcode = 23  THEN 'auipc'
         WHEN opcode = 111 THEN 'jal'
         WHEN opcode = 103 THEN 'jalr'
         WHEN opcode = 99  THEN (['beq', 'bne', NULL, NULL, 'blt', 'bge', 'bltu', 'bgeu'])[funct3 + 1]
         WHEN opcode = 3   THEN (['lb', 'lh', 'lw', NULL, 'lbu', 'lhu'])[funct3 + 1]
         WHEN opcode = 35  THEN (['sb', 'sh', 'sw'])[funct3 + 1]
         WHEN opcode = 19 AND funct3 = 1 THEN 'slli'
         WHEN opcode = 19 AND funct3 = 5 THEN CASE WHEN funct7 = 32 THEN 'srai' ELSE 'srli' END
         WHEN opcode = 19  THEN (['addi', NULL, 'slti', 'sltiu', 'xori', NULL, 'ori', 'andi'])[funct3 + 1]
         WHEN opcode = 51 AND funct7 = 32 THEN CASE WHEN funct3 = 0 THEN 'sub' ELSE 'sra' END
         WHEN opcode = 51  THEN (['add', 'sll', 'slt', 'sltu', 'xor', 'srl', 'or', 'and'])[funct3 + 1]
         WHEN opcode = 15  THEN 'fence'
         ELSE 'other'
       END AS mnemonic
FROM decoded;

-- How often each instruction was executed, and for branches how often each direction was taken.
-- A branch that was never taken, or never not taken, has only been half tested.
CREATE OR REPLACE VIEW coverage AS
SELECT mnemonic,
       count(*) AS executed,
       count(*) FILTER (WHERE opcode = 99 AND next_pc <> pc + 4)  AS taken,
       count(*) FILTER (WHERE opcode = 99 AND next_pc = pc + 4)   AS not_taken,
       count(*) FILTER (WHERE opcode = 99 AND next_pc < pc)       AS taken_backward,
       count(DISTINCT rd) FILTER (WHERE rd <> 0)                  AS registers_written
FROM named
GROUP BY mnemonic;
