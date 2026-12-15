#!/usr/bin/env python3
"""Fit and evaluate a standalone RGB model derived from the MIPU tone developer."""

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
from types import ModuleType

import numpy as np


TONE_SCALE = 32768
MATRIX_SCALE = 1024
GAIN_SCALE = 4096
KNOT_CODES = np.r_[0, np.cumsum(np.repeat(2 ** np.arange(9), [8, 4, 4, 12, 8, 24, 16, 16, 112]))]
KNOTS = KNOT_CODES / TONE_SCALE
GAIN_GRID = np.arange(257) / 256
GAIN_ANCHORS = GAIN_GRID[::32]
VALIDATION_AXIS = (np.arange(16) + 1 / 3) / 16
YCC_Q9 = np.array([[109, 366, 37], [-59, -197, 256], [256, -233, -23]])
YCC = YCC_Q9 / 512
RGB = np.linalg.inv(YCC)
OFF_DIAGONAL = ~np.eye(3, dtype=bool)
NIKON_DOMAIN = "nikon-nlog-bt2020-code"
NIKON_CUBE_SHA256 = "e898acc5c7d00b145ff64d28ada99fec3aa9c3e321fc9cbfcc1dfdc83de356d5"
Z30_FITTER_SHA256 = "559b50f39cd4170f11ef27c3ba6d148087aca93acd37ce0f3360e504720c0489"
Z30_HS01_SHA256 = "0363bd0d64569c6651ebb33e4757aa1915488eb86a44ee15d275ce3a29563b64"


def nearest(value):
    return np.floor(value + 0.5).astype(np.int64)


def grid(axis):
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    return np.stack((r, g, b), axis=-1).reshape(-1, 3)


def neutral(axis):
    return np.repeat(axis[:, None], 3, axis=1)


def matrix_from_terms(terms):
    matrix = np.zeros((3, 3), dtype=terms.dtype)
    matrix[OFF_DIAGONAL] = terms
    scale = MATRIX_SCALE if np.issubdtype(terms.dtype, np.integer) else 1.0
    np.fill_diagonal(matrix, scale - matrix.sum(axis=1))
    return matrix


@dataclass(frozen=True)
class Model:
    matrix: np.ndarray
    tone: np.ndarray
    chroma: np.ndarray

    def quantize(self):
        return Model(
            matrix_from_terms(nearest(self.matrix[OFF_DIAGONAL] * MATRIX_SCALE)),
            nearest(self.tone * TONE_SCALE),
            nearest(self.chroma * GAIN_SCALE),
        )

    def ycc(self, samples, quantized=False):
        scale = MATRIX_SCALE if quantized else 1.0
        primaries = np.clip(samples @ (self.matrix / scale).T, 0, 1)
        if quantized:
            # The C developer truncates the lookup address and rounds the interpolated table word.
            index = (primaries * TONE_SCALE).astype(np.int64)
            toned = tone_at(index, KNOT_CODES, self.tone)
            toned = nearest(toned) / TONE_SCALE
        else:
            toned = tone_at(primaries, KNOTS, self.tone)
        ycc = toned @ YCC.T
        scale = GAIN_SCALE if quantized else 1.0
        ycc[:, 1:] *= np.interp(ycc[:, 0], GAIN_GRID, self.chroma / scale)[:, None]
        return ycc

    def forward(self, samples, quantized=False, byte_output=False):
        ycc = self.ycc(samples, quantized)
        if byte_output:
            levels = np.array([0, 128, 128])
            ycc = (nearest(np.clip(ycc * 255 + levels, 0, 255)) - levels) / 255
        return np.clip(ycc @ RGB.T, 0, 1)

    def host_tables(self):
        return {
            "matrix_q10": self.matrix.tolist(),
            "tone_input_codes": KNOT_CODES.tolist(),
            "tone_rgb_q15": self.tone.tolist(),
            "rgb_to_ycc_q9": YCC_Q9.tolist(),
            "y2x_weights_q8": [256, 0],
            "y2y_ab_q12": [[GAIN_SCALE] * len(GAIN_GRID)] * 2,
            "y2c_ab_q12": [self.chroma.tolist(), [GAIN_SCALE] * len(GAIN_GRID)],
        }


