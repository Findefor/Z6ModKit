/* Optional read-only TCG checkpoints for native pool and descriptor events. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <glib.h>
#include <qemu/qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

enum event {
    IN_TAIL, IN_HEAD, TAIL, HEAD, DROP, POP, FREE, SHAPE, SHAPE_ALT, ASSIGN_W8, ASSIGN_W1,
};

static const uint32_t pcs[][11] = {
    {0x1034bf6e, 0x1034bf3a, 0x1034bf9c, 0x1034bf6a, 0x1034c05c, 0x1034c0b2,
     0x1034c23e, 0x10308a2a, 0x10308ce4, 0x1026454e, 0x102645b2},
    {0x1034b04a, 0x1034b016, 0x1034b078, 0x1034b046, 0x1034b138, 0x1034b18e,
     0x1034b31a, 0x103081f2, 0x103084ac, 0x10264412, 0x10264476},
};
static const char *names[] = {"in-tail", "in-head", "tail", "head", "drop", "pop",
                              "free", "shape", "shape-alt", "frame94", "framea8"};
static const char *reg_names[] = {"r0", "r1", "r4", "r5", "r6", "sp", "lr"};
static struct qemu_plugin_register *regs[G_N_ELEMENTS(reg_names)];
static size_t version;
static uint32_t pool;
static uint32_t watched[2];

static bool target(uint32_t address)
{
    return address && (address == watched[0] || address == watched[1]);
}

static bool in_pool(uint32_t header)
{
    return header >= pool+0x10 && header <= pool+0x150 && (header-pool)%0x20 == 0x10;
}

static void init(qemu_plugin_id_t id, unsigned int cpu)
{
    GArray *list = qemu_plugin_get_registers();
    for (size_t i = 0; i < list->len; i++) {
        qemu_plugin_reg_descriptor entry = g_array_index(list, qemu_plugin_reg_descriptor, i);
        for (size_t r = 0; r < G_N_ELEMENTS(regs); r++) {
            if (!strcmp(entry.name, reg_names[r])) {
                regs[r] = entry.handle;
            }
        }
    }
    g_array_free(list, TRUE);
}

static void observe(unsigned int cpu, void *data)
{
    enum event event = (uintptr_t)data;
    uint32_t v[G_N_ELEMENTS(regs)];
    GByteArray *bytes = g_byte_array_new();
    for (size_t r = 0; r < G_N_ELEMENTS(regs); r++) {
        g_byte_array_set_size(bytes, 0);
        if (!regs[r] || qemu_plugin_read_register(regs[r], bytes) != 4) {
            fputs("PB error register\n", stderr);
            g_byte_array_unref(bytes);
            return;
        }
        memcpy(&v[r], bytes->data, 4);
        v[r] = GUINT32_FROM_LE(v[r]);
    }
    g_byte_array_unref(bytes);
    uint32_t header = 0, object = 0, node = 0, value = 0;
    switch (event) {
    case IN_TAIL: case IN_HEAD:
        header = v[0]; object = v[1];
        break;
    case TAIL: case HEAD:
        header = v[3]; object = v[4]; node = v[2]; value = v[1];
        break;
    case DROP:
        header = v[2]; node = v[3]; value = v[0];
        break;
    case POP:
        header = v[4]; object = v[3]; node = v[2];
        break;
    case FREE:
        object = v[0];
        break;
    case SHAPE:
        object = v[2]; value = v[0];
        break;
    case SHAPE_ALT:
        object = v[0]; value = v[1];
        break;
    case ASSIGN_W8: case ASSIGN_W1:
        object = v[0]; value = v[2];
        break;
    }
    if (in_pool(header) || target(object)) {
        fprintf(stderr, "PB %u %s %08x %08x %08x %08x %08x %08x %08x\n", cpu, names[event],
                pcs[version][event], header, object, node, value, v[5], v[6]);
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    for (size_t n = 0; n < qemu_plugin_tb_n_insns(tb); n++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, n);
        uint64_t pc = qemu_plugin_insn_vaddr(insn);
        for (size_t i = 0; i < G_N_ELEMENTS(pcs[0]); i++) {
            if (pc == pcs[version][i]) {
                qemu_plugin_register_vcpu_insn_exec_cb(insn, observe, QEMU_PLUGIN_CB_R_REGS,
                                                       (void *)(uintptr_t)i);
                break;
            }
        }
    }
}

static bool address(const char *arg, uint32_t *out)
{
    char *end;
    uint64_t n = g_ascii_strtoull(arg, &end, 16);
    if (*end || n < 0xc0000000 || n > 0xfffffe00 || n%4) {
        return false;
    }
    *out = n;
    return true;
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                          int argc, char **argv)
{
    if (strcmp(info->target_name, "arm") || !info->system_emulation || argc != 3 ||
        strncmp(argv[1], "pool=", 5) || strncmp(argv[2], "objects=", 8)) {
        return -1;
    }
    if (!strcmp(argv[0], "build=C1.62")) {
        version = 1;
    } else if (strcmp(argv[0], "build=C1.70")) {
        return -1;
    }
    g_auto(GStrv) objects = g_strsplit(argv[2]+8, ":", 0);
    size_t count = g_strv_length(objects);
    if (!address(argv[1]+5, &pool) || !count || count > G_N_ELEMENTS(watched)) {
        return -1;
    }
    for (size_t i = 0; i < count; i++) {
        if (!address(objects[i], &watched[i]) || (i && watched[i] == watched[0])) {
            return -1;
        }
    }
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
