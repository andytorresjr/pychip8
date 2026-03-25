# pychip8 — Build Your Own CHIP-8 Emulator

![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=flat&logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
![Tests](https://img.shields.io/badge/tests-20%2F20-brightgreen)
![Build Your Own X](https://img.shields.io/badge/Build%20Your%20Own-CHIP--8%20Emulator-blue)

A complete CHIP-8 virtual machine emulator implementing all 35 opcodes — fetch/decode/execute loop, 64×32 XOR sprite display, two timers, 16-key hex keypad, and a built-in disassembler.

## Specifications

| Component | Detail |
|-----------|--------|
| Memory | 4 KB (0x000–0xFFF) |
| Registers | 16 × 8-bit (V0–VF) + I (16-bit) |
| Stack | 16-level call stack |
| Display | 64×32 monochrome, XOR pixel drawing |
| Timers | Delay timer + Sound timer (60 Hz) |
| Keypad | 16-key hex (0–9, A–F) |
| Opcodes | All 35 original CHIP-8 instructions |

## Quick Start

```bash
python3 chip8.py              # runs built-in demo ROM
python3 chip8.py rom.ch8      # load external ROM
python3 chip8.py --disasm rom.ch8  # disassemble ROM
```

```
Disassembly:
0200: 6000   LD   V0, #00
0202: 6100   LD   V1, #00
0204: A210   LD   I, #210
0206: D015   DRW  V0, V1, 5
...
```

## Opcode Categories

- **Flow**: `JP`, `CALL`, `RET`, `SE`, `SNE`, `SKP`, `SKNP`
- **Arithmetic**: `ADD`, `SUB`, `SUBN`, `AND`, `OR`, `XOR`, `SHR`, `SHL`
- **Memory**: `LD` (registers ↔ memory, I register, BCD, sprite addr)
- **Display**: `CLS`, `DRW` (XOR sprite blit with VF collision flag)
- **Random**: `RND Vx, byte` (AND with random byte)

## What I Learned

- How an emulator's fetch/decode/execute loop maps to real hardware cycles
- CHIP-8 opcode encoding: 4-bit nibble groups encode instruction type + register operands
- XOR sprite drawing: why CHIP-8 uses XOR (toggles pixels, sets VF on collision for erasing)
- How BCD (Binary Coded Decimal) decomposition works for the `LD B, Vx` instruction

---

> Built as part of the [Build Your Own X](https://github.com/codecrafters-io/build-your-own-x) curriculum.
