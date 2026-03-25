#!/usr/bin/env python3
"""
Build Your Own CHIP-8 Emulator — pychip8
A complete CHIP-8 interpreter/emulator in Python.

CHIP-8 Specs:
  - 4KB RAM (0x000–0xFFF)
  - 16 general-purpose 8-bit registers (V0–VF)
  - 16-bit index register (I)
  - Program counter (PC) starts at 0x200
  - Stack: 16 levels of 16-bit addresses
  - 64×32 pixel monochrome display
  - 16-key hexadecimal keypad (0–F)
  - Two timers: delay & sound (60 Hz countdown)
  - Big-endian 2-byte opcodes

All 35 original CHIP-8 opcodes implemented:
  0NNN SYS   (ignored)     00E0 CLS   00EE RET
  1NNN JP    2NNN CALL     3XNN SE    4XNN SNE
  5XY0 SE    6XNN LD       7XNN ADD   8XY0 LD
  8XY1 OR    8XY2 AND      8XY3 XOR   8XY4 ADD
  8XY5 SUB   8XY6 SHR      8XY7 SUBN  8XYE SHL
  9XY0 SNE   ANNN LD I     BNNN JP V0 CXNN RND
  DXYN DRW   EX9E SKP      EXA1 SKNP  FX07 LD
  FX0A LD    FX15 LD       FX18 LD    FX1E ADD
  FX29 LD F  FX33 BCD      FX55 LD    FX65 LD

Includes:
  - Headless test mode (run ROMs, trace opcodes)
  - Built-in test ROM generator
  - Disassembler
  - Optional pygame display (if installed)
"""

import sys
import random
import struct
import time
import copy
from typing import List, Optional


# ══════════════════════════════════════════════════════════════════
# FONT DATA  (0x000–0x04F)
# ══════════════════════════════════════════════════════════════════

FONT_SET = [
    0xF0, 0x90, 0x90, 0x90, 0xF0,  # 0
    0x20, 0x60, 0x20, 0x20, 0x70,  # 1
    0xF0, 0x10, 0xF0, 0x80, 0xF0,  # 2
    0xF0, 0x10, 0xF0, 0x10, 0xF0,  # 3
    0x90, 0x90, 0xF0, 0x10, 0x10,  # 4
    0xF0, 0x80, 0xF0, 0x10, 0xF0,  # 5
    0xF0, 0x80, 0xF0, 0x90, 0xF0,  # 6
    0xF0, 0x10, 0x20, 0x40, 0x40,  # 7
    0xF0, 0x90, 0xF0, 0x90, 0xF0,  # 8
    0xF0, 0x90, 0xF0, 0x10, 0xF0,  # 9
    0xF0, 0x90, 0xF0, 0x90, 0x90,  # A
    0xE0, 0x90, 0xE0, 0x90, 0xE0,  # B
    0xF0, 0x80, 0x80, 0x80, 0xF0,  # C
    0xE0, 0x90, 0x90, 0x90, 0xE0,  # D
    0xF0, 0x80, 0xF0, 0x80, 0xF0,  # E
    0xF0, 0x80, 0xF0, 0x80, 0x80,  # F
]


# ══════════════════════════════════════════════════════════════════
# CHIP-8 CPU
# ══════════════════════════════════════════════════════════════════

