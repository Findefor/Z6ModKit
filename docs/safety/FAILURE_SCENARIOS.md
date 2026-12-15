# Failure and recovery scenarios

15 December 2026. Two different L1 tests: a **proposed host policy**
with synthetic bytes and a separate [stock writer experiment](../experiments/hardware-safety-recovery.md)
using the real EG masters. The host policy is not Nikon code. Neither
test simulates an electrical power loss or authorizes a camera experiment.

## Synthetic policy: reproducible state transitions

From the repository root with the usual Python environment:

```sh
"$py" scripts/check_safety_model.py
"$py" scripts/check_safety_model.py --json
"$py" -m unittest discover -s tests -p test_safety_model.py
```

[Model and scenarios](../../scripts/check_safety_model.py) ·
[Independent assertions](../../tests/test_safety_model.py).
No firmware inputs or version claims. `--json` emits the initial state,
expected and observed return, snapshots before and after **each** operation,
invariant checks, expected final fields, actual state and separate stale-reply
verdict. The console reports whether the predictions were reproduced; a
passing counterexample is **not** a passing safety property.

**Control.** Each case starts with a new in-memory medium containing the
same verified sentinel P and an idle local session (epoch 0, no pending
work, empty stage). Defaults: 4-byte budget, enabled, medium present.
A synthetic one-byte setting selects gain 2; stock gain is 1. Input
`02 03` and output bytes below are hex. Only STOP after successful
readback publishes. No earlier step may replace P. Rejection must not
change the observed session. `fault` clears the pending token and does
not admit another START until reinitialization. No wall-clock waits.

**Observed: 20/20 predictions reproduced, 94 transitions.** Rows describe
the state immediately before the distinguishing operation and final
outcome. `unchanged` means idle, P, no staged bytes; `fault/P` has an
empty stage unless specified. The two reinitialization controls share a
late peer block. The test descriptions are not failure probabilities.

| Scenario | Before / perturbation | Predicted | Observed after |
| --- | --- | --- | --- |
| `positive_commit` | Valid input, matching reply | Publish transformed bytes | idle, `04 06` |
| `incomplete_input` | Last two checksum bytes missing | INCOMPLETE | unchanged |
| `semantic_corruption_valid_crc` | Gain 9 with valid CRC | INVALID_DATA | unchanged |
| `schema_version_mismatch` | Schema 2 instead of 1, CRC valid | INCOMPATIBLE | unchanged |
| `checksum_mismatch` | One CRC bit inverted | CHECKSUM | unchanged |
| `missing_data_stock_fallback` | No experimental input | STOCK, commit unchanged input | idle, `02 03` |
| `disabled_feature_ignores_invalid_data` | Feature disabled, bad CRC | STOCK, no experimental effect | idle, `02 03` |
| `missing_media` | Medium absent at START | NO_MEDIA | unchanged; no medium created |
| `media_read_error` | Two bytes staged, readback fails | READ_ERROR | fault/P |
| `media_write_error_rolls_back_first_block` | Second staged write fails | WRITE_ERROR | fault/P |
| `staged_readback_corruption` | One staged bit changed after receipt | READBACK_MISMATCH | fault/P |
| `memory_limit_rolls_back_first_block` | 2 + 3 bytes against budget 4 | MEMORY_LIMIT | fault/P; no host OOM attempted |
| `memory_exact_limit` | 2 + 2 bytes | COMMITTED | idle, `04 06 02 04` |
| `interrupted_partial_operation` | Local halt with a pending reply | INTERRUPTED, no graceful cleanup | fault/P, orphan `04 06` remains staged |
| `worker_hang` | No completion; advance 2 then 1 | Pending until tick 3, WORKER_TIMEOUT | fault/P at 3 |
| `peer_timeout` | No peer reply; advance 4 then 1 | Pending until tick 5, IPC_TIMEOUT | fault/P at 5 |
| `reinitialize_after_ipc_stale_reply` | Timeout; keep epoch history, restart | Reject old (1,1); accept (2,1) | idle, fresh `0a`; stale rejection **PASS** |
| `lost_epoch_retained_peer` | Same timeout; replace local session only | Reuse (1,1), accept old block, reject new | idle, stale `04` published; stale rejection **FAIL** |
| `reinitialize_after_interruption` | Reinit after partial stage | Discard orphan, accept new take only | idle, `08`, no old bytes |
| `invalid_start_stop_order` | STOP idle, duplicate START, empty or waiting STOP, duplicate request/STOP | ORDER without mutation at each invalid step | one valid commit, idle, `04 06` |

**Refuted in this model:** a local epoch/sequence check alone prevents
an earlier reply from being accepted after *any* reset. With a retained
peer and a fresh local counter, the old reply matches. The readback
digest still passes: it checks what was accepted, not what was intended.
The independent tests also keep a write fault across reinitialization:
the next attempt fails again without publishing. Reinitialization is
not repair. An intentionally wrong expected commit is detected as FAIL.

**Limits:** synthetic schema (not camera firmware compatibility), bytes
and virtual deadlines, explicit message schedule, unbounded integer epoch
within one object, fixed output budget rather than a physical allocator,
and atomic in-memory publish by construction. The stale message is an
input assumption, not a measured retained mailbox. Compare with the
[separate prior firmware replay](../experiments/avc-stop-pending.md#avc-w8-port);
neither demonstrates an actual Z6 II reset. No process crash, durable
journal, power domain, concurrent writer or storage controller is modeled.

## Stock code: a different failure boundary

[Card, inputs and commands](../experiments/hardware-safety-recovery.md) ·
[Per-build results](../experiments/movie-short-write.json).
C1.70 then C1.62: PASS for a clean control and four deliberately short
host writes per build. All four faulted outputs **fail** complete-MOV
acceptance. Only two have fewer than 15 byte-exact samples. The other
two are identical media extents without a movie header. No bytes were
repaired or supplied from a good take to a failed one.

The schema test above is not a Nikon version check. Separately, supplying
the **opposite** stock master to the runner's real input gate rejected both
pairs as unsupported, before any guest execution. To repeat the negative
control with the [local master variables](../../README.md#replay-the-movie-path):

```sh
PYTHONPATH=scripts "$py" - "$master170" "$master162" <<'PYTHON'
import sys
from pathlib import Path
from check_movie_short_write import movie
for build, wrong in [('C1.70', sys.argv[2]), ('C1.62', sys.argv[1])]:
    try:
        movie.load_master(Path(wrong), build)
    except ValueError as exc:
        if str(exc) != f'{build}: unsupported master image':
            raise
        print('PASS: rejected mismatch', build)
    else:
        raise SystemExit('FAIL: wrong master accepted')
PYTHON
```

This checks input rejection only. It does not show that a camera's updater
would reject wrong data or recover if a write were interrupted.

**Next discriminator:** retain a delayed response while resetting one
participant versus both; compare a fresh request with no fresh reply
and an explicitly drained peer. Separately test independence of close,
persistence and readback. Do not equate any of these with service recovery.