def tone_at(primaries, knots, tone):
    return np.column_stack([np.interp(channel, knots, row) for channel, row in zip(primaries.T, tone)])


def read_cube(path):
    payload = path.read_bytes()
    size = None
    rows = []
    fields = {}
    for raw in payload.decode("utf-8-sig").splitlines():
        parts = raw.split("#", 1)[0].split()
        if not parts or parts[0] == "TITLE":
            continue
        key, *values = parts
        if key in ("LUT_3D_SIZE", "DOMAIN_MIN", "DOMAIN_MAX"):
            if key in fields:
                raise ValueError(f"{path.name}: duplicate {key}")
            fields[key] = values
        elif len(parts) == 3:
            rows.append(tuple(map(float, parts)))
        else:
            raise ValueError(f"{path.name}: unsupported .cube row {raw!r}")
    if "LUT_3D_SIZE" in fields and len(fields["LUT_3D_SIZE"]) == 1:
        size = int(fields["LUT_3D_SIZE"][0])
    if size is None or not 2 <= size <= 65 or len(rows) != size ** 3:
        raise ValueError(f"{path.name}: expected a single complete 2–65 point 3D cube")
    if (list(map(float, fields.get("DOMAIN_MIN", ["0"] * 3))) != [0, 0, 0]
            or list(map(float, fields.get("DOMAIN_MAX", ["1"] * 3))) != [1, 1, 1]):
        raise ValueError(f"{path.name}: expected domain [0, 1]^3")
    cube = np.array(rows).reshape(size, size, size, 3)
    if not np.isfinite(cube).all():
        raise ValueError(f"{path.name}: non-finite RGB values")
    return cube, hashlib.sha256(payload).hexdigest()


def cube_at(cube, samples):
    size = len(cube)
    coord = samples * (size - 1)
    lower = np.minimum(coord.astype(np.int64), size - 2)
    fraction = coord - lower
    out = np.zeros_like(samples)
    for db, dg, dr in np.ndindex(2, 2, 2):
        delta = np.array([dr, dg, db])
        r, g, b = (lower + delta).T
        weight = np.prod(np.where(delta, fraction, 1 - fraction), axis=1)
        out += weight[:, None] * cube[b, g, r]
    return np.clip(out, 0, 1)


def tone_control(samples):
    codes = np.array([0, 256, 1024, 4096, 16384, 24576, 32768])
    values = np.array([0, 128, 640, 2752, 18000, 27904, 32768])
    tone = np.tile(np.interp(KNOT_CODES, codes, values) / TONE_SCALE, (3, 1))
    terms = np.array([2, -1, -1, 2, 1, -2]) / 32
    gains = np.interp(GAIN_GRID, GAIN_ANCHORS, [1, .95, .9, .92, .96, 1, 1, .95, .9])
    return Model(matrix_from_terms(terms), tone, gains).forward(samples)


def hue_control(samples):
    ycc = samples @ YCC.T
    cb, cr = ycc[:, 1:].T
    angle = 1.25 * np.sin(3 * np.arctan2(cr, cb))
    ycc[:, 1] = cb * np.cos(angle) - cr * np.sin(angle)
    ycc[:, 2] = cb * np.sin(angle) + cr * np.cos(angle)
    return np.clip(ycc @ RGB.T, 0, 1)


def hue_witness(target, predictor):
    samples = np.array([[VALIDATION_AXIS[r], VALIDATION_AXIS[13], VALIDATION_AXIS[1]] for r in (0, 4, 15)])
    reference = target(samples)
    prediction = predictor(samples)
    difference = reference[:, 0] - reference[:, 1]
    return {
        "input_rgb": samples.tolist(),
        "reference_r_minus_g": difference.tolist(),
        "predicted_r_minus_g": (prediction[:, 0] - prediction[:, 1]).tolist(),
        "shared_curve_lower_bound": float(np.min(np.abs(difference)) / 2),
    }


