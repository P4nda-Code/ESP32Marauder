#!/usr/bin/env python3
"""Patch the pinned 2020 TFT_eSPI ESP32 parallel driver for CYD S022C.

The S022C data bus maps D0-D5 to GPIO15,13,12,14,27,25 and D6-D7
to GPIO33,32. The upstream driver assumes every data pin is in GPIO.out.
This patch adds a target-only second-bank lookup/write/read path.
"""
from pathlib import Path
import re

root = Path("CustomTFT_eSPI")
class_header = root / "TFT_eSPI.h"
parallel_header = root / "Processors" / "TFT_eSPI_ESP32.h"
parallel_source = root / "Processors" / "TFT_eSPI_ESP32.c"
tft_source = root / "TFT_eSPI.cpp"


def replace_once(path, old, new):
    text = path.read_text()
    count = text.count(old)
    if count != 1:
        raise SystemExit(
            f"{path}: expected exactly one patch anchor, found {count}: {old[:100]!r}"
        )
    path.write_text(text.replace(old, new, 1))

def replace_pattern_once(path, pattern, new, flags=re.MULTILINE | re.DOTALL):
    text = path.read_text()
    updated, count = re.subn(pattern, lambda _match: new, text, count=1, flags=flags)
    if count != 1:
        raise SystemExit(f"{path}: expected one regex patch anchor, found {count}: {pattern!r}")
    path.write_text(updated)


replace_once(
    class_header,
    "uint32_t xset_mask[256]; // Makes Sprite rendering test 33% faster, for slower macro equivalent",
    "uint32_t xset_mask[256]; // Low GPIO bank lookup table\n"
    "           uint32_t xset_mask_high[256]; // GPIO32+ lookup table\n"
)

old_init = """  #define CONSTRUCTOR_INIT_TFT_DATA_BUS            \\
  for (int32_t c = 0; c<256; c++)                  \\
  {                                                \\
    xset_mask[c] = 0;                              \\
    if ( c & 0x01 ) xset_mask[c] |= (1 << TFT_D0); \\
    if ( c & 0x02 ) xset_mask[c] |= (1 << TFT_D1); \\
    if ( c & 0x04 ) xset_mask[c] |= (1 << TFT_D2); \\
    if ( c & 0x08 ) xset_mask[c] |= (1 << TFT_D3); \\
    if ( c & 0x10 ) xset_mask[c] |= (1 << TFT_D4); \\
    if ( c & 0x20 ) xset_mask[c] |= (1 << TFT_D5); \\
    if ( c & 0x40 ) xset_mask[c] |= (1 << TFT_D6); \\
    if ( c & 0x80 ) xset_mask[c] |= (1 << TFT_D7); \\
  }                                                \\
"""
new_init = """  #define CONSTRUCTOR_INIT_TFT_DATA_BUS                         \\
  for (int32_t c = 0; c < 256; c++) {                            \\
    xset_mask[c] = 0; xset_mask_high[c] = 0;                     \\
    if (c & 0x01) xset_mask[c] |= (1UL << 15);                   \\
    if (c & 0x02) xset_mask[c] |= (1UL << 13);                   \\
    if (c & 0x04) xset_mask[c] |= (1UL << 12);                   \\
    if (c & 0x08) xset_mask[c] |= (1UL << 14);                   \\
    if (c & 0x10) xset_mask[c] |= (1UL << 27);                   \\
    if (c & 0x20) xset_mask[c] |= (1UL << 25);                   \\
    if (c & 0x40) xset_mask_high[c] |= (1UL << 1);               \\
    if (c & 0x80) xset_mask_high[c] |= (1UL << 0);               \\
  }                                                              \\
"""
replace_pattern_once(
    parallel_header,
    r"(?ms)^  #define CONSTRUCTOR_INIT_TFT_DATA_BUS.*?(?=^  // Mask for the 8 data bits)",
    new_init,
)

old_bus = """  // Mask for the 8 data bits to set pin directions
  #define dir_mask ((1 << TFT_D0) | (1 << TFT_D1) | (1 << TFT_D2) | (1 << TFT_D3) | (1 << TFT_D4) | (1 << TFT_D5) | (1 << TFT_D6) | (1 << TFT_D7))

  // Data bits and the write line are cleared to 0 in one step
  #define clr_mask (dir_mask | (1 << TFT_WR))

  // A lookup table is used to set the different bit patterns, this uses 1kByte RAM
  #define set_mask(C) xset_mask[C] // 63fps Sprite rendering test 33% faster, graphicstest only 1.8% faster than shifting in real time
"""
new_bus = """    // GPIO32/33 are in the ESP32's second GPIO register bank.
    #define dir_mask ((1UL<<15)|(1UL<<13)|(1UL<<12)|(1UL<<14)|(1UL<<27)|(1UL<<25))
    #define clr_mask (dir_mask | (1UL << TFT_WR))
    #define set_mask(C) xset_mask[C]
    #define S022C_WRITE_BYTE(C) \\
      GPIO.out_w1tc = clr_mask; \\
      GPIO.out1_w1tc.val = 0x3UL; \\
      GPIO.out_w1ts = xset_mask[(uint8_t)(C)]; \\
      GPIO.out1_w1ts.val = xset_mask_high[(uint8_t)(C)]; \\
      WR_H
"""
replace_pattern_once(
    parallel_header,
    r"(?ms)^[ \\t]*// Mask for the 8 data bits to set pin directions.*?(?=^[ \\t]*// Real-time shifting alternative)",
    new_bus,
)

