#include "chordingo/chord.hpp"

#include <gtest/gtest.h>

#include <set>
#include <string>

using chordingo::Chord;
using chordingo::kNumChords;
using chordingo::kNumChordStates;
using chordingo::Quality;

TEST(Chord, FormatsLabelsWithSharps) {
  EXPECT_EQ(Chord::major(0).to_string(), "C:maj");
  EXPECT_EQ(Chord::major(1).to_string(), "C#:maj");
  EXPECT_EQ(Chord::minor(9).to_string(), "A:min");
  EXPECT_EQ(Chord::minor(6).to_string(), "F#:min");
  EXPECT_EQ(Chord::none().to_string(), "N");
}

TEST(Chord, RootIsReducedModuloTwelve) {
  EXPECT_EQ(Chord::major(12), Chord::major(0));
  EXPECT_EQ(Chord::major(-1), Chord::major(11));
  EXPECT_EQ(Chord::minor(25), Chord::minor(1));
}

TEST(Chord, IndexLayoutMatchesTheTemplateOrder) {
  EXPECT_EQ(Chord::major(0).index(), 0);
  EXPECT_EQ(Chord::major(11).index(), 11);
  EXPECT_EQ(Chord::minor(0).index(), 12);
  EXPECT_EQ(Chord::minor(11).index(), 23);
  EXPECT_EQ(Chord::none().index(), 24);
}

TEST(Chord, EveryStateRoundTripsThroughIndexAndLabel) {
  std::set<std::string> labels;
  for (int i = 0; i < kNumChordStates; ++i) {
    const auto chord = Chord::from_index(i);
    ASSERT_TRUE(chord.has_value()) << "index " << i;
    EXPECT_EQ(chord->index(), i);

    const auto reparsed = Chord::parse(chord->to_string());
    ASSERT_TRUE(reparsed.has_value()) << chord->to_string();
    EXPECT_EQ(*reparsed, *chord);

    labels.insert(chord->to_string());
  }
  EXPECT_EQ(labels.size(), static_cast<std::size_t>(kNumChordStates));
  EXPECT_EQ(kNumChordStates, kNumChords + 1);
}

TEST(Chord, FromIndexRejectsOutOfRangeValues) {
  EXPECT_FALSE(Chord::from_index(-1).has_value());
  EXPECT_FALSE(Chord::from_index(kNumChordStates).has_value());
  EXPECT_FALSE(Chord::from_index(1000).has_value());
}

TEST(Chord, ParseAcceptsFlatsAndSharps) {
  EXPECT_EQ(Chord::parse("Db:maj"), Chord::major(1));
  EXPECT_EQ(Chord::parse("C#:maj"), Chord::major(1));
  EXPECT_EQ(Chord::parse("Bb:min"), Chord::minor(10));
  EXPECT_EQ(Chord::parse("A#:min"), Chord::minor(10));
  // Spellings that wrap around the octave.
  EXPECT_EQ(Chord::parse("Cb:maj"), Chord::major(11));
  EXPECT_EQ(Chord::parse("B#:min"), Chord::minor(0));
  EXPECT_EQ(Chord::parse("E#:maj"), Chord::major(5));
  EXPECT_EQ(Chord::parse("Fb:maj"), Chord::major(4));
}

TEST(Chord, ParseRejectsAnythingOutsideTheVocabulary) {
  const char* bad[] = {"",        "C",       "C:",     "C:7",    "C:maj7", "C:min7",
                       "C:sus4",  "c:maj",   "H:maj",  "C:MAJ",  "C#b:maj", "N:maj",
                       "n",       " C:maj",  "C:maj ", "C:maj/E"};
  for (const char* text : bad) {
    EXPECT_FALSE(Chord::parse(text).has_value()) << "'" << text << "'";
  }
}

TEST(Chord, NoChordHasNoRoot) {
  EXPECT_EQ(Chord::none(), Chord::none());
  EXPECT_EQ(Chord::none().quality(), Quality::None);
  EXPECT_EQ(Chord::none().root(), 0);
  EXPECT_NE(Chord::none(), Chord::major(0));
  EXPECT_NE(Chord::major(0), Chord::minor(0));
}