def fit(target, start_terms=None):
    terms = np.zeros(6) if start_terms is None else np.asarray(start_terms, dtype=float)
    if terms.shape != (6,) or not np.isfinite(terms).all() or np.max(np.abs(terms)) > 1:
        raise ValueError("matrix seed must contain six off-diagonals in [-1, 1]")
    if np.min(np.diag(matrix_from_terms(terms))) < 0.125:
        raise ValueError("matrix seed diagonal is below 0.125")
    samples = grid(np.linspace(0, 1, 17))
    desired = target(samples)
    tone = np.maximum.accumulate(target(neutral(KNOTS)).T, axis=1)
    unity = np.ones_like(GAIN_GRID)
    baseline = Model(np.eye(3), tone, unity)
    smoothing = np.diff(np.eye(len(GAIN_ANCHORS)), axis=0)
    penalty = 0.0001 * np.eye(len(GAIN_ANCHORS)) + 0.005 * smoothing.T @ smoothing

    def candidate(terms):
        matrix = matrix_from_terms(terms)
        ycc = tone_at(np.clip(samples @ matrix.T, 0, 1), KNOTS, tone) @ YCC.T
        luma = ycc[:, :1] * RGB[:, 0]
        chroma = ycc[:, 1:] @ RGB[:, 1:].T
        basis = np.maximum(1 - np.abs(ycc[:, :1] * 8 - np.arange(9)), 0)
        power = np.sum(chroma ** 2, axis=1)
        cross = np.sum(chroma * (desired - luma), axis=1)
        left = basis.T @ (basis * power[:, None]) + penalty
        right = basis.T @ cross + 0.0001
        anchors = np.clip(np.linalg.solve(left, right), 0, 2.5)
        gains = np.interp(GAIN_GRID, GAIN_ANCHORS, anchors)
        y = ycc[:, 0]
        pred = np.clip(luma + chroma * np.interp(y, GAIN_GRID, gains)[:, None], 0, 1)
        err = np.mean((pred - desired) ** 2)
        return err, Model(matrix, tone, gains)

    error, best = candidate(terms)
    if start_terms is None:
        baseline_error = np.mean((baseline.forward(samples) - desired) ** 2)
        if baseline_error < error:
            error, best = baseline_error, baseline
    for step in (0.25, 0.125, 0.0625, 0.03125, 0.015625, 0.0078125, 0.00390625, 0.001953125):
        for _ in range(3):
            improved = False
            for index in range(6):
                for delta in (step, -step):
                    proposal = terms.copy()
                    proposal[index] += delta
                    if np.max(np.abs(proposal)) > 1 or np.min(np.diag(matrix_from_terms(proposal))) < 0.125:
                        continue
                    score, model = candidate(proposal)
                    if score < error - 1e-12:
                        terms, error, best = proposal, score, model
                        improved = True
            if not improved:
                break
    return baseline, best


