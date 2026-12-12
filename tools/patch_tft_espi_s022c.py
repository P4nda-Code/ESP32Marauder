#!/usr/bin/env python3
"""Patch TFT_eSPI V2.5.34's ESP32 parallel bus for the CYD S022C high GPIO bank.

The S022C data bus uses GPIO32 and GPIO33 for D7/D6. TFT_eSPI's stock
parallel lookup table and write macros use a single 32-bit GPIO mask, which
cannot represent those pins. This patch is deliberately target-gated and
leaves every other board's fast path unchanged.
"""
from pathlib import Path

root = Path("CustomTFT_eSPI")
header = root / "Processors" / "TFT_eSPI_ESP32.h"
source = root / "Processors" / "TFT_eSPI_ESP32.c"
class_header = root / "TFT_eSPI.h"

def replace_once(path, old, new):
    text = path.read_text()
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected exactly one patch anchor, found {count}: {old[:90]!r}")
    path.write_text(text.replace(old, new, 1))

replace_once(
    class_header,
    "uint32_t xset_mask[256]; // Makes Sprite rendering test 33% faster, for slower macro equivalent",
    "uint32_t xset_mask[256]; // Low GPIO bank lookup table\n"
    "#if defined(MARAUDER_CYD_S022C)\n"
    "           uint32_t xset_mask_high[256]; // GPIO32+ lookup table for S022C\n"
    "#endif"
)

old_init = """  #define PARALLEL_INIT_TFT_DATA_BUS               \\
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
new_init = """  #if defined(MARAUDER_CYD_S022C)                         \\
  #define PARALLEL_INIT_TFT_DATA_BUS                         \\
  for (int32_t c = 0; c < 256; c++) {                        \\
    xset_mask[c] = 0; xset_mask_high[c] = 0;                 \\
    if (c & 0x01) xset_mask[c] |= (1UL << 15);               \\
    if (c & 0x02) xset_mask[c] |= (1UL << 13);               \\
    if (c & 0x04) xset_mask[c] |= (1UL << 12);               \\
    if (c & 0x08) xset_mask[c] |= (1UL << 14);               \\
    if (c & 0x10) xset_mask[c] |= (1UL << 27);               \\
    if (c & 0x20) xset_mask[c] |= (1UL << 25);               \\
    if (c & 0x40) xset_mask_high[c] |= (1UL << 1);           \\
    if (c & 0x80) xset_mask_high[c] |= (1UL << 0);           \\
  }                                                          \\
  #else                                                      \\
""" + old_init + """  #endif
"""
replace_once(header, old_init, new_init)

old_masks = """  // Mask for the 8 data bits to set pin directions
  #define GPIO_DIR_MASK ((1 << TFT_D0) | (1 << TFT_D1) | (1 << TFT_D2) | (1 << TFT_D3) | (1 << TFT_D4) | (1 << TFT_D5) | (1 << TFT_D6) | (1 << TFT_D7))
"""
new_masks = """  // S022C has D6/D7 on GPIO33/GPIO32, so split the mask across GPIO banks.
  #if defined(MARAUDER_CYD_S022C)
    #define GPIO_DIR_MASK ((1UL<<15)|(1UL<<13)|(1UL<<12)|(1UL<<14)|(1UL<<27)|(1UL<<25))
    #define GPIO_OUT_CLR_MASK (GPIO_DIR_MASK | (1UL<<4))
    #define GPIO_OUT_CLR_MASK_HIGH 0x3UL
    #define TFT_WRITE_PARALLEL_BYTE(C) \\
      GPIO.out_w1tc = GPIO_OUT_CLR_MASK; \\
      GPIO.out1_w1tc.val = GPIO_OUT_CLR_MASK_HIGH; \\
      GPIO.out_w1ts = xset_mask[(uint8_t)(C)]; \\
      GPIO.out1_w1ts.val = xset_mask_high[(uint8_t)(C)]; \\
      WR_H
  #else
