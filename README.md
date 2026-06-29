# html2GED
Some GEDCOM utilities.


## reverse_html_to_ged.py

`reverse_html_to_ged.py` reconstructs a GEDCOM file from Win-Family HTML export
pages (`per*.htm` and `com*.htm`).

### What it does

- Parses person pages (`per*.htm`) for names, sex, events, notes, spouses,
	children, and family links.
- Parses source pages (`com*.htm`) to build source records and source text.
- Optionally preloads source IDs/titles from a reference GED for closer source
	matching.
- Rebuilds GEDCOM `INDI`, `FAM`, and `SOUR` records and writes a reconstructed
	GED file.

### Usage

```bash
python reverse_html_to_ged.py html_dir output_ged [--reference-ged reference.ged]
```

### Arguments

- `html_dir` (required): directory containing Win-Family HTML export files.
- `output_ged` (required): path for the reconstructed GED output file.
- `--reference-ged reference.ged` (optional): existing GED used to preload
	source IDs/titles before HTML parsing.

### Output

- Writes reconstructed GED data to the specified `output_ged` path.
- Prints a summary with output path plus counts for people, families, and
	sources.
- Output GED is written with `latin-1` encoding.

### Example

```bash
python reverse_html_to_ged.py html reconstructed.GED
python reverse_html_to_ged.py html reconstructed.GED --reference-ged original.GED
```


## find_disconnected.py

`find_disconnected.py` scans a GEDCOM file and reports individuals or small groups
that are disconnected from the largest family network.

### What it does

- Parses `INDI` and `FAM` records from a GEDCOM file.
- Builds person-to-person links from family relationships (`HUSB`, `WIFE`, `CHIL`).
- Computes connected components across all individuals.
- Reports components up to a configurable size threshold.
- Writes the same report shown in the console to `results.txt`.

### Usage

```bash
python find_disconnected.py gedcom_file [--max-group-size N]
```

### Arguments

- `gedcom_file` (required): path to the GEDCOM file to analyze.
- `--max-group-size N` (optional): maximum component size to include in the
	detailed report. Default is `100`.

### Output

- Console summary includes:
	- number of individuals and family links
	- number of connected components
	- size of the largest component
	- count of groups at or below `--max-group-size`
- Detailed listing includes multi-person groups and singletons.
- A copy of the full report is saved to `results.txt` in the current working
	directory.

### Example

```bash
python find_disconnected.py default.GED
python find_disconnected.py family.GED --max-group-size 25
```