old_writes = """  // Write 8 bits to TFT
  #define tft_Write_8(C)  GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t)(C)); WR_H

  // Write 16 bits to TFT
  #define tft_Write_16(C) GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t)((C) >> 8)); WR_H; \\
                          GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t)((C) >> 0)); WR_H

  // 16 bit write with swapped bytes
  #define tft_Write_16S(C) GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 0)); WR_H; \\
                           GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 8)); WR_H

  // Write 32 bits to TFT
  #define tft_Write_32(C) GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 24)); WR_H; \\
                          GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 16)); WR_H; \\
                          GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >>  8)); WR_H; \\
                          GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >>  0)); WR_H

  // Write two concatenated 16 bit values to TFT
  #define tft_Write_32C(C,D) GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 8)); WR_H; \\
                             GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 0)); WR_H; \\
                             GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((D) >> 8)); WR_H; \\
                             GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((D) >> 0)); WR_H

  // Write 16 bit value twice to TFT - used by drawPixel()
  #define tft_Write_32D(C) GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 8)); WR_H; \\
                           GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 0)); WR_H; \\
                           GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 8)); WR_H; \\
                           GPIO.out_w1tc = clr_mask; GPIO.out_w1ts = set_mask((uint8_t) ((C) >> 0)); WR_H
"""
new_writes = """    #define tft_Write_8(C) S022C_WRITE_BYTE(C)
    #define tft_Write_16(C) S022C_WRITE_BYTE((uint16_t)(C) >> 8); S022C_WRITE_BYTE(C)
    #define tft_Write_16S(C) S022C_WRITE_BYTE(C); S022C_WRITE_BYTE((uint16_t)(C) >> 8)
    #define tft_Write_32(C) S022C_WRITE_BYTE((uint32_t)(C) >> 24); S022C_WRITE_BYTE((uint32_t)(C) >> 16); S022C_WRITE_BYTE((uint32_t)(C) >> 8); S022C_WRITE_BYTE(C)
    #define tft_Write_32C(C,D) S022C_WRITE_BYTE((uint16_t)(C) >> 8); S022C_WRITE_BYTE(C); S022C_WRITE_BYTE((uint16_t)(D) >> 8); S022C_WRITE_BYTE(D)
    #define tft_Write_32D(C) tft_Write_32C(C,C)
"""
replace_once(parallel_header, old_writes, new_writes)

old_read = """  RD_L;
  uint32_t reg;           // Read all GPIO pins 0-31
  reg = gpio_input_get(); // Read three times to allow for bus access time
  reg = gpio_input_get();
  reg = gpio_input_get(); // Data should be stable now
  RD_H;

  // Check GPIO bits used and build value
  b  = (((reg>>TFT_D0)&1) << 0);
  b |= (((reg>>TFT_D1)&1) << 1);
  b |= (((reg>>TFT_D2)&1) << 2);
  b |= (((reg>>TFT_D3)&1) << 3);
  b |= (((reg>>TFT_D4)&1) << 4);
  b |= (((reg>>TFT_D5)&1) << 5);
  b |= (((reg>>TFT_D6)&1) << 6);
  b |= (((reg>>TFT_D7)&1) << 7);
"""
new_read = """  RD_L;
    uint32_t low = gpio_input_get();
    uint32_t high = GPIO.in1.val;
    low = gpio_input_get();
    high = GPIO.in1.val;
    low = gpio_input_get();
    high = GPIO.in1.val;
    RD_H;
    b  = (((low >> 15) & 1) << 0);
    b |= (((low >> 13) & 1) << 1);
    b |= (((low >> 12) & 1) << 2);
    b |= (((low >> 14) & 1) << 3);
    b |= (((low >> 27) & 1) << 4);
    b |= (((low >> 25) & 1) << 5);
    b |= (((high >> 1) & 1) << 6);
    b |= (((high >> 0) & 1) << 7);
"""
replace_once(parallel_source, old_read, new_read)

old_gpio = """  if(mode == INPUT) GPIO.enable_w1tc = ((uint32_t)1 << gpio);
  else GPIO.enable_w1ts = ((uint32_t)1 << gpio);

  ESP_REG(DR_REG_IO_MUX_BASE + esp32_gpioMux[gpio].reg) // Register lookup
    = ((uint32_t)2 << FUN_DRV_S)                        // Set drive strength 2
    | (FUN_IE)                                          // Input enable
    | ((uint32_t)2 << MCU_SEL_S);                       // Function select 2
  GPIO.pin[gpio].val = 1;                               // Set pin HIGH
"""
new_gpio = """  // The pinned 2020 driver references esp32_gpioMux, which is not
  // exported by the ESP32 2.0.11 core used for this firmware build.
  pinMode(gpio, mode);
"""
replace_once(parallel_source, old_gpio, new_gpio)


# TFT_eSPI_Button is used by Marauder's on-screen menu even when the board
# uses an I2C capacitive touch controller. This old fork incorrectly compiles
# Button.cpp only when TOUCH_CS (the separate resistive-touch SPI pin) exists.
# S022C uses CST816S over I2C and therefore has no TOUCH_CS, leaving every
# TFT_eSPI_Button method undefined at link time. Keep Touch.cpp conditional,
# but always compile the independent button implementation.
replace_pattern_once(
    tft_source,
    r'(?ms)^#ifdef TOUCH_CS\\s*\\n\\s*#include "Extensions/Touch.cpp"\\s*\\n\\s*#include "Extensions/Button.cpp"\\s*\\n#endif',
    '#ifdef TOUCH_CS\\n'
    '  #include "Extensions/Touch.cpp"\\n'
    '#endif\\n\\n'
    '// Button widgets are independent of resistive TOUCH_CS.\\n'
    '#include "Extensions/Button.cpp"',
)

print("Applied S022C high-GPIO-bank patch to the pinned TFT_eSPI driver.")