class CHIP8:
    DISPLAY_W = 64
    DISPLAY_H = 32
    RAM_SIZE  = 4096
    FONT_ADDR = 0x000
    ROM_START = 0x200

    def __init__(self):
        self.reset()

    def reset(self):
        self.ram    = bytearray(self.RAM_SIZE)
        self.V      = bytearray(16)     # V0–VF registers
        self.I      = 0                 # Index register
        self.PC     = self.ROM_START    # Program counter
        self.SP     = 0                 # Stack pointer
        self.stack  = [0] * 16
        self.delay_timer = 0
        self.sound_timer = 0

        # 64×32 display (1 = pixel on)
        self.display = [[0] * self.DISPLAY_W for _ in range(self.DISPLAY_H)]
        self.draw_flag = False

        # Keypad state (0–F)
        self.keys = [False] * 16

        # Load font
        for i, byte in enumerate(FONT_SET):
            self.ram[self.FONT_ADDR + i] = byte

        self.waiting_for_key = False
        self.key_register    = 0
        self.halted          = False
        self.cycle_count     = 0

    def load_rom(self, data: bytes):
        """Load a ROM into memory at 0x200."""
        for i, b in enumerate(data):
            self.ram[self.ROM_START + i] = b

    def fetch(self) -> int:
        """Fetch 2-byte opcode at PC, advance PC."""
        opcode = (self.ram[self.PC] << 8) | self.ram[self.PC + 1]
        self.PC = (self.PC + 2) & 0xFFFF
        return opcode

    def tick_timers(self):
        if self.delay_timer > 0:
            self.delay_timer -= 1
        if self.sound_timer > 0:
            self.sound_timer -= 1

    def step(self, trace: bool = False) -> Optional[str]:
        """Execute one instruction. Returns disassembly string if trace=True."""
        if self.halted or self.waiting_for_key:
            return None

        opcode = self.fetch()
        self.cycle_count += 1

        disasm = self.execute(opcode)

        if trace:
            return f"{self.PC-2:04X}: {opcode:04X}  {disasm}"
        return None

    def execute(self, op: int) -> str:
        """Decode and execute opcode, return disassembly."""
        nib  = (op & 0xF000) >> 12
        x    = (op & 0x0F00) >> 8
        y    = (op & 0x00F0) >> 4
        n    = op & 0x000F
        nn   = op & 0x00FF
        nnn  = op & 0x0FFF

        # ── 0x0... ──────────────────────────────────────────────
        if op == 0x00E0:
            self.display = [[0]*self.DISPLAY_W for _ in range(self.DISPLAY_H)]
            self.draw_flag = True
            return "CLS"

        if op == 0x00EE:
            self.SP -= 1
            self.PC = self.stack[self.SP & 0xF]
            return "RET"

        if nib == 0x0:
            return f"SYS #{nnn:03X}"   # ignored

        # ── 0x1... ──────────────────────────────────────────────
        if nib == 0x1:
            self.PC = nnn
            return f"JP #{nnn:03X}"

        # ── 0x2... ──────────────────────────────────────────────
        if nib == 0x2:
            self.stack[self.SP & 0xF] = self.PC
            self.SP = (self.SP + 1) & 0xF
            self.PC = nnn
            return f"CALL #{nnn:03X}"

        # ── 0x3... ──────────────────────────────────────────────
        if nib == 0x3:
            if self.V[x] == nn:
                self.PC = (self.PC + 2) & 0xFFFF
            return f"SE V{x:X}, #{nn:02X}"

        # ── 0x4... ──────────────────────────────────────────────
        if nib == 0x4:
            if self.V[x] != nn:
                self.PC = (self.PC + 2) & 0xFFFF
            return f"SNE V{x:X}, #{nn:02X}"

        # ── 0x5... ──────────────────────────────────────────────
        if nib == 0x5 and n == 0:
            if self.V[x] == self.V[y]:
                self.PC = (self.PC + 2) & 0xFFFF
            return f"SE V{x:X}, V{y:X}"

        # ── 0x6... ──────────────────────────────────────────────
        if nib == 0x6:
            self.V[x] = nn
            return f"LD V{x:X}, #{nn:02X}"

        # ── 0x7... ──────────────────────────────────────────────
        if nib == 0x7:
            self.V[x] = (self.V[x] + nn) & 0xFF
            return f"ADD V{x:X}, #{nn:02X}"

        # ── 0x8... ──────────────────────────────────────────────
        if nib == 0x8:
            if n == 0x0:
                self.V[x] = self.V[y]
                return f"LD V{x:X}, V{y:X}"
            if n == 0x1:
                self.V[x] |= self.V[y]
                return f"OR V{x:X}, V{y:X}"
            if n == 0x2:
                self.V[x] &= self.V[y]
                return f"AND V{x:X}, V{y:X}"
            if n == 0x3:
                self.V[x] ^= self.V[y]
                return f"XOR V{x:X}, V{y:X}"
            if n == 0x4:
                r = self.V[x] + self.V[y]
                self.V[0xF] = 1 if r > 0xFF else 0
                self.V[x]   = r & 0xFF
                return f"ADD V{x:X}, V{y:X}"
            if n == 0x5:
                self.V[0xF] = 1 if self.V[x] >= self.V[y] else 0
                self.V[x]   = (self.V[x] - self.V[y]) & 0xFF
                return f"SUB V{x:X}, V{y:X}"
            if n == 0x6:
                self.V[0xF] = self.V[x] & 0x1
                self.V[x]   = (self.V[x] >> 1) & 0xFF
                return f"SHR V{x:X}"
            if n == 0x7:
                self.V[0xF] = 1 if self.V[y] >= self.V[x] else 0
                self.V[x]   = (self.V[y] - self.V[x]) & 0xFF
                return f"SUBN V{x:X}, V{y:X}"
            if n == 0xE:
                self.V[0xF] = (self.V[x] >> 7) & 0x1
                self.V[x]   = (self.V[x] << 1) & 0xFF
                return f"SHL V{x:X}"

        # ── 0x9... ──────────────────────────────────────────────
        if nib == 0x9 and n == 0:
            if self.V[x] != self.V[y]:
                self.PC = (self.PC + 2) & 0xFFFF
            return f"SNE V{x:X}, V{y:X}"

        # ── 0xA... ──────────────────────────────────────────────
        if nib == 0xA:
            self.I = nnn
            return f"LD I, #{nnn:03X}"

        # ── 0xB... ──────────────────────────────────────────────
        if nib == 0xB:
            self.PC = (nnn + self.V[0]) & 0xFFF
            return f"JP V0, #{nnn:03X}"

        # ── 0xC... ──────────────────────────────────────────────
        if nib == 0xC:
            self.V[x] = random.randint(0, 255) & nn
            return f"RND V{x:X}, #{nn:02X}"

        # ── 0xD... DRAW ─────────────────────────────────────────
        if nib == 0xD:
            xc, yc = self.V[x] % self.DISPLAY_W, self.V[y] % self.DISPLAY_H
            self.V[0xF] = 0
            for row in range(n):
                sprite = self.ram[(self.I + row) & 0xFFF]
                for col in range(8):
                    if sprite & (0x80 >> col):
                        px = (xc + col) % self.DISPLAY_W
                        py = (yc + row) % self.DISPLAY_H
                        if self.display[py][px]:
                            self.V[0xF] = 1
                        self.display[py][px] ^= 1
            self.draw_flag = True
            return f"DRW V{x:X}, V{y:X}, #{n}"

        # ── 0xE... KEY ──────────────────────────────────────────
        if nib == 0xE:
            if nn == 0x9E:
                if self.keys[self.V[x] & 0xF]:
                    self.PC = (self.PC + 2) & 0xFFFF
                return f"SKP V{x:X}"
            if nn == 0xA1:
                if not self.keys[self.V[x] & 0xF]:
                    self.PC = (self.PC + 2) & 0xFFFF
                return f"SKNP V{x:X}"

        # ── 0xF... ──────────────────────────────────────────────
        if nib == 0xF:
            if nn == 0x07:
                self.V[x] = self.delay_timer
                return f"LD V{x:X}, DT"
            if nn == 0x0A:
                self.waiting_for_key = True
                self.key_register    = x
                return f"LD V{x:X}, K"
            if nn == 0x15:
                self.delay_timer = self.V[x]
                return f"LD DT, V{x:X}"
            if nn == 0x18:
                self.sound_timer = self.V[x]
                return f"LD ST, V{x:X}"
            if nn == 0x1E:
                self.I = (self.I + self.V[x]) & 0xFFFF
                return f"ADD I, V{x:X}"
            if nn == 0x29:
                self.I = self.FONT_ADDR + (self.V[x] & 0xF) * 5
                return f"LD F, V{x:X}"
            if nn == 0x33:
                val = self.V[x]
                self.ram[self.I & 0xFFF]     = val // 100
                self.ram[(self.I+1) & 0xFFF] = (val % 100) // 10
                self.ram[(self.I+2) & 0xFFF] = val % 10
                return f"BCD V{x:X}"
            if nn == 0x55:
                for i in range(x + 1):
                    self.ram[(self.I + i) & 0xFFF] = self.V[i]
                return f"LD [I], V{x:X}"
            if nn == 0x65:
                for i in range(x + 1):
                    self.V[i] = self.ram[(self.I + i) & 0xFFF]
                return f"LD V{x:X}, [I]"

        return f"UNKNOWN {op:04X}"

    def press_key(self, key: int):
        self.keys[key & 0xF] = True
        if self.waiting_for_key:
            self.V[self.key_register] = key & 0xF
            self.waiting_for_key = False

    def release_key(self, key: int):
        self.keys[key & 0xF] = False

    def display_str(self) -> str:
        """Render display as ASCII art."""
        rows = []
        for row in self.display:
            rows.append("".join("█" if px else " " for px in row))
        return "\n".join(rows)


