include(FetchContent)

# CMake 3.24+: use the extraction time as the file timestamp (avoids a warning).
if(POLICY CMP0135)
  cmake_policy(SET CMP0135 NEW)
endif()

# GoogleTest is downloaded at configure time. To build offline, point CMake at a
# local copy, for example:
#   cmake -S . -B build -DFETCHCONTENT_SOURCE_DIR_GOOGLETEST=/usr/src/googletest
FetchContent_Declare(
  googletest
  URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
)
set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)  # needed on Windows (MSVC)
set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
FetchContent_MakeAvailable(googletest)

# Treat GoogleTest's headers as system headers, so our strict warning flags
# (-Wpedantic, -Werror) only apply to our own code.
foreach(gtest_target gtest gtest_main)
  get_target_property(gtest_includes ${gtest_target} INTERFACE_INCLUDE_DIRECTORIES)
  set_target_properties(${gtest_target} PROPERTIES INTERFACE_SYSTEM_INCLUDE_DIRECTORIES "${gtest_includes}")
endforeach()

add_executable(chordingo_engine_tests
  chord_test.cpp
)
target_link_libraries(chordingo_engine_tests PRIVATE chordingo_engine GTest::gtest_main)
chordingo_enable_warnings(chordingo_engine_tests)

include(GoogleTest)
gtest_discover_tests(chordingo_engine_tests)
