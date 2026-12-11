# Hierarchical Reward Design with Large Language Models

Archived data and verification code supporting **Hierarchical Reward Design with Large Language Models: An Evidence-Guided Framework for Reinforcement Learning**.

This release is restricted to the submitted manuscript's archived `New project` experiments: six MiniGrid tasks and four Fetch tasks, with three FetchPickAndPlace profiles. It contains no data from the separate later framework project or its `Reward_design_in_LLM.rar` archive.

## Download and verify

Download `FILE_MANIFEST.csv`, `PARTS.csv`, `SHA256SUMS.txt`, `verify_and_summarize.py`, and **all** `HRD_data_*.zip` files into the same local directory. Each ZIP is a complete, independent archive smaller than 20,000,000 bytes. These are not multipart `.z01` archives: no binary concatenation is required. The verification script reads the ZIPs directly, so extraction is optional.

```console
python verify_and_summarize.py --verify-only
python verify_and_summarize.py
```

Python 3.10 or newer is recommended; the verifier uses only the standard library. The second command produces descriptive training-window summaries from retained episode records. It does not retrain agents, rerun saved policies, reproduce every figure, or establish a matched-budget comparison.

## Archive parts

| ZIP file | Size |
| --- | ---: |
| HRD_data_001.zip | 19.48 MB |
| HRD_data_002.zip | 19.03 MB |
| HRD_data_003.zip | 19.45 MB |
| HRD_data_004.zip | 18.97 MB |
| HRD_data_005.zip | 19.49 MB |
| HRD_data_006.zip | 19.44 MB |
| HRD_data_007.zip | 19.50 MB |
| HRD_data_008.zip | 5.83 MB |

`VERIFICATION_REPORT.json` records the successful file-integrity check. `TRAINING_SUMMARY.csv` provides the descriptive training-window output for quick inspection. All 380 canonical training CSVs (825,850 episode rows) were read, and 30 available source-audit comparisons matched. These checks do not constitute new training or policy reevaluation.

## Scope of the data

The release contains 2981 payload files from 380 canonical candidate versions across 12 trial/profile directories. Included artifacts are available episode-level training CSVs, retained evaluation CSV/JSON records, candidate statistics, reward and agent specifications, problem contracts, report audits, and documented methodology files. Data files are flattened into unique archive names such as `d00001__stats_000.json`; the manifest records each file's original logical path, ZIP location, byte size, and SHA-256 hashes. No source directories are needed to interpret this mapping.

| Trial/profile | Canonical versions |
| --- | ---: |
| trial_005_DoorKey8x8 | 2 |
| trial_007_UnlockPickup | 7 |
| trial_008_KeyCoridoor | 35 |
| trial_009_FourRooms | 23 |
| trial_010_MultyRoomsN6 | 17 |
| trial_013_ObstructedMaze2Dlh | 50 |
| trial_014_FetchReachv1 | 14 |
| trial_016_FetchPushv1 | 74 |
| trial_019_FetchSlidev1 | 45 |
| trial_020_FetchPickAndPlacev1 | 36 |
| trial_021_FetchPickAndPlacev1_AACHER_A10C10 | 40 |
| trial_022_FetchPickAndPlacev1_A10C10_HER | 37 |

Version lists are frozen from the manuscript audits. Later FetchSlide versions 045–049 are excluded. UnlockPickup version 006 is retained as its cumulative record, not counted again from its earlier 1,000-episode snapshot. The separate three-seed DoorKey check is included with its recorded runtime differences and must not be confused with independent training replications.

## Reuse and interpretation

- `metrics/episode_metrics_<version>.csv` files retain episode-level training outcomes. FetchSlide and FetchPickAndPlace use their final-success field; training-window and checkpoint-evaluation results are different quantities.
- Evaluation records are provided where retained. Some historical results have summary-level evidence only; this repository does not invent missing per-episode logs or claim that all checkpoints were independently reevaluated.
- The recovered paired-policy evaluation records preserve deterministic and stochastic results separately. A recorded minimum across modes is not interchangeable with a single-mode success rate.
- Last-20 training results must use the same version selected for the corresponding best last-100 result, rather than choosing a new last-20 maximum.
- Some FetchPickAndPlace episode CSVs are identical across profiles. Profiles and evaluation seeds must not be treated as independent training repetitions without checking provenance.
- The `data_audit_recovered.json`, `offline_missing_cells_audit.json`, and `table6_last20_audit.json` files document recovered/current manuscript evidence. Older aggregate records are also preserved as provenance, not automatically endorsed as the latest manuscript table.
- The original source manifest predates a later correction to `data_audit.json`. Source and released hashes are recorded separately; the original expected hash is not silently substituted.
- Methodology documents describe a documented protocol; their inclusion does not establish that every historical trial implemented every rule.

## What is not included

Model checkpoints, replay buffers, full software environments, large step-level replay/training stores, unrelated documents, third-party article PDFs, manuscript drafts, and the separate later framework study are excluded from this compact data release. Therefore this is a data-and-audit release, not a complete training-runtime or model-weight distribution. A reuse license has not yet been specified by the authors.

## Integrity and privacy transformations

ZIP CRCs and file SHA-256 hashes are checked by the supplied script. When a stored absolute user-home path appears in a text artifact it is replaced by `<USER_HOME>`; numeric experimental records are otherwise preserved. Aggregate CSVs containing later candidate versions are restricted to the manuscript's frozen version lists. The manifest identifies every transformed file and preserves both the original-source and released-content hashes. No new training or model evaluation is performed during packaging.

## Data availability and citation

Repository: https://github.com/tkaraca/Hierarchical-Reward-Design-with-Large-Language-Models

`DATA_AVAILABILITY_AFTER_UPLOAD.txt` contains a proposed statement to use **after** the public upload is complete. No DOI is claimed here. A tagged release may subsequently be archived with Zenodo for a permanent DOI. Cite the specific released version used in an analysis. Published benchmark values are contextual secondary data and remain attributable to their original publications.
