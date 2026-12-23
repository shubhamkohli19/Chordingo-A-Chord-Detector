add_library(chordingo_engine STATIC
  src/chord.cpp
)
target_include_directories(chordingo_engine PUBLIC include)
target_compile_features(chordingo_engine PUBLIC cxx_std_17)
chordingo_enable_warnings(chordingo_engine)

if(CHORDINGO_BUILD_TESTS)
  add_subdirectory(tests)
endif()