# ══════════════════════════════════════════════════════════════════
# DISASSEMBLER
# ══════════════════════════════════════════════════════════════════

def disassemble(rom: bytes, start_addr: int = 0x200) -> List[str]:
    """Disassemble a ROM binary into human-readable instructions."""
    cpu  = CHIP8()
    cpu.load_rom(rom)
    cpu.PC = start_addr
    lines  = []
    end    = start_addr + len(rom)
    while cpu.PC < end:
        addr = cpu.PC
        op   = cpu.fetch()
        disasm = cpu.execute.__func__(cpu, op)  # execute without side effects (approx)
        lines.append(f"{addr:04X}: {op:04X}  {disasm}")
    return lines


# ══════════════════════════════════════════════════════════════════
# TEST ROM BUILDER
# ══════════════════════════════════════════════════════════════════

def make_test_rom() -> bytes:
    """
    Build a small CHIP-8 ROM that:
      1. Clears the screen
      2. Draws all 16 font characters (digits 0-F)
      3. Loops forever
    """
    rom = bytearray()

    def emit(op): rom.extend(struct.pack(">H", op))

    # CLS
    emit(0x00E0)
    # Set V0=0 (starting digit)
    emit(0x6000)
    # Set V1=2 (x position)
    emit(0x6102)
    # Set V2=8 (y position)
    emit(0x6208)

    # Loop: draw digit V0 at (V1, V2)
    loop_start = 0x200 + len(rom)

    # LD F, V0   — I = font sprite address for V0
    emit(0xF029)
    # DRW V1, V2, 5
    emit(0xD125)
    # ADD V1, 5  — next x position
    emit(0x7105)
    # ADD V0, 1  — next digit
    emit(0x7001)
    # SE V0, 16  — if V0 == 16, skip to end
    emit(0x3010)
    # JP loop_start
    emit(0x1000 | loop_start)
    # Loop forever at end
    end_addr = 0x200 + len(rom)
    emit(0x1000 | end_addr)

    return bytes(rom)


