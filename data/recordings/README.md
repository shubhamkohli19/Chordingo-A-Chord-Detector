# Recordings

Your own guitar and voice, played to a click. Each clip is made of three files that share a name (`r01`, `r02`, ...):

| Folder | File | What it is | You write it? |
|---|---|---|---|
| `sheets/` | `r01.txt` | The chords you played, bar by bar, with the tempo and the split | yes |
| `audio/` | `r01.flac` | The recording: mono, 22,050 Hz, 30 to 45 seconds | yes (convert your phone recording) |
| `lab/` | `r01.lab` | The answer key, made from the sheet | no: `python eval/make_recording_labels.py` |

`sheets/_example.txt` shows the format. Files that start with an underscore are examples and are ignored by the tools.

The step-by-step guide is [../../docs/RECORDING.md](../../docs/RECORDING.md).

The two groups in the results table come from the sheets: `group: guitar` and `group: guitar_voice`. Each sheet also says `split: dev` or `split: test`. Decide that when you write the sheet, before you see any detector results.
