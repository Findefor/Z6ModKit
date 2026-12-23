/* Read-only extension to the row probe; single-threaded icount guests only.
 * Retain the last EG CPU store overlapping each word of the observed heaps.
 * Never dereference a guest pointer. No claims about DMA or other writers. */
#define qemu_plugin_install row_install
#include "nikon_row_sites.c"
#undef qemu_plugin_install

#define HEAP 0xc2c00000u
#define STAGE 0xc2300000u
#define SPAN 0x200000u
struct stamp {
    uint32_t seq, pc, addr;
    uint16_t width, cpu;
};
static struct stamp records[2][SPAN/4];
static uint32_t seq;

static struct stamp *cell(uint64_t a)
{
    if (a >= HEAP && a < HEAP+SPAN) {
        return &records[0][(a-HEAP)/4];
    }
    if (a >= STAGE && a < STAGE+SPAN) {
        return &records[1][(a-STAGE)/4];
    }
    return NULL;
}

static void record(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t a, void *pc)
{
    if (!cell(a)) {
        return;
    }
    unsigned n = 1u << qemu_plugin_mem_size_shift(info);
    ++seq;
    for (uint64_t w = a & ~UINT64_C(3); w < a+n; w += 4) {
        struct stamp *s = cell(w);
        if (s) {
            *s = (struct stamp){seq, (uintptr_t)pc, a, n, cpu};
        }
    }
}

static void stamp(uint32_t addr)
{
    struct stamp *s = cell(addr);
    if (s) {
        fprintf(stderr, "LS %u %x %u %u %x %x %u\n", seq, addr, s->seq, s->cpu,
                s->pc, s->addr, s->width);
    }
}

/* Sites in the master loaded at 10020000. Include list commit (not just
 * call), removal, owner assignment, release/clear, pack and publisher. */
enum site {
    TAIL, HEAD, DROP, POP, FREE, SHAPE, ALT, F94, FA8, REL94, CLR94, CLRA8,
    COPY, IND, PACK, MMIO, NEW, RET, ALLOC, PLANES, COUNT
};
static const uint32_t points[][COUNT] = {
    {0x1034bf9c,0x1034bf6a,0x1034c05c,0x1034c0b2,0x1034c23e,0x10308a2a,
     0x10308ce4,0x1026454e,0x102645b2,0x10266edc,0x10266ee0,0x10266f3e,
     0x102ce544,0x102bf7ce,0x102bf7a6,0x103bf8d4,0x102ce3f2,0x102ce40a,0x10118914,0x103098b6},
    {0x1034b078,0x1034b046,0x1034b138,0x1034b18e,0x1034b31a,0x103081f2,
     0x103084ac,0x10264412,0x10264476,0x10266da0,0x10266da4,0x10266e02,
     0x102ce190,0x102bf41a,0x102bf3f2,0x103beb38,0x102ce03e,0x102ce056,0x101188e0,0x1030907e}
};

static void inspect(unsigned cpu, void *data)
{
    enum site id = (uintptr_t)data;
    const uint32_t pool = delta ? 0xc235be00 : 0xc235ea40;
    uint32_t v[15];
    GByteArray *b = g_byte_array_new();
    for (int i = 0; i < 15; i++) {
        g_byte_array_set_size(b, 0);
        if (!regs[i] || qemu_plugin_read_register(regs[i], b) != 4) {
            fputs("LS error\n", stderr);
            g_byte_array_unref(b);
            return;
        }
        memcpy(&v[i], b->data, 4);
        v[i] = GUINT32_FROM_LE(v[i]);
    }
    g_byte_array_unref(b);
    uint32_t h = 0, obj = 0, watch = 0;
    switch (id) {
    case TAIL: case HEAD: h = v[5]; obj = v[6]; break;
    case DROP: h = v[4]; break;
    case POP: h = v[6]; obj = v[5]; break;
    case FREE: case ALT: obj = v[0]; break;
    case PLANES: case SHAPE: case ALLOC: obj = v[4]; break;
    case F94: case FA8: case REL94: case CLR94: case CLRA8: break;
    case NEW: case RET: h = v[5]; obj = v[0]; break;
    case COPY: watch = v[0]+0x2c; break;
    case IND:
        if (v[0] != 1) return;
        stamp(v[1]+4*v[4]);
        watch = v[5]+0x2c; break;
    case PACK:
        if (v[0] != 8 && v[0] != 1) return;
        watch = v[1]+0x68*(v[4]-1)+0x2c; break;
    case MMIO:
#ifdef LEDGER_BOOT
        if (v[0] != 8 && v[0] != 1) return;
        if (v[6] != 9 && !(v[6] == 1000 && v[7] == 1 && v[8] == 9)) return;
#else
        if (v[6] != 9 || (v[0] != 8 && v[0] != 1)) return;
#endif
        watch = v[4]+4*v[0]; break;
    default: return;
    }
    if (id <= POP || id == NEW || id == RET) {
        if (h < pool || h >= pool+0x380) return;
    } else if (obj && (obj < HEAP || obj >= HEAP+SPAN)) {
        return;
    }
    if (watch) stamp(watch);
    fprintf(stderr, "LE %u %u %u %x %x %x %x %x %x %x %x %x %x %x %x\n",
            seq, cpu, id, points[!!delta][id], v[0], v[1], v[2], v[3], v[4], v[5],
            v[6], v[7], v[8], v[13], v[14]);
}

static void track(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    translate(id, tb);
    for (size_t n = 0; n < qemu_plugin_tb_n_insns(tb); n++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, n);
        uint64_t pc = qemu_plugin_insn_vaddr(insn);
        if (pc < 0x10020000 || pc >= 0x12400000) continue;
        qemu_plugin_register_vcpu_mem_cb(insn, record, QEMU_PLUGIN_CB_NO_REGS,
                                       QEMU_PLUGIN_MEM_W, (void *)(uintptr_t)pc);
        for (size_t i = 0; i < COUNT; i++) {
            if (pc == points[!!delta][i]) {
                qemu_plugin_register_vcpu_insn_exec_cb(insn, inspect, QEMU_PLUGIN_CB_R_REGS,
                                                      (void *)(uintptr_t)i);
            }
        }
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                          int argc, char **argv)
{
    if (argc != 1 || row_install(id, info, argc, argv)) return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id, track);
    return 0;
}