def z30_comparison(path, target):
    source = path.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    if digest not in (Z30_FITTER_SHA256, Z30_HS01_SHA256):
        raise ValueError("the supplied Z30 source does not match the reviewed SHA-256")
    module = ModuleType("pinned_z30_photo_lut")
    module.__file__ = str(path)
    exec(compile(source, str(path), "exec"), module.__dict__)
    lut = nearest(target(grid(np.linspace(0, 1, 65))) * 65535).astype(np.uint16).reshape(65, 65, 65, 3)
    compiled = module.compile_grid65_to_mipu(lut)
    parameters = module._mipu_params(compiled)
    tone = parameters[6:57].reshape(3, 17)
    cmatrix, gains = parameters[:6], parameters[57:62]

    def base(samples):
        return module._mipu_forward(samples ** 2.2, tone, cmatrix, gains)

    predictions = {"z30_photo": base}
    baseline_samples = grid(np.linspace(0, 1, 17))
    details = {
        "source_sha256": digest,
        "matrix_q10": compiled["cmat"],
        "grid_input_q16_vs_float": errors(lut[::4, ::4, ::4].reshape(-1, 3) / 65535,
                                          target(baseline_samples)),
    }
    if digest == Z30_HS01_SHA256:
        hs01 = module.compile_hs01(lut, compiled)
        identity = np.tile([256, 0, 0, 0], (32, 1))
        sectors = np.asarray(hs01["sectors"])

        def overlay(samples, table):
            return module._mipu_forward_hsl(samples ** 2.2, tone, cmatrix, gains, table)

        if hs01["flags"]:
            shifted = np.roll(sectors, 5, axis=0)
            predictions.update(z30_hs01=lambda samples: overlay(samples, sectors),
                               z30_hs01_shifted=lambda samples: overlay(samples, shifted))
        checks = grid(VALIDATION_AXIS)
        packed = module.pack_hs01_block(hs01)
        if len(packed) != 264:
            raise ValueError("unexpected Z30 HS01 packet length")
        magic, flags, *words = struct.unpack("<4sI128h", packed)
        if hs01["flags"]:
            if magic != b"HS01" or flags != hs01["flags"] or words != sectors.ravel().tolist():
                raise ValueError("unexpected Z30 HS01 packet fields")
        elif any(packed):
            raise ValueError("the disabled Z30 HS01 packet must be zero-filled")
        details["hs01"] = {
            "enabled": bool(hs01["flags"]),
            "sectors_q8": hs01["sectors"],
            "packed_length": len(packed),
            "packed_sha256": hashlib.sha256(packed).hexdigest(),
            "identity_vs_base": errors(overlay(checks, identity), base(checks)),
        }
    return cmatrix, predictions, details


def errors(prediction, reference):
    delta = np.abs(prediction - reference)
    return {"mean": float(delta.mean()), "p95": float(np.quantile(delta, 0.95)), "max": float(delta.max())}


def metrics(prediction, reference, neutral_prediction, neutral_reference):
    actual_codes = nearest(prediction * 255)
    target_codes = nearest(reference * 255)
    report = errors(prediction, reference)
    report["neutral"] = errors(neutral_prediction, neutral_reference)
    report["neutral_spread_max"] = float(np.max(np.ptp(neutral_prediction, axis=1)))
    report["target_neutral_spread_max"] = float(np.max(np.ptp(neutral_reference, axis=1)))
    report["rgb_endpoints"] = {}
    for name, code in (("black", 0), ("white", 255)):
        actual = actual_codes == code
        target = target_codes == code
        report["rgb_endpoints"][name] = {
            "target": int(target.sum()), "prediction": int(actual.sum()),
            "extra": int(np.count_nonzero(actual & ~target)), "missed": int(np.count_nonzero(target & ~actual)),
        }
    return report


def worst_witnesses(samples, reference, predictions):
    witnesses = {}
    for name, predicted in predictions.items():
        delta = np.abs(predicted - reference)
        row, channel = np.unravel_index(np.argmax(delta), delta.shape)
        witnesses[name] = {
            "input_rgb": samples[row].tolist(),
            "reference_rgb": reference[row].tolist(),
            "channel": "RGB"[channel],
            "abs_error": float(delta[row, channel]),
            "predicted_rgb": {method: values[row].tolist() for method, values in predictions.items()},
        }
    return witnesses


