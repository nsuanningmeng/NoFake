# Reviewer’s guide · NoFake v0.2.0

[English home](../README.en.md) · [Standard worked example](demo.md) · [Field checks in Chinese](../调查流程/多学科核查.md) · [Agent instructions](../AGENTS.md)

Start with the claim you can verify. A benchmark needs comparable workloads and timings. A quotation needs the cited edition and a passage to locate. A survey percentage needs the relevant denominator, weighting scheme and missing-response rules. Record those assumptions before interpreting any discrepancies.

Run commands from the project root after [setup](../README.en.md#getting-started). These examples use Windows PowerShell. On macOS or Linux, use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 nofake.py fields
.\.venv\Scripts\python.exe -B -X utf8 nofake.py demo --fields
```

The demo generates four fictional papers and ten checks using all nine new methods. Open `workspace/demo-fields/README.md` or the new path printed on a repeat run. Compare the matching and altered quotations, then check the overlap report. Even a correctly attributed quotation can appear there.

## Try a two-row benchmark

In a new `workspace/benchmark/` folder, save the following CSV as `runs.csv`. The two times are in milliseconds.

```csv
baseline_ms,elapsed_ms,reported_speedup
100,50,2.00
90,30,4.00
```

Save this JSON as `workspace/benchmark/manifest.json` alongside the CSV. Relative paths resolve from the manifest’s directory.

```json
{
  "papers": [{
    "id": "E01",
    "disciplines": ["engineering"],
    "field_checks": [{
      "kind": "speedup",
      "where": "Table 1, speedup at fixed load",
      "path": "runs.csv",
      "range": "A2:C3",
      "baseline": "A",
      "elapsed": "B",
      "reported": "C",
      "atol": 0.005
    }]
  }]
}
```

```powershell
.\.venv\Scripts\python.exe -B -X utf8 nofake.py scan workspace/benchmark/manifest.json --out workspace/benchmark/results
```

Open the printed `学科复核.md` report. Expect two rows checked, one flagged and no gaps. The first row gives 100 ÷ 50 = 2. The second gives 90 ÷ 30 = 3. Its difference from the published 4 exceeds the tolerance of 0.005 for a ratio rounded to two decimal places. Check for a different baseline, workload or timing definition before interpreting the discrepancy.

## Registering field checks

Each paper has a stable `id`. Add one flat object per comparison to `field_checks`. You may combine methods from different disciplines. Optional `disciplines` labels are `engineering`, `science`, `humanities`, `social_science` and `medicine`. If omitted, the checks determine the labels. Labels supply review guidance and never schedule a comparison by themselves.

Each check takes a `kind`, a local `path`, and the method’s parameters below. Use `where` to record the claim’s location in the paper. To verify specific file versions, supply a SHA-256 digest in `sha256` and, for a second document, `other_sha256`. A digest mismatch leaves a coverage gap.

**Tables.** Set `range` to an inclusive A1 rectangle excluding headers and use original uppercase column letters. Specify `sheet` for Excel workbooks. For delimited text, the filename is the default sheet name. Formula cells use stored results only. Review gaps for missing, non-numeric or unusable values.

| Method | Required method parameters | Assumptions to verify |
| --- | --- | --- |
| `speedup` | `baseline`, `elapsed`, `reported`, `atol` | Baseline time divided by new time. Both times use the same units. |
| `sampling` | `time`, `interval`, `atol` | Adjacent timestamps should differ by the specified constant in the same units. Separate runs at clock resets. |
| `balance` | `parts`, `total`, `atol` | Supply at least two component columns, e.g. `["A","B"]`. The total can be a number or another column. Check that all parts use the same basis. |
| `calibration` | `x`, `y`, `slope`, `intercept`, `atol` | The stated line predicts `y = slope × x + intercept`. Supply coefficients from the protocol. |
| `survey` | `count`, `percent`, `total`, `digits` | Unweighted, exhaustive, mutually exclusive categories with one integer denominator. Complete counts also get a sum check. |
| `likert` | `n`, `mean`, `min`, `max`, `digits` | The sample size and mean are columns. The bounds are integers. Each respondent contributes one equally weighted integer score. |
| `regression` | `coef`, `se`, `t`, `digits` | Signed t statistic under a zero-coefficient null. Add both a `p` column and a positive integer `df` for unadjusted two-sided p-values. |

For engineering and natural sciences, specify the absolute tolerance `atol` in the output unit. Optional `rtol` defaults to zero. The rule flags absolute differences greater than `atol + rtol × abs(expected)`. Choose tolerances based on precision and the published method.

For social sciences, `digits` is the number of published decimal places (0–12). Both half-step endpoints count as compatible with nearest-value rounding. Percentages use 0–100 by default. For a ratio stored as 0–1, including CSV values with a percent sign, set `"fraction": true` and keep `digits` in percentage points. Regression uses the same precision for the coefficient, standard error and t statistic. A p-value uses 0–1 and can have its own `p_digits`. Separately check weighted estimates, multiple-response questions, adjusted p-values and truncated figures.

**Text.** The following sample checks work with local files you supply. Insert the objects into a paper’s `field_checks` array.

```json
[
  {"kind":"quote", "path":"edition.pdf", "page":7, "quote":"The bridge opened in May.", "where":"Footnote 12"},
  {"kind":"overlap", "path":"article.docx", "other":"edition.pdf", "min_chars":32}
]
```

- `quote` searches a supplied source for the registered wording. Optional `page` starts at 1 in the PDF file. If the text appears on a different page, check the printed page number and edition.
- `overlap` checks the two named documents only. The default `min_chars` is 32, with a range of 8–256. Review the reported locations for quotation marks, attribution, shared sources and standard wording. The count of matching passages cannot be read as a plagiarism score.
- Supported inputs are UTF-8 TXT or Markdown, DOCX body paragraphs and PDFs with extractable text. Matching normalizes Unicode to NFC, ignores whitespace and preserves punctuation and case. PDF comparisons stay within each page. Inspect scans, OCR errors, translations, paraphrases and cross-page passages separately.

## Setting up a manifest

Use `field_checks` alone for a focused review such as the benchmark above. To include the existing numerical workflow, add conventional inputs to the same paper. Manifests from the upstream workflow still work. Here is an example for a workbook and a paper with missing data.

```json
{
  "papers": [
    {
      "id": "P01",
      "files": [{
        "path": "inbox/P01/measurements.xlsx",
        "sheets": [{"name": "Data", "range": "B2:D33", "key": "A", "key_space": "study-one"}]
      }],
      "figures": ["inbox/P01/paper.pdf"]
    },
    {"id": "P02", "files": [], "gaps": ["Individual measurements unavailable"]}
  ]
}
```

- **Source tables** (`files`) support XLSX, XLSM, XLS, CSV, TSV and gzip-compressed CSV/TSV. List each workbook once and register multiple ranges under `sheets`. Share a `key_space` only across genuinely common ID systems. Matching row numbers alone are insufficient to identify a subject or specimen.
- **Figures** (`figures`) accept PDFs, SVGs and standard raster images. Verify each panel’s labels, orientation and scale. Register calibrated observations under `audit` when automatic extraction falls short. Extract PDF tables separately and check the transcription.
- **Summaries and targeted checks** (`summary` and `audit`) support a curated [summary CSV](../调查流程/数值核查/汇总核查.md) and [registered figure and statistical checks](../调查流程/数值核查/图表与数值专项.md). Preserve trailing zeros in the summary CSV to retain the published precision.
- **Batches** create one numerical job per eligible paper and one job per pair of those papers. Keep earlier entries in the manifest to include them in later comparisons. Papers with only field checks skip the conventional jobs. Register text comparisons explicitly using `overlap`.
- **Caching** validates code, inputs and settings before reusing numerical jobs. Use `--fresh` for a clean recomputation. Field checks run again on each scan. The conventional random-number scan defaults to `standard`, with `quick` and `deep` options for different computational budgets.

## Reading the output in order

Each successful scan creates a new `run-…/` folder. Reports are in Chinese. Start with the index and check the coverage of every relevant source.

| File or script | What to look for |
| --- | --- |
| `核查总览.md` and `run.json` | The batch index, settings, versions, registered sources and numerical job list. |
| `学科复核.md` and `fields.json` | Field checks by paper, source hashes, parameters, counts, evidence and gaps. Compare the reported positions with the original documents. |
| `专项复核.md` | Conventional figure and numerical checks, declared methods, alternatives and limitations. |
| `随机数复核.md` | Formula alerts, reference sequence matches and disclosed uses of simulation. |
| `jobs/…/coverage.json` | Numerical job coverage, search limits and missing inputs. The `jobs/` folder sits beside the run folder. |
| `review.py`, `audit_review.py` | Retrieve cell-level evidence, export a TSV or replay a registered numerical task. |
| `verify.py`, `rng_verify.py`, `review_html.py` | Recompute a fixed rule or sequence from the original data and open an interactive local review. |

A field-only run omits conventional figure and random-number reports. A conventional run without field labels or checks omits the field reports. Exit code `2` with a new index indicates gaps. A scan with flagged comparisons and no gaps can exit with `0`. If no new index appears, inspect the terminal error.

Interpret each count in its own unit. A timing row, an adjacent interval, a quotation and a text window have different denominators. In `fields.json`, `summary.review` counts checks with at least one flag. Inspect each check’s `checked`, `flagged`, `evidence` and `gaps` before reporting coverage.

## Verifying findings

1. Record the edition, corrections, attachments, units and independent observations. Preserve original files and set aside independent validation material before exploring the data.
2. For suspected image reuse, align the images on a distinctive region and verify the alignment on separate texture. Exclude legends, axes, scale bars and layout templates. Keep the crops and registration parameters.
3. For source tables, inspect copied blocks, offsets, scale factors and changed cells. Check forward and reversed orders and align by confirmed sample keys. Verify which columns were used for each plot.
4. Recompute important results from the originals with fixed parameters. For text, read the surrounding passage in both sources and verify quotations and translations in context.
5. Report affected claims, plausible alternatives, missing files and untested material separately. Revisit the affected findings after a correction.

## When basic column checks aren’t enough

| What you’re seeing | Follow-up tool |
| --- | --- |
| Shifted rows, transposed tables, or copied sub-blocks | [mosaic.py](../调查流程/数值核查/跨轴补查.md) and [blocks.py](../调查流程/数值核查/矩形复算.md) |
| Matching rules interrupted by inserted/deleted rows, or heavy rounding | [chains.py](../调查流程/数值核查/跳行复核.md) and [rounded.py](../调查流程/数值核查/舍入关系.md) |
| Very small replicate groups (3–6 repeats per group) | [repeats.py](../调查流程/数值核查/短组重复.md) |
| Huge dense matrices hitting default search budgets | [matrix.py](../调查流程/数值核查/大矩阵.md) plus explicit coverage review |
| Surprisingly clean scan (zero hits) | Double-check axes, masks, and minimum lengths, then run positive and negative controls with [sensitivity.py](../调查流程/数值核查/使用说明.md). |

## Local comment checks

Keep drafts inside the private workspace. Select findings that affect a key result and can be verified against public sources. Describe the discrepancy with page numbers, quotations, cell ranges or figure coordinates. Avoid unsupported claims about intent. Follow the [reporting protocol](../调查流程/交付标准.md) and [bilingual draft template](../调查流程/PubPeer/评论与上传.md).

From the project root, use paths relative to the private workspace for these two commands.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 调查流程/PubPeer/prepare.py paper --out PubPeer_review
.\.venv\Scripts\python.exe -B -X utf8 调查流程/PubPeer/reconcile.py reassessment
```

The first command builds a local preview. Omit `--out` to check only. The second checks a separately prepared inventory of earlier findings, attachments and revised drafts. Both support `--workspace PATH`. Neither command posts anything. Check the privacy settings of any separate cloud-hosted agent before granting access to unpublished material.
