"""Conservative estimate of one prominent, sustained pitch in a mix."""
import math


def measure_pitch(samples, rate):
    import numpy as np

    size = 2048
    hop = rate // 50
    signal = np.pad(samples, (size // 2, size // 2))
    window = np.hanning(size)
    frames = np.lib.stride_tricks.sliding_window_view(signal, size)
    output = []
    start = math.ceil(195 * size / rate)
    stop = math.floor(980 * size / rate)
    for offset in range(0, len(samples), hop * 128):
        block = frames[offset:min(offset + hop * 128, len(samples)):hop] * window
        spectra = np.abs(np.fft.rfft(block)) ** 2
        for i, spectrum in enumerate(spectra):
            if spectrum.sum() < .015:
                continue
            band = spectrum[start:stop + 1]
            k = start + int(band.argmax())
            if spectrum[k] <= max(spectrum[k - 1], spectrum[k + 1]):
                continue
            adjacent = spectrum[k - 1:k + 2].sum()
            if adjacent < .09 * spectrum[2:].sum():
                continue
            # Compare the prominent peak with the next independent peak.
            rival = max(spectrum[start:max(start, k - 2)].max(initial=0),
                        spectrum[k + 3:stop + 1].max(initial=0))
            if rival > .76 * spectrum[k]:
                continue
            left, middle, right = np.log(spectrum[k - 1:k + 2] + 1e-12)
            shift = .5 * (left - right) / (left - 2 * middle + right)
            hz = (k + shift) * rate / size
            note = round(69 + 12 * math.log2(hz / 440))
            output.append([(offset // hop + i) * 2, note])
    return output
