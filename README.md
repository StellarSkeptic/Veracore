# VeraCore

A PCB design checker. Upload your Gerber and drill files, pick a manufacturer, and VeraCore checks the board against that manufacturer's limits before you send it for fabrication.

**Status:** early prototype. Good for learning and experimenting, not for approving a real production board.

## What it does

- Reads Gerber (RS-274X) and Excellon drill files, one by one or as a zip
- Checks against preset limits for IPC-2221 Class 2, JLCPCB and PCBWay
- Gives each board a score out of 100 with failures, warnings and suggested fixes
- Draws the board and a chart of the issues found
- Exports the results as a Markdown report

## Checks that work now

| Area | Checks |
|---|---|
| Board | Maximum and minimum size, aspect ratio, layer count, missing files |
| Copper | Minimum trace width, aperture list, top and bottom copper present |
| Drill | Minimum drill size, drill aspect ratio, hole count, estimated annular ring |

## Run it

```bash
git clone https://github.com/StellarSkeptic/Veracore.git
cd Veracore
pip install -r requirements.txt
streamlit run main.py
```

Then upload `samples/test_features.gtl` to try it. The sample is a single layer, so it is expected to fail with missing files and a board that is too small.

## Project structure

```
main.py      Streamlit web app
core/        File parsing, data models, analysis and board drawing
rules/       The design checks
presets/     Manufacturer limits
reports/     PDF report (not connected to the app yet)
samples/     Test files
```

## Known limits

- Trace spacing, copper-to-edge, acid trap and other checks in `rules/geometry_rules.py` are written but do not run yet. They need updating to match the current parser.
- Copper pour clearance, exact annular ring and current capacity checks are also unfinished.
- Coordinates are read as 3.4 format in millimetres. Files in other formats, such as 4.6, will show the wrong size.
- Eurocircuits appears in the menu but has no limits of its own yet, so it uses IPC-2221 Class 2.
- Manufacturer limits are approximate. Always confirm with the manufacturer.
