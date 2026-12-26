// Throwaway spike: proves that C++ built with Emscripten can be called from a Vite page.
//
// The FFT below is a plain radix-2 one, written out so the spike has no dependencies.
// The real engine uses KissFFT (Day 3). What matters here is the plumbing:
// how samples get into WebAssembly memory, how the result comes back, and which
// build flags make that work.

#include <cmath>
#include <complex>
#include <cstddef>
#include <utility>
#include <vector>

#ifdef __EMSCRIPTEN__
#include <emscripten/emscripten.h>
#define SPIKE_EXPORT EMSCRIPTEN_KEEPALIVE
#else
#define SPIKE_EXPORT  // lets the same file build natively, for a quick check of the maths
#endif

namespace {

constexpr double kPi = 3.14159265358979323846;

bool is_power_of_two(int n) { return n >= 2 && (n & (n - 1)) == 0; }

// Iterative Cooley-Tukey FFT, in place. a.size() must be a power of two.
void fft_in_place(std::vector<std::complex<double>>& a) {
    const std::size_t n = a.size();

    // Reorder the input by bit-reversed index.
    for (std::size_t i = 1, j = 0; i < n; ++i) {
        std::size_t bit = n >> 1;
        for (; j & bit; bit >>= 1) {
            j ^= bit;
        }
        j ^= bit;
        if (i < j) {
            std::swap(a[i], a[j]);
        }
    }

    // Combine pairs, then pairs of pairs, and so on.
    for (std::size_t length = 2; length <= n; length <<= 1) {
        const std::size_t half = length / 2;
        for (std::size_t start = 0; start < n; start += length) {
            for (std::size_t k = 0; k < half; ++k) {
                const std::complex<double> twiddle =
                    std::polar(1.0, -2.0 * kPi * static_cast<double>(k) / static_cast<double>(length));
                const std::complex<double> even = a[start + k];
                const std::complex<double> odd = a[start + k + half] * twiddle;
                a[start + k] = even + odd;
                a[start + k + half] = even - odd;
            }
        }
    }
}

}  // namespace

extern "C" {

// Magnitude spectrum of `n` real samples (n a power of two, at least 2).
// Writes n / 2 + 1 values to `magnitudes`. Returns 0 on success, -1 on bad arguments.
SPIKE_EXPORT int fft_magnitudes(const float* samples, int n, float* magnitudes) {
    if (samples == nullptr || magnitudes == nullptr || !is_power_of_two(n)) {
        return -1;
    }
    std::vector<std::complex<double>> a(static_cast<std::size_t>(n));
    for (int i = 0; i < n; ++i) {
        a[static_cast<std::size_t>(i)] = samples[i];
    }
    fft_in_place(a);
    for (int k = 0; k <= n / 2; ++k) {
        magnitudes[k] = static_cast<float>(std::abs(a[static_cast<std::size_t>(k)]));
    }
    return 0;
}

}  // extern "C"