def run_case(target, domain, z30_source=None):
    samples = grid(VALIDATION_AXIS)
    neutral_samples = neutral((np.arange(127) + 1 / 5) / 127)
    reference = target(samples)
    reference_neutral = target(neutral_samples)
    baseline, model = fit(target)
    quantized = model.quantize()
    predictions = {
        "tone_only": baseline.forward,
        "fit_float": model.forward,
        "fit_tables": lambda rgb: quantized.forward(rgb, quantized=True),
        "fit_ycc8": lambda rgb: quantized.forward(rgb, quantized=True, byte_output=True),
    }
    comparison = None
    if z30_source:
        seed, z30_predictions, comparison = z30_comparison(z30_source, target)
        _, seeded = fit(target, start_terms=seed)
        seeded_tables = seeded.quantize()
        predictions["fit_z30_matrix_seed"] = lambda rgb: seeded_tables.forward(rgb, quantized=True)
        fit_samples = grid(np.linspace(0, 1, 17))
        fit_reference = target(fit_samples)
        comparison["host_seed_control"] = {
            "identity_start_fit_mse": float(np.mean((model.forward(fit_samples) - fit_reference) ** 2)),
            "z30_matrix_start_fit_mse": float(np.mean((seeded.forward(fit_samples) - fit_reference) ** 2)),
            "matrix_q10": seeded_tables.matrix.tolist(),
        }
        predictions.update(z30_predictions)
    heldout = {name: predict(samples) for name, predict in predictions.items()}
    results = {name: metrics(values, reference, predictions[name](neutral_samples), reference_neutral)
               for name, values in heldout.items()}
    bytes_before_clamp = quantized.ycc(samples, quantized=True) * 255 + [0, 128, 128]
    quantization = {
        "tables_vs_float": errors(heldout["fit_tables"], heldout["fit_float"]),
        "ycc8_vs_tables": errors(heldout["fit_ycc8"], heldout["fit_tables"]),
        "ycc8_below_0": np.count_nonzero(bytes_before_clamp < 0, axis=0).tolist(),
        "ycc8_above_255": np.count_nonzero(bytes_before_clamp > 255, axis=0).tolist(),
    }
    report = {"input_domain": domain,
              "sample_counts": {"fit": 17 ** 3, "held_out": 16 ** 3, "neutral_held_out": 127},
              "metrics": results, "quantization": quantization, "host_tables": quantized.host_tables(),
              "worst_witnesses": worst_witnesses(samples, reference, heldout)}
    if comparison is not None:
        report["z30_comparison"] = comparison
    return report, predictions


