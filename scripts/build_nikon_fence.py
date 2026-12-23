"""Build a read-only extension of the existing ledger for two stock masters."""
from pathlib import Path
import subprocess

# Instructions observed on entry, runtime addresses at 0x10020000.
# Name, C1.70, C1.62. The names also identify the probe in the raw log.
SITES = (
    ('irq', 0x103bf56a, 0x103be7ce),
    ('ack', 0x103bf570, 0x103be7d4),
    ('acked', 0x103bf576, 0x103be7da),
    ('dispatch', 0x103bf5a6, 0x103be80a),
    ('bridge', 0x103b75dc, 0x103b6880),
    ('listen', 0x10263d4c, 0x10263c10),
    ('count_add', 0x10263dde, 0x10263ca2),
    ('wake', 0x10263de2, 0x10263ca6),
    ('unit', 0x10263f80, 0x10263e44),
    ('compare', 0x1026a340, 0x1026a204),
    ('skip_wait', 0x1026a346, 0x1026a20a),
    ('wait', 0x1026a3a0, 0x1026a264),
    ('resume', 0x1026a3a4, 0x1026a268),
    ('clear', 0x1026a3b4, 0x1026a278),
    ('count_sub', 0x1026a3c2, 0x1026a286),
    ('gate', 0x1026a458, 0x1026a31c),
    ('request', 0x1026a462, 0x1026a326),
    ('empty', 0x10264d18, 0x10264bdc),
    ('depth', 0x10264d22, 0x10264be6),
    ('copy', 0x102ce544, 0x102ce190),
    ('result', 0x1026a466, 0x1026a32a),
    ('publish', 0x1026a47a, 0x1026a33e),
    ('reset', 0x1026a480, 0x1026a344),
    ('companion', 0x10269edc, 0x10269da0),
    ('returned', 0x10269ee0, 0x10269da4),
    ('lane', 0x10245446, 0x1024530a),
    ('all_done', 0x10245476, 0x1024533a),
    ('tail', 0x102454aa, 0x1024536e),
    ('terminal', 0x103d32ee, 0x103d24be),
    ('member', 0x103d339e, 0x103d256e),
    ('notify', 0x103d3452, 0x103d2622),
    ('other', 0x1022d6e0, 0x1022d610),
    ('bit', 0x1022d70a, 0x1022d63a),
    ('left', 0x1022d70c, 0x1022d63c),
    ('find', 0x1022d73e, 0x1022d66e),
    ('remove', 0x1022d744, 0x1022d674),
    ('callback', 0x1022d76a, 0x1022d69a),
    ('decode', 0x1031df24, 0x1031d5b0),
    ('one', 0x1031e2f6, 0x1031d982),
    ('two', 0x1031e894, 0x1031df20),
    ('back1', 0x1031e2fa, 0x1031d986),
    ('back2', 0x1031e898, 0x1031df24),
    ('backlog1', 0x1031e326, 0x1031d9b2),
    ('backlog2', 0x1031e8ba, 0x1031df46),
    ('owner', 0x10326bd6, 0x10326262),
    ('before', 0x10326bea, 0x10326276),
    ('after', 0x10326bee, 0x1032627a),
    ('dispose', 0x10326bc4, 0x10326250),
    ('destructor', 0x10266e5e, 0x10266d22),
)
SOURCE = r"""
static void fence(unsigned cpu, void *arg)
{
    uint32_t v[15];
    GByteArray *b = g_byte_array_new();
    for (unsigned i = 0; i < G_N_ELEMENTS(v); ++i) {
        g_byte_array_set_size(b, 0);
        if (!regs[i] || qemu_plugin_read_register(regs[i], b) != 4) {
            fputs("FC error\n", stderr);
            g_byte_array_unref(b);
            return;
        }
        memcpy(&v[i], b->data, 4);
        v[i] = GUINT32_FROM_LE(v[i]);
    }
    g_byte_array_unref(b);
    fprintf(stderr, "FC %u %s %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x\n",
            cpu, (const char *)arg, v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7],
            v[8], v[9], v[10], v[11], v[12], v[13], v[14]);
}
"""
REGISTER = """
        static const struct { const char *name; uint32_t pc[2]; } proof[] = {
%s
        };
        for (size_t j = 0; j < G_N_ELEMENTS(proof); ++j) {
            if (pc == proof[j].pc[!!delta]) {
                qemu_plugin_register_vcpu_insn_exec_cb(insn, fence, QEMU_PLUGIN_CB_R_REGS,
                                                      (void *)proof[j].name);
            }
        }
"""


def source():
    code = Path(__file__).with_name('nikon_ledger.c').read_text()
    table = '\n'.join('            {"%s", {0x%x, 0x%x}},' % site for site in SITES)
    for mark, prefix in [('static void track', SOURCE),
                         ('        for (size_t i = 0; i < COUNT; i++)', REGISTER % table)]:
        if code.count(mark) != 1:
            raise ValueError('different ledger source')
        code = code.replace(mark, prefix + mark)
    return code


if __name__ == '__main__':
    out = Path('/out')
    src = out/'fence.c'
    src.write_text(source())
    flags = subprocess.check_output(['pkg-config', '--cflags', '--libs', 'glib-2.0'], text=True).split()
    subprocess.run(['cc', '-Wall', '-Werror', '-fPIC', '-shared', '-O2', '-I/tools',
                    '-I/opt/qemu-9.1.0/include', str(src), '-o', str(out/'fence.so'), *flags], check=True)
