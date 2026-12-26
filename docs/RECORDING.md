# Recording your test clips

The synthetic clips are clean and easy. Real guitar, a phone microphone and your own voice are harder, and these clips show how Chordingo does on them. You need at least **6 clips**, each about 30 to 45 seconds. Each clip is two things:

1. an audio file of you playing along to a click, and
2. a short text file (the "sheet") that says which chord you played in which bar.

The tools turn the sheet into the answer key (a `.lab` file) and check that the sheet and the audio agree.

## 1. What to record

Aim for variety. This is a suggested set. Use your own chords if you like.

| clip | what to play | bpm | group | split |
|---|---|---|---|---|
| r01 | Open chords, steady strum (G D Em C) | 90 | `guitar` | `dev` |
| r02 | Fingerpicked, slow (Am F C G) | 70 | `guitar` | `dev` |
| r03 | Barre chords (F, Bm and so on) | 100 | `guitar` | `dev` |
| r04 | Capo on fret 3 with open shapes, in a different key | 85 | `guitar` | `test` |
| r05 | Open chords and sing over them | 90 | `guitar_voice` | `dev` |
| r06 | A minor-key song with a 7th chord or two, singing | 80 | `guitar_voice` | `test` |

More is better. If you add r07 and r08, repeat the pattern and keep about a third of the clips as `test`.

**Choose `dev` or `test` now, before you run the detector on anything.** The `test` clips are used once, at the very end, so that the final numbers are honest.

Good habits:

- Play on the beat. The clip is only as good as the labels, and the labels assume bar lines at the click.
- Change chords on the bar line (or on the half bar).
- Keep your own progressions. Playing along to a copyrighted song and committing the recording to a public repository is a copyright problem, and so is singing its words. Sing "la la" or your own words.
- Your voice and guitar become public if the audio goes into a public repository. If you would rather not share them, add `data/recordings/audio/` to `.gitignore`. The sheets and labels can still be committed.

## 2. How to record

1. Start a metronome app. Wear headphones so the click does not end up on the recording.
2. Put the phone about a metre from the guitar and start its voice recorder.
3. Count four clicks, then start playing exactly on beat 1 with a full strum.
4. Play 8 to 16 bars. End with one last strum and let it ring.

You now have about two seconds of quiet at the start (the count-in), then the music. The tools need at least half a second of quiet before the first strum.

## 3. Turn it into a FLAC file

Phones save `.m4a`. Convert it to a small mono FLAC file at 22,050 Hz. That is all the detector uses.

With ffmpeg (Windows: `winget install Gyan.FFmpeg`, then open a new terminal):

```
ffmpeg -i recording.m4a -ac 1 -ar 22050 data/recordings/audio/r01.flac
```

Or in Audacity: Tracks > Mix > Mix Stereo Down to Mono, set the Project Rate to 22050 Hz, then File > Export > Export as FLAC. Name it `r01.flac`.

Put the file in `data/recordings/audio/`. Create the folder if it does not exist.

## 4. Write the sheet

Copy `data/recordings/sheets/_example.txt` to `data/recordings/sheets/r01.txt` and edit the copy. A sheet looks like this:

```
group: guitar
split: dev
bpm: 90
lead_in: 2.67
| G | D | Em | C |
| G | D | Em C | G |
```

- `lead_in` is the time in seconds from the start of the audio to the first bar line: the count-in. Four clicks at 90 bpm last 4 x 60 / 90 = 2.67 seconds. The next step tells you if that is right.
- Each bar goes between two `|` marks. Several chords in a bar share it equally: `| Em C |` is two beats of Em, two of C. The number of chords has to divide the number of beats.
- Chord names: `G`, `Am`, `F#m`, `Bb`. A 7th is written down as its plain chord, so `G7` counts as G and `Am7` as Am. Chords that are not major or minor (sus, dim, aug, slash chords such as `C/G`) are not part of version 1. Play and write the nearest major or minor chord instead.
- `N` means nothing is played.
- With a capo, add `capo: 3` and write the shapes your fingers make. The labels use the chords that sound.
- `bpm` is the metronome setting. Do not guess the tempo from the recording.

## 5. Check the sheet against the audio

Run these from the repository folder. On Windows with the virtual environment, write `.venv\Scripts\python` instead of `python`.

```
python eval/check_recording.py r01
```

It prints:

- **Level.** It warns if the recording clips (too loud) or is very quiet.
- **Lead-in.** Where the first strum is, next to what your sheet says. If they differ by more than 50 milliseconds it suggests a new `lead_in` value. Copy it into the sheet.
- **Bar lines.** Whether the strums land on the bar lines your `bpm` and `lead_in` predict. A steady offset of 10 to 40 milliseconds is normal. A bar that is far from the others means the tempo drifted.
- **Chords.** Whether the chord you wrote fits the notes you played. If it flags a bar, listen to that bar. You may have a typo on the sheet.

Fix the sheet, run the check again, and stop when the report says "Nothing to fix" or when you have listened and are sure the sheet is right. A guitar that is far out of tune, or loud singing, can make the chord check complain about bars that are fine.

The check never changes your labels. It is a second pair of eyes.

## 6. Make the labels

```
python eval/make_recording_labels.py
```

This writes `data/recordings/lab/r01.lab`, the answer key. Commit the sheet, the audio and the `.lab` file together.

The scoring script finds the clip by its sheet, so nothing else needs to be registered.

## If something goes wrong

| Message | What it means |
|---|---|
| `no audio for r01` | The FLAC is not at `data/recordings/audio/r01.flac`. WAV, OGG and MP3 files work too. |
| `cannot read ...: Convert it to FLAC or WAV` | `.m4a` and `.aac` files are not supported. Convert with ffmpeg as in step 3. |
| `3 chords do not divide a bar of 4 beats evenly` | A bar can hold 1, 2 or 4 chords in 4/4 time (1 or 3 in 3/4). |
| `settings must come before the first bar line` | Move the `bpm:` and other `key: value` lines above the bars. |
| `the sheet runs ... s but the audio is ... s` | There are more bars than you played, or `bpm` or `lead_in` is wrong. |
| `unknown setting` | A typo in a setting name. The allowed ones are `title`, `group`, `split`, `bpm`, `beats_per_bar`, `lead_in` and `capo`. |
