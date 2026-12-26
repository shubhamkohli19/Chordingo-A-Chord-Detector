# Chordingo

Chord detection that runs entirely in your browser. Load a song, get a chord chart that scrolls in sync with playback, then transpose it or find the easiest capo position.

> **Status: in development.** Anything marked `TBD` is filled in only after it has been measured. Do not leave a `TBD` in a published README.

[Live demo](TBD) | [CI](TBD)

<!-- TBD: docs/demo.gif, 20-30 s: load a clip, synced chords, transpose, capo suggestion, smoothing on/off -->
![Chordingo demo](docs/demo.gif)

## What it does

- Detects chords over time from an audio file: major, minor, and "no chord".
- Shows a chord chart that scrolls in sync with playback.
- Detects the key, transposes the chart, and suggests the easiest capo position by chord-shape difficulty.
- Lets you switch HMM smoothing on and off to see what it changes.
- Saves charts in your browser (IndexedDB).
- Runs fully on-device. There is no server and no account, and your audio is never uploaded.

It uses classic signal processing. There is no machine-learning model in v1.

## Scope and limitations

- **Vocabulary:** 12 major, 12 minor, and a no-chord state. 7th chords are reported as their triad. Slash chords and inversions are out of scope.
- **Material:** built for harmonic music such as guitar, piano and band recordings. Heavily percussive or atonal audio will do poorly.
- **Evaluation caveat:** synthetic test clips are clean and score higher than real music. Synthetic and recorded results are reported separately. The recorded set is small and made by one player.
- TBD: add known failure cases here once you have seen them (for example, distorted guitar, key changes, fast chord changes).

## How it works

1. Decode to mono and resample to 22,050 Hz.
2. Short-time Fourier transform with a Hann window.
3. Chromagram (12 pitch classes) with tuning correction and optional drum removal.
4. Cosine similarity of each frame against 24 major/minor templates plus a no-chord state.
5. Viterbi (HMM) smoothing of the chord sequence.
6. Key detection with Krumhansl-Schmuckler profiles.
7. Transposition, and a capo suggestion that minimizes chord-shape difficulty.

| Parameter | Value |
|---|---|
| Sample rate | 22,050 Hz, mono |
| Window | Hann, TBD samples (4,096 to 8,192 compared) |
| Hop | TBD samples |
| Chroma frequency range | TBD |
| Chord vocabulary | 24 chords + no-chord |
| Viterbi self-transition probability | TBD |

## Results

**Metric:** weighted chord symbol recall (WCSR), the share of reference time where the estimated chord equals the reference, on the major/minor vocabulary. The implementation is cross-checked against `mir_eval`.

**Protocol:** parameters were tuned on a development set only. The numbers below are from a separate test set that was fixed before tuning.

**Data:** 30 synthetic clips (15 progressions in 15 keys, each rendered with and without drums, three of them detuned; 10 progressions for development and 5 for testing) and TBD recordings of my own guitar (strummed against a click, some with vocals).

| # | Configuration | Synthetic (no drums) | Synthetic (drums) | Guitar | Guitar + voice |
|---|---|---|---|---|---|
| 1 | Templates only | TBD | TBD | TBD | TBD |
| 2 | + tuning correction | TBD | TBD | TBD | TBD |
| 3 | + drum removal | TBD | TBD | TBD | TBD |
| 4 | + Viterbi smoothing | TBD | TBD | TBD | TBD |
| 5 | + beat-synchronous averaging (optional) | TBD | TBD | TBD | TBD |

**Speed:** analyzing a TBD-minute song takes TBD s natively and TBD s in the browser WebAssembly build (machine and browser: TBD).

## Architecture

```
chordingo/
  engine/      C++17 core: samples in, chord segments out. No I/O, single-threaded.
  cli/         native command-line wrapper: WAV in, .lab / JSON out
  wasm/        Emscripten build of the engine
  web/         Vite + React + TypeScript app; the engine runs in a Web Worker
  eval/        Python: test-audio rendering, WCSR evaluation, ablation, librosa reference
  data/        MIDI, labels, short recordings
  docs/        plan, recording guide, results, design notes, demo GIF
  spikes/      throwaway experiments, for example the first WebAssembly build
  .github/workflows/
```

