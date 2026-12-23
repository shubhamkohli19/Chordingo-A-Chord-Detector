cmake_minimum_required(VERSION 3.20)

project(chordingo VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(CHORDINGO_BUILD_TESTS "Build the engine unit tests" ON)
option(CHORDINGO_WARNINGS_AS_ERRORS "Treat compiler warnings as errors (used in CI)" OFF)
option(CHORDINGO_SANITIZE "Build with AddressSanitizer and UndefinedBehaviorSanitizer (GCC/Clang only)" OFF)

# Sanitizer flags go in before any target exists, so they also cover GoogleTest.
if(CHORDINGO_SANITIZE)
  if(MSVC)
    message(FATAL_ERROR "CHORDINGO_SANITIZE is only supported with GCC or Clang")
  endif()
  add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer)
  add_link_options(-fsanitize=address,undefined)
endif()

# Applies the project's warning flags to one of our own targets (not to third-party code).
function(chordingo_enable_warnings target)
  if(MSVC)
    target_compile_options(${target} PRIVATE /W4 /permissive-)
    if(CHORDINGO_WARNINGS_AS_ERRORS)
      target_compile_options(${target} PRIVATE /WX)
    endif()
  else()
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic)
    if(CHORDINGO_WARNINGS_AS_ERRORS)
      target_compile_options(${target} PRIVATE -Werror)
    endif()
  endif()
endfunction()

if(CHORDINGO_BUILD_TESTS)
  enable_testing()
endif()

add_subdirectory(engine)