""" + old_masks + """  #endif
"""
replace_once(header, old_masks, new_masks)

# The S022C branch above defines its own two-bank clear masks. Keep the
# stock WR/data clear-mask calculation exclusive to other targets.
stock_clear = """  #if (TFT_WR >= 32)
    // Data bits and the write line are cleared sequentially
    #define GPIO_OUT_CLR_MASK (GPIO_DIR_MASK); WR_L
  #elif (TFT_WR >= 0)
    // Data bits and the write line are cleared to 0 in one step (1.25x faster)
    #define GPIO_OUT_CLR_MASK (GPIO_DIR_MASK | (1 << TFT_WR))
  #else
    #define GPIO_OUT_CLR_MASK
  #endif

"""
replace_once(header, stock_clear, "#if !defined(MARAUDER_CYD_S022C)\\n" + stock_clear + "#endif\\n\\n")

# Replace the byte/word macros with a two-bank-aware S022C path; retain stock
# macros byte-for-byte for every other TFT_eSPI target.
anchor = """  // Write 8 bits to TFT
  #define tft_Write_8(C)  GPIO.out_w1tc = GPIO_OUT_CLR_MASK; GPIO.out_w1ts = set_mask((uint8_t)(C)); WR_H
"""
replacement = """  // Write 8 bits to TFT
  #if defined(MARAUDER_CYD_S022C)
    #define tft_Write_8(C) TFT_WRITE_PARALLEL_BYTE(C)
  #else
    #define tft_Write_8(C)  GPIO.out_w1tc = GPIO_OUT_CLR_MASK; GPIO.out_w1ts = set_mask((uint8_t)(C)); WR_H
  #endif
"""
replace_once(header, anchor, replacement)

# The S022C uses ST7789 RGB565, so the common 16/32-bit paths must use the
# byte writer too. Wrap the stock definitions and provide equivalent writes.
stock_start = """  #if defined (SSD1963_DRIVER)

    // Write 18 bit color to TFT
"""
s022c_block = """  #if defined(MARAUDER_CYD_S022C)
    #define tft_Write_16(C) TFT_WRITE_PARALLEL_BYTE((uint16_t)(C) >> 8); TFT_WRITE_PARALLEL_BYTE((uint16_t)(C))
    #define tft_Write_16S(C) TFT_WRITE_PARALLEL_BYTE((uint16_t)(C)); TFT_WRITE_PARALLEL_BYTE((uint16_t)(C) >> 8)
    #define tft_Write_32(C) TFT_WRITE_PARALLEL_BYTE((uint32_t)(C) >> 24); TFT_WRITE_PARALLEL_BYTE((uint32_t)(C) >> 16); TFT_WRITE_PARALLEL_BYTE((uint32_t)(C) >> 8); TFT_WRITE_PARALLEL_BYTE((uint32_t)(C))
    #define tft_Write_32C(C,D) TFT_WRITE_PARALLEL_BYTE((uint16_t)(C) >> 8); TFT_WRITE_PARALLEL_BYTE((uint16_t)(C)); TFT_WRITE_PARALLEL_BYTE((uint16_t)(D) >> 8); TFT_WRITE_PARALLEL_BYTE((uint16_t)(D))
    #define tft_Write_32D(C) tft_Write_32C(C,C)
  #else
""" + stock_start
replace_once(header, stock_start, s022c_block)

# Close the S022C branch immediately before the parallel-bus read-pin section.
read_anchor = """   // Read pin
  #ifdef TFT_RD
"""
replace_once(header, read_anchor, """  #endif // MARAUDER_CYD_S022C write path

   // Read pin
  #ifdef TFT_RD
""")

# Read GPIO32/33 from GPIO.in1 rather than shifting a 32-bit value by 32+.
old_read = """  uint32_t reg;           // Read all GPIO pins 0-31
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
new_read = """  #if defined(MARAUDER_CYD_S022C)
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
  #else
""" + old_read + """  #endif
"""
replace_once(source, old_read, new_read)
print("Applied S022C GPIO32/33 parallel-bus patch.")
