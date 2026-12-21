/* Observational TCG checkpoints for the private Expeed row provenance replay. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <glib.h>
#include <qemu/qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static uint64_t delta;
static uint64_t watch_words[2];
static size_t watch_count;
static uint64_t allocator_store;
static struct qemu_plugin_register *regs[15];
static const char *names[] = {"r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7",
                              "r8", "r9", "r10", "r11", "r12", "sp", "lr"};
/* Job/publisher entry; packed and indirect sources; job 8 control. */
static const uint64_t sites[] = {
    0x102bf070, 0x102bf2cc, 0x102bf292, 0x102bf2bc, 0x102bf7a6,
    0x102bf7ce, 0x102bf7d0, 0x102bf882,
};

/* Separate per-build sites for payload copies, list pops and four-row gate. */
static const uint64_t builder[][13] = {
    {0x10264cfc, 0x10264d76, 0x10264e98, 0x10264ebe, 0x102ce544,
     0x102ce4a0, 0x1026a462, 0x1026a466, 0x1026a47a, 0x10264d30,
     0x102ce452, 0x102ce45a, 0x102ce466},
    {0x10264bc0, 0x10264c3a, 0x10264d5c, 0x10264d82, 0x102ce190,
     0x102ce0ec, 0x1026a326, 0x1026a32a, 0x1026a33e, 0x10264bf4,
     0x102ce09e, 0x102ce0a6, 0x102ce0b2},
};

static void init(qemu_plugin_id_t id, unsigned int cpu)
{
    GArray *list = qemu_plugin_get_registers();
    for (unsigned int i = 0; i < list->len; i++) {
        qemu_plugin_reg_descriptor entry = g_array_index(list, qemu_plugin_reg_descriptor, i);
        for (size_t r = 0; r < G_N_ELEMENTS(regs); r++) {
            if (!strcmp(entry.name, names[r])) {
                regs[r] = entry.handle;
            }
        }
    }
    g_array_free(list, TRUE);
}

static bool watch_overlaps(uint64_t addr, uint64_t size)
{
    for (size_t i = 0; i < watch_count; i++) {
        if (addr < watch_words[i] + 4 && watch_words[i] < addr + size) {
            return true;
        }
    }
    return false;
}

static void observe(unsigned int cpu, void *pc)
{
    GByteArray *bytes = g_byte_array_new();
    uint32_t values[G_N_ELEMENTS(regs)];
    for (size_t r = 0; r < G_N_ELEMENTS(regs); r++) {
        g_byte_array_set_size(bytes, 0);
        if (!regs[r] || qemu_plugin_read_register(regs[r], bytes) != 4) {
            fprintf(stderr, "RU error register %s\n", names[r]);
            g_byte_array_unref(bytes);
            return;
        }
        memcpy(&values[r], bytes->data, 4);
        values[r] = GUINT32_FROM_LE(values[r]);
    }
    if ((uintptr_t)pc == allocator_store && !watch_overlaps((uint64_t)values[4] + 4, 4)) {
        g_byte_array_unref(bytes);
        return;
    }
    fprintf(stderr, "RU %08" PRIxPTR " %08x %08x %08x %08x %08x %08x %08x %08x"
            " %08x %08x %08x %08x %08x %08x %08x\n", (uintptr_t)pc,
            values[0], values[1], values[2], values[3], values[4], values[5],
            values[6], values[7], values[8], values[9], values[10], values[11],
            values[12], values[13], values[14]);
    g_byte_array_unref(bytes);
}

static void watch_store(unsigned int cpu, qemu_plugin_meminfo_t info,
                        uint64_t addr, void *pc)
{
    const uint64_t size = 1u << qemu_plugin_mem_size_shift(info);
    if (watch_overlaps(addr, size)) {
        fprintf(stderr, "RW %u %08" PRIxPTR " %08" PRIx64 " %" PRIu64 "\n",
                cpu, (uintptr_t)pc, addr, size);
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    for (size_t n = 0; n < qemu_plugin_tb_n_insns(tb); n++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, n);
        uint64_t pc = qemu_plugin_insn_vaddr(insn);
        /* Optional costly diagnostic: the full EG CPU store stream, no DMA. */
        if (watch_count && pc >= 0x10020000 && pc < 0x12400000) {
            qemu_plugin_register_vcpu_mem_cb(insn, watch_store, QEMU_PLUGIN_CB_NO_REGS,
                                             QEMU_PLUGIN_MEM_W, (void *)(uintptr_t)pc);
        }
        bool match = watch_count && pc == allocator_store;
        for (size_t i = 0; i < G_N_ELEMENTS(sites); i++) {
            match |= pc == sites[i] - delta;
        }
        for (size_t i = 0; i < G_N_ELEMENTS(builder[0]); i++) {
            match |= pc == builder[delta != 0][i];
        }
        if (match) {
            qemu_plugin_register_vcpu_insn_exec_cb(insn, observe,
                                                   QEMU_PLUGIN_CB_R_REGS,
                                                   (void *)(uintptr_t)pc);
        }
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                          int argc, char **argv)
{
    if (strcmp(info->target_name, "arm") || !info->system_emulation || (argc != 1 && argc != 2)) {
        return -1;
    }
    if (!strcmp(argv[0], "build=C1.62")) {
        delta = 0x3b4;
        allocator_store = 0x101188e0;
    } else if (!strcmp(argv[0], "build=C1.70")) {
        allocator_store = 0x10118914;
    } else {
        return -1;
    }
    if (argc == 2) {
        if (strncmp(argv[1], "watch=", 6)) {
            return -1;
        }
        g_auto(GStrv) words = g_strsplit(argv[1] + 6, ":", 0);
        watch_count = g_strv_length(words);
        if (!watch_count || watch_count > G_N_ELEMENTS(watch_words)) {
            return -1;
        }
        for (size_t i = 0; i < watch_count; i++) {
            char *end;
            const uint64_t word = g_ascii_strtoull(words[i], &end, 16);
            if (*end || word < 0xc0000000 || word > 0xfffffffc || (word & 3) ||
                (i && word == watch_words[0])) {
                return -1;
            }
            watch_words[i] = word;
        }
    }
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
