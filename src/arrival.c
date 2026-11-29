#include <stdint.h>

#define REG8(a)  (*(volatile uint8_t *)(a))
#define REG16(a) (*(volatile uint16_t *)(a))
#define REG32(a) (*(volatile uint32_t *)(a))

/* Factory arrival predicate and shutdown remain authoritative.
 * Addresses are specific to the pinned TZM-02 v1.3.0 image. */
__attribute__((section(".text.arrival"), used))
unsigned arrival(void)
{
    unsigned result = ((unsigned (*)(void))0x8a09u)();
    if (result != 1 || REG8(0x20000767u) != 1 || REG8(0x20000765u) != 1)
        return result;
    unsigned position = REG32(0x20000754u);
    if (!position || position > 10000u)
        return result;
    unsigned target = REG16(0x2000075cu);
    unsigned direction = REG8(0x20000764u);
    if ((direction == 1 && position >= target) ||
        (direction == 2 && position <= target))
        ((void (*)(void))0x8a95u)();
    return result;
}
