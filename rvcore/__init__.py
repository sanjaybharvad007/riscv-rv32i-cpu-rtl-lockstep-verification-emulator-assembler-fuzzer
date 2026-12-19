"""An RV32I processor described at register-transfer level, and the tools that check it against a reference model."""
__version__ = "1.0.0"

MEM_SIZE = 0x10000          # bytes; the same constant as in emulator/rvemu.c
CAUSES = {0: "ecall or ebreak", 1: "illegal instruction", 2: "misaligned load or store", 3: "misaligned jump target", 4: "access outside memory"}