def write_preview(path, target, predictions):
    neutral_strip = neutral(np.linspace(0, 1, 48))
    hues = np.array([[.9, .15, .16], [.84, .6, .13], [.50, .79, .16], [.15, .69, .28],
                     [.12, .73, .68], [.13, .52, .87], [.24, .24, .85], [.63, .21, .85]])
    color_strip = (hues[:, None, :] * np.linspace(.3, 1, 6)[None, :, None]).reshape(-1, 3)
    samples = np.vstack((neutral_strip, color_strip))
    methods = [target, predictions["fit_ycc8"]]
    if "z30_photo" in predictions:
        methods.append(predictions["z30_photo"])
    rows = [method(section) for section in np.split(samples, 2) for method in methods]
    picture = nearest(np.array(rows) * 255).astype(np.uint8).repeat(26, axis=0).repeat(16, axis=1)
    height, width, _ = picture.shape
    path.write_bytes(f"P6\n{width} {height}\n255\n".encode() + picture.tobytes())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--self-test", action="store_true", help="fit and check both synthetic controls")
    source.add_argument("--cube", type=Path, help="fit an RGB-code 3D .cube with declared input domain")
    parser.add_argument("--input-domain", choices=(NIKON_DOMAIN, "normalized-rgb-code"))
    parser.add_argument("--z30-source", type=Path, help="compare a reviewed Z30 host fitter; the HS01 pin also tests the overlay")
    parser.add_argument("--json", type=Path, help="write the host parameters and evaluation")
    parser.add_argument("--preview", type=Path, help="write the ramp and color swatches to a .ppm file")
    args = parser.parse_args(argv)
    if args.cube and not args.input_domain:
        parser.error("--cube requires --input-domain")
    if args.self_test and (args.input_domain or args.preview):
        parser.error("--input-domain and --preview require --cube")
    if args.preview and args.preview.suffix.lower() != ".ppm":
        parser.error("--preview requires a .ppm path")
    inputs = [path.resolve() for path in (args.cube, args.z30_source) if path]
    outputs = [path.resolve() for path in (args.json, args.preview) if path]
    file_alias = any(path.exists() and other.exists() and path.samefile(other)
                     for pos, path in enumerate(outputs)
                     for other in inputs + outputs[:pos])
    if file_alias or len(set(outputs)) != len(outputs) or any(output in inputs for output in outputs):
        parser.error("input and output paths must be distinct")
    report = {"format": "host-tone-model-v1", "cases": {}}
    passed = True
    try:
        if args.self_test:
            for name, target in (("tone", tone_control), ("hue", hue_control)):
                case, predictions = run_case(target, "synthetic-rgb-code", args.z30_source)
                report["cases"][name] = case
                if name == "hue":
                    case["witness"] = hue_witness(target, predictions["fit_tables"])
            witness = report["cases"]["hue"]["witness"]
            positive = report["cases"]["tone"]["metrics"]["fit_tables"]
            negative = report["cases"]["hue"]["metrics"]["fit_tables"]
            hue_tones = report["cases"]["hue"]["host_tables"]["tone_rgb_q15"]
            reference = witness["reference_r_minus_g"]
            predicted = witness["predicted_r_minus_g"]
            passed = (positive["mean"] < .003 and positive["max"] < .03
                      and negative["mean"] > .03 and negative["max"] > .15
                      and hue_tones[0] == hue_tones[1] == hue_tones[2]
                      and reference[0] < -.3 and reference[1] > .3 and reference[2] < -.3
                      and max(abs(actual - desired) for actual, desired in zip(predicted, reference)) >= .3)
            hue_case = report["cases"]["hue"]
            hs01 = hue_case.get("z30_comparison", {}).get("hs01")
            if hs01 is not None:
                hue_metrics = hue_case["metrics"]
                base = hue_metrics["z30_photo"]
                overlay = hue_metrics.get("z30_hs01")
                shifted = hue_metrics.get("z30_hs01_shifted")
                overlay_passed = (hs01["enabled"] and hs01["identity_vs_base"]["max"] < 1e-12
                                  and all(overlay[key] < min(base[key], shifted[key]) for key in ("mean", "max")))
                hs01["control_status"] = "PASS" if overlay_passed else "FAIL"
                passed = passed and overlay_passed
            report["control_status"] = "PASS" if passed else "FAIL"
        else:
            cube, digest = read_cube(args.cube)
            if digest == NIKON_CUBE_SHA256 and args.input_domain != NIKON_DOMAIN:
                raise ValueError(f"the Nikon reference cube requires --input-domain {NIKON_DOMAIN}")

            def target(samples):
                return cube_at(cube, samples)

            report["source_sha256"] = digest
            report["cases"]["cube"], predictions = run_case(target, args.input_domain, args.z30_source)
            if args.preview:
                write_preview(args.preview, target, predictions)
        if args.z30_source:
            report["z30_source_sha256"] = next(iter(report["cases"].values()))["z30_comparison"]["source_sha256"]
        if args.json:
            args.json.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    except (OSError, ValueError, UnicodeError) as exc:
        parser.error(str(exc))
    for name, case in report["cases"].items():
        for method, result in case["metrics"].items():
            print(f"{name:6s} {method:11s} RGB mean {result['mean']:.6f} max {result['max']:.6f}"
                  f"  neutral max {result['neutral']['max']:.6f}")
        hs01 = case.get("z30_comparison", {}).get("hs01")
        if hs01 is not None and not hs01["enabled"]:
            print(f"{name:6s} z30_hs01    not enabled by the upstream compiler")
    if args.self_test:
        print(f"{report['control_status']} synthetic controls")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
