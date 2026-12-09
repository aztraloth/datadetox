# datadetox

A small tool to look at a messy CSV or Excel file, clean it, and write down every
change it made.

I built it because I kept receiving exports like this:

```
 Client ;Date;Amount;Units
 ACME ;02/02/2025;427,12 €; 3
acme;2025-02-03;99,90 €;4
;N/A;1.234,56 €;5
```

Nothing is really wrong, but the client name appears twice, the dates use two
formats, the amounts are text with `€` inside, and there are empty rows. Fixing
this by hand in Excel takes a while and it is easy to break something.

## What it does

- `datadetox profile file.csv` — shows what is wrong. It does not change the file.
- `datadetox clean file.csv` — writes a clean copy and a report of every change.
- `datadetox demo` — creates a dirty example file and runs both commands on it.

It supports CSV (`,`, `;`, tab) and `.xlsx`, with UTF-8 or cp1252 files, so
Spanish accents and `1.234,56` numbers are fine.

## Install

```bash
git clone https://github.com/aztraloth/datadetox.git
cd datadetox
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -e ".[dev]"
```

## Usage

```bash
datadetox profile sales.csv
datadetox clean sales.csv -o clean.csv --report report.md
datadetox demo
```

Useful options for `clean`:

| Option | What it does |
| --- | --- |
| `-o, --output` | Where to write the clean file (default: `name_clean.csv`) |
| `--report` | Also write a Markdown report |
| `--sheet` | Sheet name, for Excel files |
| `--sep` | Separator for the output CSV |
| `--no-dedupe` | Keep duplicate rows |
| `--keep-empty` | Keep empty rows and columns |
| `--monthfirst` | Read `03/04` as 3 April instead of 4 March |
| `--strict` | Do not convert a column if one value cannot be read |

`profile` also has `--json` (for scripts) and `--report`.

## Example

This is the output of `datadetox demo`, shortened a bit:

```
1. What is wrong
messy_clients.csv · 171 rows x 8 columns · CSV · cp1252 · sep ';'
Column     Issue                    Rows  Detail
—          duplicate rows             10  exact duplicate rows
—          empty rows                  3  rows with no values
Amount     numbers stored as text    147  147 numbers with symbols or separators, like '427,12 €'
Client     extra spaces               17  leading, trailing or double spaces
Client     spelling variants          10  10 rows spell the same value differently: acme, ACME; Beta SL, beta sl
Date       dates stored as text      146  146 dates in local format, like '02/02/2025'
Notes      empty column                   no values at all
Phone      identifier kept as text   168  column name suggests an identifier, so values stay as text
Reference  identifier kept as text   168  column name suggests an identifier, so values stay as text
10 fixable · 13 need a decision

2. What was changed
171 -> 160 rows · 8 -> 7 columns
Action             Column     Rows  Detail
drop column        Notes            no values
trim spaces        Client       17  leading, trailing or double spaces
drop empty rows    —             3  rows with no values
convert to date    Date        164  164 values parsed, 4 left empty
convert to number  Amount      165  165 values parsed, 3 left empty
unify spellings    Client       10  2 spellings of 'ACME'; 2 spellings of 'Beta SL'
drop duplicates    —             8  exact duplicate rows

3. Needs a decision (4)
Column  Issue           Rows  Detail
Amount  missing values     3  2% of the rows are empty
Amount  outliers           2  2 values far from the rest of the column (1.5x IQR)
Date    missing values     4  2% of the rows are empty
Units   missing values     2  1% of the rows are empty

Clean file: demo\clean_clients.csv
Report: demo\report.md
```

The `report.md` file has the same information in a table, so it can be attached
to an email or kept next to the data.

## How it works

The idea is simple: first look, then clean, and never guess silently.

1. **Read everything as text.** That way `08001` stays `08001` and a phone number
   does not become `6.0012E+08`.
2. **Profile the table.** It counts empty rows, duplicate rows, extra spaces,
   invisible characters, spelling variants, numbers or dates stored as text,
   missing values, outliers, and so on. Each issue is marked as `fix` (safe to
   change automatically) or `review` (needs a person to decide).
3. **Clean in a fixed order.** Headers, empty columns and rows, spaces, types
   (numbers, dates, booleans), spellings, duplicates. Every step appends a
   `Change` to a list.
4. **Profile again.** Whatever is still marked `review` is returned as
   "needs a decision", because the tool will not fill it with a guess.

Columns whose name looks like an identifier (`Phone`, `Reference`, `Postal code`,
`Código`) always stay as text. Losing a leading zero is worse than leaving a
column as text.

## Project structure

```
src/datadetox/
  detect.py    read one value: number, date, bool, text
  io.py        read CSV/XLSX as text
  profile.py   find problems, do not change anything
  clean.py     clean the table, record every change
  report.py    build the Markdown report
  sample.py    create the dirty demo file
  cli.py       the command line program
```

## Tests

```bash
pytest
ruff check src tests
ruff format --check src tests
```

There are 101 tests: real-world numbers and dates, cp1252 files, merged cells,
duplicate headers, cleaning twice without changing anything the second time,
and the CLI itself.

## What it does not do

- It does not merge or join several files.
- It does not decide what to do with outliers or missing values; it only tells you.
- There is no graphical interface yet. It is a command line tool.

Ideas for later: a small web page on top of the library, more Excel sheet
options, and a Spanish translation of the messages.

## License

MIT. See [LICENSE](LICENSE).