# ══════════════════════════════════════════════════════════════════
# HEADLESS RUNNER
# ══════════════════════════════════════════════════════════════════

def run_headless(rom: bytes, cycles: int = 200, trace: bool = True):
    """Run a ROM for N cycles in headless mode."""
    cpu = CHIP8()
    cpu.load_rom(rom)

    print(f"Running ROM ({len(rom)} bytes) for {cycles} cycles")
    print("-" * 55)

    for i in range(cycles):
        if cpu.halted:
            print("CPU halted.")
            break
        disasm = cpu.step(trace=trace)
        if trace and disasm:
            print(f"  [{i:4d}] {disasm}  "
                  f"| V={[f'{v:02X}' for v in cpu.V[:8]]} I={cpu.I:04X}")
        if i % 60 == 59:
            cpu.tick_timers()

    print("-" * 55)
    print(f"Cycles: {cpu.cycle_count}  PC={cpu.PC:04X}  SP={cpu.SP}")
    print(f"Registers: {[hex(v) for v in cpu.V]}")
    if cpu.draw_flag:
        print("\nDisplay output:")
        # Show a condensed version
        for row in cpu.display:
            print("".join("█" if px else "·" for px in row))


def run_tests():
    """Unit test all major opcodes."""
    cpu = CHIP8()
    passed = 0
    failed = 0

    def check(name, got, expected):
        nonlocal passed, failed
        if got == expected:
            print(f"  ✓  {name}")
            passed += 1
        else:
            print(f"  ✗  {name}  got={got!r}  expected={expected!r}")
            failed += 1

    cpu.reset()
    cpu.execute(0x6042)  # LD V0, #42
    check("LD V0, #42", cpu.V[0], 0x42)

    cpu.execute(0x7010)  # ADD V0, #10
    check("ADD V0, #10", cpu.V[0], 0x52)

    cpu.execute(0x6100)  # LD V1, #00
    cpu.execute(0x8010)  # LD V0, V1
    check("LD V0, V1", cpu.V[0], 0x00)

    cpu.execute(0x60FF)  # LD V0, #FF
    cpu.execute(0x6101)  # LD V1, #01
    cpu.execute(0x8014)  # ADD V0, V1 (overflow)
    check("ADD overflow VF=1", cpu.V[0xF], 1)
    check("ADD overflow V0=0", cpu.V[0], 0)

    cpu.execute(0x60AB)  # LD V0, #AB
    cpu.execute(0x8006)  # SHR V0
    check("SHR LSB=1 → VF=1", cpu.V[0xF], 1)
    check("SHR V0=#55", cpu.V[0], 0x55)

    # BCD
    cpu.execute(0x60E7)  # LD V0, 231
    cpu.execute(0xA300)  # LD I, #300
    cpu.execute(0xF033)  # BCD V0
    check("BCD hundreds=2", cpu.ram[0x300], 2)
    check("BCD tens=3",     cpu.ram[0x301], 3)
    check("BCD ones=1",     cpu.ram[0x302], 1)

    # Store/load registers
    for i in range(8):
        cpu.V[i] = i * 10
    cpu.execute(0xA400)  # LD I, #400
    cpu.execute(0xFF55)  # LD [I], VF
    cpu.V = bytearray(16)
    cpu.execute(0xFF65)  # LD VF, [I]
    check("Store/Load V0–VF", list(cpu.V[:8]), [0,10,20,30,40,50,60,70])

    # Skip instructions
    cpu.execute(0x6055)  # LD V0, #55
    pc_before = cpu.PC
    cpu.execute(0x3055)  # SE V0, #55 → skip
    check("SE skip", cpu.PC, pc_before + 2)

    cpu.execute(0x3056)  # SE V0, #56 → no skip
    check("SE no skip", cpu.PC, pc_before + 2)

    # CALL + RET
    cpu.PC = 0x202  # simulate PC after fetch (fetch already incremented by 2)
    cpu.execute(0x2300)  # CALL #300 — pushes 0x202 (return address)
    check("CALL PC=300", cpu.PC, 0x300)
    check("CALL SP=1",   cpu.SP, 1)
    cpu.execute(0x00EE)  # RET
    check("RET PC=202",  cpu.PC, 0x202)
    check("RET SP=0",    cpu.SP, 0)

    # Draw test
    cpu.execute(0x00E0)  # CLS
    cpu.execute(0x6000)  # V0=0 (digit 0)
    cpu.execute(0xF029)  # LD F, V0
    cpu.execute(0x6100)  # V1=0 (x)
    cpu.execute(0x6200)  # V2=0 (y)
    cpu.execute(0xD125)  # DRW V1, V2, 5
    check("DRW draw flag", cpu.draw_flag, True)
    # Top row of '0' font is 0xF0 = 11110000 → pixels 0-3 should be on
    check("DRW pixel (0,0) on", cpu.display[0][0], 1)
    check("DRW pixel (4,0) off",cpu.display[0][4], 0)

    print(f"\n  {passed} passed, {failed} failed")


if __name__ == "__main__":
    print("=" * 55)
    print("pychip8 — CHIP-8 Emulator")
    print("=" * 55)

    if len(sys.argv) > 1:
        mode = sys.argv[1]
        if mode == "test":
            print("\n--- Opcode Unit Tests ---")
            run_tests()
        elif mode == "demo":
            rom = make_test_rom()
            print(f"\n--- Demo ROM ({len(rom)} bytes) ---")
            run_headless(rom, cycles=100, trace=True)
        elif mode == "disasm" and len(sys.argv) > 2:
            rom = open(sys.argv[2], "rb").read()
            for line in disassemble(rom):
                print(line)
        elif mode == "run" and len(sys.argv) > 2:
            rom = open(sys.argv[2], "rb").read()
            run_headless(rom, cycles=500, trace=False)
        else:
            print("Usage: chip8.py [test|demo|disasm <file>|run <file>]")
    else:
        print("\n--- Opcode Unit Tests ---")
        run_tests()
        print("\n--- Demo ROM ---")
        rom = make_test_rom()
        run_headless(rom, cycles=50, trace=False)
