#pragma once

#include <optional>
#include <string>
#include <string_view>

namespace chordingo {

inline constexpr int kNumPitchClasses = 12;
// 12 major + 12 minor chords. The no-chord state is one more.
inline constexpr int kNumChords = 24;
inline constexpr int kNumChordStates = 25;

enum class Quality { Major, Minor, None };

// One state of the chord alphabet: a major or minor triad on one of the 12
// pitch classes (C = 0, C# = 1, ... B = 11), or "no chord".
//
// This is the label type used everywhere in the engine: chord templates, the
// Viterbi states, the .lab files the command-line tool writes, and the chords
// the app displays.
class Chord {
 public:
  // The root is reduced modulo 12, so major(12) == major(0) and major(-1) == major(11).
  static Chord major(int root);
  static Chord minor(int root);
  static Chord none();

  // State index shared by the templates and the HMM:
  //   0..11  major chords, C to B
  //   12..23 minor chords, C to B
  //   24     no chord
  static std::optional<Chord> from_index(int index);
  int index() const;

  // Harte-style label. Output always uses sharps: "C:maj", "F#:min", "N".
  std::string to_string() const;

  // Parses the same syntax. The root may be spelled with a sharp or a flat
  // ("Db:maj" is C#:maj). Anything outside the major/minor/N vocabulary,
  // including 7th chords and lower-case note names, gives std::nullopt.
  static std::optional<Chord> parse(std::string_view text);

  Quality quality() const { return quality_; }
  // Pitch class 0..11. Always 0 for the no-chord state.
  int root() const { return root_; }

  friend bool operator==(Chord a, Chord b) {
    return a.root_ == b.root_ && a.quality_ == b.quality_;
  }
  friend bool operator!=(Chord a, Chord b) { return !(a == b); }

 private:
  Chord(int root, Quality quality);

  int root_;
  Quality quality_;
};

}  // namespace chordingo
