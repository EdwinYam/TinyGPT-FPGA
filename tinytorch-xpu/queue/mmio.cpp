// Native-width device accesses and ordering at the AXI boundary on ARM Linux.
#include <stdint.h>
extern "C" void mmio_write(volatile uint32_t* p, uint32_t value) {
    __sync_synchronize();
    *p=value;
    __sync_synchronize();
}
extern "C" uint32_t mmio_read(volatile uint32_t* p) {
    __sync_synchronize();
    uint32_t v=*p;
    __sync_synchronize();
    return v;
}