The same engine code is used by the command-line tool (for evaluation) and by the browser app. CI checks that the WebAssembly output matches the native output on a fixed clip.

Any other detector, including a neural network later, only has to write `.lab` files to be scored by the same evaluation scripts.

## Build and run

Developed and tested on Linux (GCC and Clang). On Windows, use WSL.

### Engine and unit tests (C++17, CMake 3.20 or newer)

```
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
```

GoogleTest is downloaded when CMake configures, so the first run needs internet access. Two optional switches: `-DCHORDINGO_SANITIZE=ON` (with a Debug build, GCC or Clang) adds AddressSanitizer and UBSan, and `-DCHORDINGO_WARNINGS_AS_ERRORS=ON` is what CI uses.

### Test data and evaluation tools (Python 3.10 or newer, CI uses 3.12)

```
pip install -r eval/requirements.txt
python -m pytest eval            # tests
python eval/make_dataset.py      # regenerate the MIDI files and labels
python eval/render_audio.py      # render audio (needs FluidSynth, see data/README.md)
```

Scoring. Any detector that writes one `<clip>.lab` per clip into a folder can be scored:

```
python eval/evaluate.py --est-dir out/lab                    # development clips, per clip and per group
python eval/evaluate.py --est-dir out/lab --json out.json --crosscheck   # also save the numbers and re-check with mir_eval
python eval/evaluate.py --ref a.lab --est b.lab              # one pair of files
```

The test clips are only scored with `--split test --final`, so they cannot be used by accident while tuning.

Your own recordings (see [docs/RECORDING.md](docs/RECORDING.md)):

```
python eval/check_recording.py r01          # does the chord sheet match the audio?
python eval/make_recording_labels.py        # chord sheets -> .lab files
```

### WebAssembly spike

`spikes/wasm-fft/` builds a small C++ FFT to WebAssembly with Emscripten and calls it from a Vite page. It is a throwaway experiment that checks the toolchain before the engine depends on it. Steps are in [spikes/wasm-fft/README.md](spikes/wasm-fft/README.md).

### Still to come

- WebAssembly build of the engine: TBD
- Web app (development and production): TBD
- Ablation runs: TBD (the scoring script is in place)

## Tests and CI

- Engine: GoogleTest. Today it covers the chord label type; FFT bin placement, chroma, templates, Viterbi, key detection, transposition and capo get tests as they are written.
- Python tools: pytest (music-theory helpers, dataset generator, committed labels in sync with the manifest, FluidSynth render check, label reader, the WCSR scorer checked against `mir_eval` on hand-worked and random cases, chord sheets, recording checks).
- App: Vitest (transposition and capo logic, timeline).
- CI (GitHub Actions): native build and tests, WebAssembly build, native-vs-WebAssembly golden test, web tests, deploy.

## Test data

- Synthetic: chord progressions written as MIDI and rendered with FluidSynth, using several instruments from one General MIDI SoundFont, FluidR3_GM (MIT license). Details are in [data/README.md](data/README.md).
- Recordings: my own guitar and voice, recorded against a click track, so labels come from the chord-per-bar notes rather than hand annotation. How they are made and checked is in [docs/RECORDING.md](docs/RECORDING.md).
- Labels are `.lab` files (start, end, chord) in the Harte style, for example `C:maj`, `A:min`, `N`.
- No commercial recordings are included.

## Roadmap

- 7th chords (the template table is data-driven).
- Beat-synchronous averaging, if not already in the ablation.
- A neural-network detector compared against this baseline on the same test set.

## Credits and references

- FFT: KissFFT, vendored with its license file.
- FluidSynth and the FluidR3_GM SoundFont render the synthetic test audio. They are not bundled with this repository.
- `librosa` and `mir_eval` are used only for reference checks in `eval/`.
- Techniques: pitch-class profile chroma, Krumhansl-Schmuckler key profiles, harmonic/percussive separation by median filtering. TBD: add full citations after checking each one.

## License

MIT. See [LICENSE](LICENSE).
