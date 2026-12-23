#include "chordingo/chord.hpp"

#include <array>

namespace chordingo {
namespace {

constexpr std::array<const char*, kNumPitchClasses> kSharpNames = {
    "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"};

int wrap_pitch_class(int value) {
  return ((value % kNumPitchClasses) + kNumPitchClasses) % kNumPitchClasses;
}

// Pitch class of a natural note letter, or -1 if the character is not A to G.
int natural_pitch_class(char letter) {
  switch (letter) {
    case 'C': return 0;
    case 'D': return 2;
    case 'E': return 4;
    case 'F': return 5;
    case 'G': return 7;
    case 'A': return 9;
    case 'B': return 11;
    default: return -1;
  }
}

}  // namespace

Chord::Chord(int root, Quality quality)
    : root_(quality == Quality::None ? 0 : wrap_pitch_class(root)), quality_(quality) {}

Chord Chord::major(int root) { return Chord(root, Quality::Major); }
Chord Chord::minor(int root) { return Chord(root, Quality::Minor); }
Chord Chord::none() { return Chord(0, Quality::None); }

std::optional<Chord> Chord::from_index(int index) {
  if (index < 0 || index >= kNumChordStates) return std::nullopt;
  if (index == kNumChords) return none();
  if (index < kNumPitchClasses) return major(index);
  return minor(index - kNumPitchClasses);
}

int Chord::index() const {
  switch (quality_) {
    case Quality::Major: return root_;
    case Quality::Minor: return kNumPitchClasses + root_;
    case Quality::None: return kNumChords;
  }
  return kNumChords;  // unreachable; keeps compilers happy
}

std::string Chord::to_string() const {
  if (quality_ == Quality::None) return "N";
  std::string label = kSharpNames[static_cast<std::size_t>(root_)];
  label += (quality_ == Quality::Major) ? ":maj" : ":min";
  return label;
}

std::optional<Chord> Chord::parse(std::string_view text) {
  if (text == "N") return none();
  if (text.empty()) return std::nullopt;

  int root = natural_pitch_class(text.front());
  if (root < 0) return std::nullopt;

  std::size_t pos = 1;
  if (pos < text.size() && text[pos] == '#') {
    ++root;
    ++pos;
  } else if (pos < text.size() && text[pos] == 'b') {
    --root;
    ++pos;
  }

  const std::string_view quality = text.substr(pos);
  if (quality == ":maj") return major(root);
  if (quality == ":min") return minor(root);
  return std::nullopt;
}

}  // namespace chordingo
