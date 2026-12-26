# NoFake v0.2.0 · Multidisciplinary research integrity review

[简体中文](README.md) · [Get started](#getting-started) · [Run a sample review](docs/guide.md#try-a-two-row-benchmark) · [Reviewer’s guide](docs/guide.md) · [Medical case study](#medical-case-study)

NoFake helps reviewers check a paper’s claims against the underlying tables, figures and texts. This fork of [LagouSage’s NoFake](https://github.com/LagouSage/NoFake) adds nine local checks across engineering, natural sciences, humanities and social sciences. The original medicine and life sciences workflow remains available. Existing manifests still work, and no additional dependencies are required.

| Field | What the local checks can establish |
| --- | --- |
| Engineering | Recalculate reported speedups from two timings (`speedup`) and compare adjacent timestamps with a stated interval (`sampling`). |
| Natural sciences | Compare a sum of components with a total (`balance`) and check measurements against a specified linear calibration (`calibration`). |
| Humanities | Locate a direct quotation in a supplied source (`quote`) and identify matching passages in two specified documents (`overlap`). |
| Social sciences | Check category counts and percentages (`survey`), the feasibility of a single-item integer mean (`likert`), and the consistency of regression coefficients, standard errors, t statistics and optional two-sided p-values (`regression`). |
| Medicine and life sciences | Run the existing source-table, figure and statistical checks, including within-paper and cross-paper comparisons. |

**Choose checks by claim.** A study of a classroom experiment might need both a sensor timing check and a survey check. A historical study can use text checks alone. See the [English examples](docs/guide.md) and [full field-check reference in Chinese](调查流程/多学科核查.md).

Local scripts compute the comparisons you register. A reviewer or a coding agent such as Codex identifies the source material, verifies units and editions, and checks possible explanations. A mismatch can point to transcription, rounding, version changes or a substantive error. Establishing intent requires separate evidence.

## How do I use it?

After setup, give your agent a DOI, title, link or local folder. Specify the claim you want checked and the material it may use.

- **Engineering or natural sciences** — “Check the reported speedups against the timing logs. Verify that the workload and timing boundaries match, then compare each sampling interval with the stated setting.”
- **Humanities** — “Verify the direct quotations against the supplied edition. Record the printed page and PDF page separately, and flag missing pages or unreadable scans.”
- **Social sciences** — “Check Table 2 against the declared sample size. Identify weighted or multiple-response questions before comparing percentages.”
- **Medicine and life sciences** — “Map each figure to the underlying measurements. Check for shared controls and compare suspected image overlaps with the original scans.”

For a group review, identify the authors and institutions, pin down the publication versions, and document shared sources before comparing papers. For private material, use one folder per paper under `workspace/inbox/` and [check your agent’s data handling](#evidence-and-privacy).

## Getting started

Ask an agent that can run local commands to install this fork.

```text
Please install and configure this research integrity review project.
Run the standard demo and the multidisciplinary demo.
https://github.com/nsuanningmeng/NoFake
```

Or clone the fork and run the setup script from the project root.

```sh
git clone https://github.com/nsuanningmeng/NoFake.git
cd NoFake
```

| Platform | Command |
| --- | --- |
| Windows PowerShell | `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\setup.ps1` |
| macOS or Linux | `sh scripts/setup.sh` |

The [Windows](scripts/setup.ps1) and [Unix](scripts/setup.sh) scripts create an isolated `.venv` with Python 3.13. If necessary they download and verify [uv](https://docs.astral.sh/uv/guides/install-python/) and install a private Python under `workspace/.runtime/`. Setup installs [nine pinned dependencies](调查流程/数值核查/requirements.txt) and runs the [standard synthetic demo](docs/demo.md). Look for `PASS` and `NoFake ready`. Setup requires internet access on first use and leaves the system `PATH` unchanged.

### Try the new checks

From the project root, run these commands in PowerShell. On macOS or Linux substitute `.venv/bin/python` for `.\.venv\Scripts\python.exe`.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 nofake.py fields
.\.venv\Scripts\python.exe -B -X utf8 nofake.py demo --fields
```

The first command lists the fields and methods. The second runs synthetic examples and prints the output path. Open `学科复核.md` for a review by paper and `fields.json` for the source details, parameters, results and coverage gaps. Report text is in Chinese.

### Check your own files

Start with the [two-row example](docs/guide.md#try-a-two-row-benchmark). In each paper’s manifest entry, use `field_checks` to specify the source files and comparisons. Optional `disciplines` labels add review guidance. A label alone does not select any checks.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 nofake.py scan workspace/manifest.json --out workspace/results
```

Open the new `run-…/核查总览.md` index. Exit code `2` with a new index means the scan finished with coverage gaps. Check the terminal message if there is no new index. A completed run can still contain findings that need review.

For conventional numerical screening, keep using `files`, `figures`, `summary` and `audit`. To draft a file inventory from one folder per paper, run `.\.venv\Scripts\python.exe -B -X utf8 调查流程/数值核查/batch.py workspace/manifest.json --init workspace/inbox` before creating a manifest. Check the ranges and units, then add any field-specific rules by hand. See the [reviewer’s guide](docs/guide.md#setting-up-a-manifest) for details.

<details>
<summary>Manual setup and troubleshooting</summary>

First-time downloads use GitHub Releases and PyPI. On macOS and Linux the bootstrap script also needs `curl`, `openssl` and `tar`. If a download fails, check connectivity and rerun setup. Keep any existing environment and case files intact. Set `NOFAKE_OFFLINE=1` to verify a configured installation offline.

### Manual setup

If Python 3.13 with `venv` and `pip` is already available, use a fresh project folder and run the commands for your platform.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 nofake.py check
.\.venv\Scripts\python.exe -B -X utf8 nofake.py demo
```

**macOS or Linux**

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -X utf8 nofake.py check
.venv/bin/python -B -X utf8 nofake.py demo
```

Once installed, scans and demos work offline. See the [optional integrations](THIRD_PARTY_NOTICES.md) for R, Excel and SAV files.

</details>

## Medical case study

The following three examples, posters and draft questions come from [LagouSage’s original NoFake project](https://github.com/LagouSage/NoFake). They describe the upstream author’s review of [Bersuker et al.’s 2019 *Nature* paper on FSP1 and ferroptosis](https://www.nature.com/articles/s41586-019-1705-2). This fork has retained them for illustration. Check the original materials, corrections and any author responses before relying on them.

### 1. Two different lung cancer cell lines, 975 identical readings

The upstream review reports matching readings for the H460 Cas9 control in Fig. 4d and the H1703 empty-vector control in Fig. 4e. The two blocks cover 13 doses, three wells and 25 time points. All 975 pairs matched, although 12 of the 13 dose labels differed.

The highlighted blocks show 250 nM RSL3 on the left and 64 nM RSL3 on the right. The reviewer found 75 matching pairs there and zero matches among the 975 pairs in the treatment blocks directly below the controls.

[![The H460 and H1703 control blocks in Fig. 4d and 4e match at all 975 positions despite different dose labels in 12 of 13 groups](docs/assets/fsp1-controls-en.png)](docs/assets/fsp1-controls-en.png)

**Draft PubPeer comment (excerpt)** · [Fig. 4d and 4e](https://www.nature.com/articles/s41586-019-1705-2/figures/4) · [Source data](https://www.nature.com/articles/s41586-019-1705-2#MOESM10)

> Comparing the H460 Cas9 control in Fig. 4d (`Fig 4d!B4:AN28`) with the H1703 empty-vector control in Fig. 4e (`Fig 4e!B6:AN30`), all 975 readings match cell for cell in order even though they represent different lung cancer cell lines and 12 of the 13 dose labels differ. Which dataset was used to plot the empty-vector curve in Fig. 4e, and could the authors provide the original per-well measurements for H1703?

### 2. Three significance stars on the plot, 34 identical rows in the spreadsheet

The bracket above the two `Cas9ctl` groups in Extended Data Fig. 6a bears three asterisks (`***`). The upstream review reports that columns A and C of `Fig E6a` have 34 identical readings in order, a mean of `0.181620` in each group and a recalculated `P = 1`. The figure legend lists 45 treated cells.

[![Extended Data Fig. 6a shows three stars above the two Cas9 groups. Columns A and C match in all 34 rows.](docs/assets/fsp1-cas9-en.png)](docs/assets/fsp1-cas9-en.png)

**Draft PubPeer comment (excerpt)** · [Extended Data Fig. 6a](https://www.nature.com/articles/s41586-019-1705-2/figures/10) · [Source data](https://www.nature.com/articles/s41586-019-1705-2#MOESM15)

> In Extended Data Fig. 6a, the bracket comparing the two Cas9 control groups is marked `***`. However, in source sheet `Fig E6a`, the DMSO group (`A3:A36`) and the RSL3 group (`C3:C36`) list the exact same 34 values in order, yielding a Bonferroni-adjusted P = 1 when recomputed from the published data. In addition, the legend reports 45 RSL3-treated Cas9 cells, whereas the sheet contains 34. Could the authors share the individual cell measurements used for the plot along with the statistical test for this comparison?

### 3. Two different experimental conditions, one gel lane

The upstream reviewer compared lower AP lane 4 in Fig. 2d with lower AP lane 1 in Extended Data Fig. 3c. The registered regions shared the main band, two faint upper bands and background detail (`r = 0.9977`). The reviewer traced the lower panels to the same lane in the uncropped scans on pages 2 and 3 of the supplement, and the upper panels to two adjacent lanes.

[![Lower AP lane 4 in Fig. 2d and lower AP lane 1 in Extended Data Fig. 3c share the band near 37 kDa and the surrounding background](docs/assets/fsp1-lane-en.png)](docs/assets/fsp1-lane-en.png)

**Draft PubPeer comment (excerpt)** · [Fig. 2d](https://www.nature.com/articles/s41586-019-1705-2/figures/2) · [Extended Data Fig. 3c](https://www.nature.com/articles/s41586-019-1705-2/figures/7) · [Uncropped blots](https://www.nature.com/articles/s41586-019-1705-2#MOESM1)

> In Fig. 2d, lane 4 of the lower AP panel is labeled `FSP1(G2A)–GFP`, whereas lane 1 of the lower AP panel in Extended Data Fig. 3c is labeled `FSP1–GFP` without emetine. The uncropped blots on pages 2 and 3 of the supplement show that both lower panels are cropped from the same lane, while the corresponding upper anti-FSP1 panels come from two different, adjacent lanes. Could the authors provide the original scans and loading order to clarify how the upper and lower lanes match up?

---

## Evidence and privacy

The scanner reads local inputs specified in your manifest. It does not fetch articles, search a plagiarism database or post findings. Keep papers, extracts, manifests and results in the Git-ignored `workspace/` directory. Output files can contain quotations, original measurements and file paths.

A cloud-hosted agent may send file contents to its provider. For confidential materials, verify that your workflow meets your data handling requirements before giving an agent access. Review the original sources and consider shared controls, standard language, disclosed simulations and unit conversions before reporting any finding.

## Project links and license

- [Original project by LagouSage](https://github.com/LagouSage/NoFake) · [This fork](https://github.com/nsuanningmeng/NoFake)
- [Agent instructions](AGENTS.md) · [Full review](调查流程/01_全面调查.md) · [Source data checks](调查流程/02_公开原始数据取证.md) · [Reporting standards](调查流程/交付标准.md)
- [Reviewer’s guide](docs/guide.md) · [Worked example](docs/demo.md) · [Multidisciplinary checks in Chinese](调查流程/多学科核查.md)
- The original NoFake code and documentation are copyright © 2026 LagouSage and distributed under the [MIT License](LICENSE). Bundled components and dependencies retain their [respective licenses](THIRD_PARTY_NOTICES.md).
