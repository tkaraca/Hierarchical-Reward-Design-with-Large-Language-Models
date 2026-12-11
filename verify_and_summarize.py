#!/usr/bin/env python3
"""Verify the paper data parts and summarize the frozen training records.

Python standard library only. Place this script, FILE_MANIFEST.csv and all ZIP
parts together. No ZIP extraction is required. This checks the supplied data;
it does not reproduce training, rerun policies, or recreate every paper figure.

Examples:
    python verify_and_summarize.py --verify-only
    python verify_and_summarize.py --output-dir my_verification
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import zipfile
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path, PurePosixPath


FROZEN_COUNTS = {
    "trial_005_DoorKey8x8": 2,
    "trial_007_UnlockPickup": 7,
    "trial_008_KeyCoridoor": 35,
    "trial_009_FourRooms": 23,
    "trial_010_MultyRoomsN6": 17,
    "trial_013_ObstructedMaze2Dlh": 50,
    "trial_014_FetchReachv1": 14,
    "trial_016_FetchPushv1": 74,
    "trial_019_FetchSlidev1": 45,
    "trial_020_FetchPickAndPlacev1": 36,
    "trial_021_FetchPickAndPlacev1_AACHER_A10C10": 40,
    "trial_022_FetchPickAndPlacev1_A10C10_HER": 37,
}
FINAL_SUCCESS_TRIALS = {
    "trial_019_FetchSlidev1", "trial_020_FetchPickAndPlacev1",
    "trial_021_FetchPickAndPlacev1_AACHER_A10C10",
    "trial_022_FetchPickAndPlacev1_A10C10_HER",
}
REQUIRED_MANIFEST_COLUMNS = {
    "logical_path", "archive_name", "zip_part", "bytes", "sha256",
    "source_sha256", "transform", "note",
}
TRAINING_RE = re.compile(r"(?:^|/)(trial_[^/]+)/metrics/episode_metrics_(\d{3})\.csv$")


def normalize_path(value):
    return str(value).replace("\\", "/").strip("/")


def decode_text(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def parse_binary(value):
    """Accept explicit Boolean/binary cells; reject missing or inferred success."""
    text = str(value).strip().strip('"').lower()
    if text in ("true", "1", "1.0"):
        return 1
    if text in ("false", "0", "0.0"):
        return 0
    raise ValueError("nonbinary success cell: " + repr(value))


def read_training_bytes(data, trial, version):
    success_column = "final_success" if trial in FINAL_SUCCESS_TRIALS else "frozen_success"
    reader = csv.DictReader(io.StringIO(decode_text(data), newline=""))
    if not reader.fieldnames or success_column not in reader.fieldnames:
        raise ValueError(f"{trial}/{version}: required {success_column!r} column missing; "
                         f"available columns: {reader.fieldnames}")
    index_column = next((name for name in ("episode_index", "episode", "training_episode")
                         if name in reader.fieldnames), None)
    bits, indices = [], []
    for line_number, row in enumerate(reader, 2):
        try:
            bits.append(parse_binary(row.get(success_column)))
            if index_column:
                number = float(row[index_column])
                if not math.isfinite(number) or not number.is_integer():
                    raise ValueError("episode index is not an integer")
                indices.append(int(number))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"{trial}/{version}: CSV line {line_number}: {exc}") from exc
    if not bits:
        raise ValueError(f"{trial}/{version}: no episode rows")
    if indices:
        if len(set(indices)) != len(indices):
            raise ValueError(f"{trial}/{version}: duplicate episode indices")
        # Tail windows refer to chronological episode order, not arbitrary CSV order.
        if any(right <= left for left, right in zip(indices, indices[1:])):
            raise ValueError(f"{trial}/{version}: episode indices are not increasing")
    result = {
        "trial": trial, "version": version, "episode_rows": len(bits),
        "success_column": success_column, "episode_index_column": index_column or "",
        "first_episode_index": indices[0] if indices else "",
        "last_episode_index": indices[-1] if indices else "",
        "full_training_successes": sum(bits), "full_training_rate": sum(bits) / len(bits),
    }
    for width in (100, 50, 20):
        tail = bits[-width:]
        result[f"last{width}_successes"] = sum(tail)
        result[f"last{width}_episodes"] = len(tail)
        result[f"last{width}_rate"] = sum(tail) / len(tail)
        result[f"last{width}_window_complete"] = len(tail) == width
    return result


class Package:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.entries = {}
        self.zips = {}
        self.stack = ExitStack()

    def close(self):
        self.stack.close()

    def read(self, logical_path):
        entry = self.entries[normalize_path(logical_path)]
        return self.zips[entry["zip_part"]].read(entry["archive_name"])

    def find(self, suffix):
        suffix = normalize_path(suffix)
        if suffix in self.entries:
            return suffix
        matches = [name for name in self.entries if name.endswith("/" + suffix)]
        if len(matches) > 1:
            raise ValueError("ambiguous package source suffix: " + suffix)
        return matches[0] if matches else None

    def json_source(self, suffix):
        name = self.find(suffix)
        return (json.loads(decode_text(self.read(name))), name) if name else (None, None)

    def verify(self):
        manifest_path = self.directory / "FILE_MANIFEST.csv"
        with manifest_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not REQUIRED_MANIFEST_COLUMNS <= set(reader.fieldnames):
                raise ValueError("FILE_MANIFEST.csv does not have the required columns")
            rows = list(reader)
        if not rows:
            raise ValueError("empty FILE_MANIFEST.csv")
        archive_names, part_members = set(), defaultdict(set)
        for row in rows:
            logical = normalize_path(row["logical_path"])
            name, part = row["archive_name"], row["zip_part"]
            if not logical or ".." in PurePosixPath(logical).parts:
                raise ValueError("invalid logical path: " + logical)
            if logical in self.entries:
                raise ValueError("duplicate logical path: " + logical)
            if not name or Path(name).name != name or "/" in name or "\\" in name:
                raise ValueError("archive_name must be flat: " + name)
            if name in archive_names:
                raise ValueError("duplicate archive_name: " + name)
            if not part or Path(part).name != part or not part.lower().endswith(".zip"):
                raise ValueError("invalid ZIP part filename: " + part)
            row["bytes"] = int(row["bytes"])
            if row["bytes"] < 0 or not re.fullmatch(r"[0-9a-fA-F]{64}", row["sha256"]):
                raise ValueError("invalid size/hash in manifest: " + logical)
            self.entries[logical] = row
            archive_names.add(name)
            part_members[part].add(name)
        part_manifest_path = self.directory / "PARTS.csv"
        part_records = {}
        if not part_manifest_path.is_file():
            raise ValueError("missing PARTS.csv: compressed-part hashes cannot be verified")
        with part_manifest_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not {"zip_part", "bytes", "sha256"} <= set(reader.fieldnames):
                raise ValueError("PARTS.csv must have zip_part,bytes,sha256 columns")
            for row in reader:
                part = row["zip_part"]
                if part in part_records:
                    raise ValueError("duplicate ZIP part in PARTS.csv: " + part)
                if not part or Path(part).name != part or not part.lower().endswith(".zip"):
                    raise ValueError("invalid filename in PARTS.csv: " + part)
                row["bytes"] = int(row["bytes"])
                if row["bytes"] < 0 or not re.fullmatch(r"[0-9a-fA-F]{64}", row["sha256"]):
                    raise ValueError("invalid ZIP size/hash in PARTS.csv: " + part)
                part_records[part] = row
        if set(part_records) != set(part_members):
            raise ValueError("PARTS.csv and FILE_MANIFEST.csv reference different ZIP part sets")
        extras, part_sizes, part_hashes = {}, {}, {}
        for part in sorted(part_members):
            path = self.directory / part
            if not path.is_file():
                raise ValueError("missing ZIP part: " + part)
            part_sizes[part] = path.stat().st_size
            if part_sizes[part] > 20_000_000:
                raise ValueError("ZIP part exceeds 20,000,000 bytes: " + part)
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
            part_hashes[part] = digest.hexdigest()
            if part_sizes[part] != part_records[part]["bytes"] or part_hashes[part] != part_records[part]["sha256"].lower():
                raise ValueError("compressed ZIP size/SHA-256 mismatch: " + part)
            archive = self.stack.enter_context(zipfile.ZipFile(path))
            names = archive.namelist()
            if len(set(names)) != len(names):
                raise ValueError("duplicate ZIP entries in " + part)
            if any(not name or "/" in name or "\\" in name or Path(name).name != name for name in names):
                raise ValueError("nested or invalid ZIP entry in " + part)
            bad = archive.testzip()
            if bad is not None:
                raise ValueError(f"ZIP CRC failure: {part}/{bad}")
            if not part_members[part] <= set(names):
                raise ValueError("manifest file missing inside " + part)
            extras[part] = sorted(set(names) - part_members[part])
            self.zips[part] = archive
        checked_bytes = 0
        for logical, entry in self.entries.items():
            digest, count = hashlib.sha256(), 0
            with self.zips[entry["zip_part"]].open(entry["archive_name"]) as stream:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    count += len(chunk)
            if count != entry["bytes"] or digest.hexdigest() != entry["sha256"].lower():
                raise ValueError("manifest size/SHA-256 mismatch: " + logical)
            checked_bytes += count
        return {
            "status": "passed", "manifest_files_checked": len(self.entries),
            "uncompressed_bytes_checked": checked_bytes, "zip_parts": part_sizes,
            "compressed_part_sha256": part_hashes,
            "compressed_part_manifest": "PARTS.csv",
            "all_parts_at_most_20000000_bytes": all(v <= 20_000_000 for v in part_sizes.values()),
            "unmanifested_zip_members": {k: v for k, v in extras.items() if v},
            "unreferenced_sibling_zip_files": sorted(p.name for p in self.directory.glob("*.zip")
                                                     if p.name not in part_members),
            "scope": "All manifest files were checked against their supplied SHA-256, byte length, and ZIP CRC. "
                     "source_sha256 records original-source provenance; transformed files need not have that original hash.",
        }


def load_audits(package):
    ordinary, ordinary_path = package.json_source("environment_results_report/data_audit_recovered.json")
    offline, offline_path = package.json_source("environment_results_report/offline_missing_cells_audit.json")
    last20, last20_path = package.json_source(
        "environment_results_report/manuscript_experiments_results/table6_last20_audit.json")
    expected, expected_rows = {}, {}
    if isinstance(ordinary, list):
        for row in ordinary:
            trial = row.get("trial_dir")
            if trial in FROZEN_COUNTS:
                expected[trial] = {"audit": ordinary_path, "best": row.get("best_last_100"),
                                   "total_episodes": row.get("total_episodes")}
    if isinstance(offline, dict):
        for row in offline.get("pickandplace_profiles", []):
            trial = row.get("trial")
            if trial in FROZEN_COUNTS:
                best = row.get("best_last100", {})
                expected[trial] = {"audit": offline_path,
                                   "best": {"version": best.get("version"), "mean": best.get("last100")},
                                   "latest": row.get("latest_last100")}
        for row in offline.get("pickandplace_version_details", []):
            expected_rows[(row.get("trial"), row.get("version"))] = row.get("expected_completed_episodes")
    return expected, expected_rows, last20, {"ordinary": ordinary_path, "offline": offline_path,
                                          "same_version_last20": last20_path}


def summarize_records(package):
    expected, expected_rows, last20, sources = load_audits(package)
    per_version, issues, excluded, source_hash_groups, public_hash_groups = [], [], [], defaultdict(list), defaultdict(list)
    found = {}
    for logical, entry in package.entries.items():
        match = TRAINING_RE.search(logical)
        if not match:
            continue
        trial, version = match.groups()
        if trial not in FROZEN_COUNTS or int(version) >= FROZEN_COUNTS[trial]:
            excluded.append(logical)
            continue
        key = (trial, version)
        if key in found:
            raise ValueError("multiple raw training files for frozen candidate: " + str(key))
        try:
            result = read_training_bytes(package.read(logical), trial, version)
        except ValueError as exc:
            issues.append({"type": "invalid_training_csv", "logical_path": logical, "detail": str(exc)})
            continue
        result["logical_path"] = logical
        found[key] = result
        per_version.append(result)
        public_hash_groups[entry["sha256"]].append(logical)
        if entry.get("source_sha256"):
            source_hash_groups[entry["source_sha256"]].append(logical)
        count = expected_rows.get(key)
        if count is not None and result["episode_rows"] != count:
            issues.append({"type": "episode_count_vs_audit", "trial": trial, "version": version,
                           "computed": result["episode_rows"], "audit": count})
    summaries, comparisons = [], []
    for trial, count in FROZEN_COUNTS.items():
        missing = [f"{v:03d}" for v in range(count) if (trial, f"{v:03d}") not in found]
        if missing:
            issues.append({"type": "missing_frozen_versions", "trial": trial, "versions": missing})
        rows = sorted((r for (t, _), r in found.items() if t == trial), key=lambda r: int(r["version"]))
        complete = [r for r in rows if r["last100_window_complete"]]
        if not complete:
            continue
        maximum = max(r["last100_rate"] for r in complete)
        tied = [r for r in complete if math.isclose(r["last100_rate"], maximum, abs_tol=1e-12)]
        paper_best = (expected.get(trial, {}).get("best") or {})
        paper_version = str(paper_best.get("version", "")).zfill(3)
        best = next((r for r in tied if r["version"] == paper_version), tied[0])
        latest = rows[-1]
        item = {"trial": trial, "frozen_versions_expected": count, "raw_versions_read": len(rows),
                "episode_rows_total": sum(r["episode_rows"] for r in rows),
                "selected_best100_version": best["version"], "best100_successes": best["last100_successes"],
                "best100_episodes": best["last100_episodes"], "best100_rate": best["last100_rate"],
                "same_version_last20_successes": best["last20_successes"],
                "same_version_last20_episodes": best["last20_episodes"],
                "same_version_last20_rate": best["last20_rate"],
                "latest_version": latest["version"], "latest_last100_successes": latest["last100_successes"],
                "latest_last100_episodes": latest["last100_episodes"], "latest_last100_rate": latest["last100_rate"],
                "best100_tied_versions": ";".join(r["version"] for r in tied),
                "tie_selection": "paper_audit_selected_version" if best["version"] == paper_version else "earliest_numeric_version"}
        summaries.append(item)
        if paper_best and paper_best.get("mean") is not None:
            ok = math.isclose(maximum, float(paper_best["mean"]), abs_tol=1e-12)
            comparisons.append({"type": "best100_rate", "trial": trial, "computed": maximum,
                                "paper_audit": paper_best["mean"], "matches": ok})
            if not ok:
                issues.append(comparisons[-1])
        total = expected.get(trial, {}).get("total_episodes")
        if total is not None:
            ok = item["episode_rows_total"] == total
            comparisons.append({"type": "training_episode_total", "trial": trial,
                                "computed": item["episode_rows_total"], "paper_audit": total, "matches": ok})
            if not ok:
                issues.append(comparisons[-1])
        latest_audit = expected.get(trial, {}).get("latest")
        if isinstance(latest_audit, dict) and latest_audit.get("last100") is not None:
            ok = math.isclose(latest["last100_rate"], float(latest_audit["last100"]), abs_tol=1e-12)
            comparisons.append({"type": "latest_last100", "trial": trial, "computed": latest["last100_rate"],
                                "paper_audit": latest_audit["last100"], "matches": ok})
            if not ok:
                issues.append(comparisons[-1])
    if isinstance(last20, dict):
        summary_by_trial = {row["trial"]: row for row in summaries}
        for audit_row in last20.get("rows", []):
            path = normalize_path(audit_row.get("source", ""))
            match = TRAINING_RE.search(path)
            if not match:
                issues.append({"type": "unrecognized_last20_audit_source", "source": path})
                continue
            trial, version = match.groups()
            row = found.get((trial, version))
            if not row:
                continue
            checks = {"last100_successes": row["last100_successes"] == audit_row.get("last100_successes"),
                      "last20_successes": row["last20_successes"] == audit_row.get("last20_successes"),
                      "same_selected_version": summary_by_trial.get(trial, {}).get("selected_best100_version") == version}
            comparisons.append({"type": "same_version_last20", "trial": trial, "version": version, "checks": checks,
                                "matches": all(checks.values())})
            if not all(checks.values()):
                issues.append(comparisons[-1])
    def duplicate_groups(groups):
        return [{"sha256": digest, "logical_paths": paths,
                 "trials": sorted({TRAINING_RE.search(p).group(1) for p in paths})}
                for digest, paths in groups.items()
                if len(paths) > 1 and len({TRAINING_RE.search(p).group(1) for p in paths}) > 1]
    return {"status": "passed" if not issues else "discrepancies_or_coverage_gaps",
            "frozen_candidate_count": sum(FROZEN_COUNTS.values()), "training_files_read": len(per_version),
            "trial_summaries": summaries, "per_version": sorted(per_version, key=lambda r: (r["trial"], r["version"])),
            "audit_sources": sources, "paper_audit_comparisons": comparisons, "issues": issues,
            "excluded_noncanonical_training_files": excluded,
            "identical_public_training_files_across_profiles": duplicate_groups(public_hash_groups),
            "identical_original_training_files_across_profiles": duplicate_groups(source_hash_groups),
            "scope": "Training-window summaries only: frozen success for the designated tasks, final_success for Slide/Pick. "
                     "Profiles remain separate; identical files are flagged, not treated as independent replications. "
                     "No policy evaluation, training, literature baseline reproduction or complete figure reproduction is performed."}


def write_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package-dir", type=Path, default=Path(__file__).resolve().parent,
                        help="Directory containing FILE_MANIFEST.csv and ZIP parts (default: script directory)")
    parser.add_argument("--output-dir", type=Path, default=Path("verification_output"),
                        help="Directory for generated reports (default: ./verification_output)")
    parser.add_argument("--verify-only", action="store_true", help="Verify hashes/sizes/ZIP CRC only; do not summarize data")
    args = parser.parse_args(argv)
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    package = Package(args.package_dir)
    try:
        verified = package.verify()
        (output / "file_verification.json").write_text(json.dumps(verified, indent=2), encoding="utf-8")
        print(f"Verified {verified['manifest_files_checked']} files in {len(verified['zip_parts'])} ZIP parts.")
        if not verified["all_parts_at_most_20000000_bytes"]:
            print("Warning: one or more ZIP parts exceed 20,000,000 bytes.", file=sys.stderr)
        if args.verify_only:
            return 0
        summary = summarize_records(package)
        (output / "training_summary_audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        write_csv(output / "trial_training_summary.csv", summary["trial_summaries"])
        write_csv(output / "per_version_training_summary.csv", summary["per_version"])
        print(f"Read {summary['training_files_read']} / {summary['frozen_candidate_count']} frozen training files; "
              f"summary status: {summary['status']}.")
        print("This checks archived data; it does not rerun policies or reproduce every paper figure.")
        return 0 if not summary["issues"] else 2
    except (OSError, ValueError, KeyError, csv.Error, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        report = {"status": "failed", "error": str(exc)}
        (output / "verification_error.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("Verification failed: " + str(exc), file=sys.stderr)
        return 1
    finally:
        package.close()


if __name__ == "__main__":
    raise SystemExit(main())
