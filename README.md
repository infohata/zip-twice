# Why can't you keep zipping a ZIP?

An interactive explainer answering [Jennifer's question on X](https://x.com/xianghu73574129/status/2138333508343156831). Open `index.html` in a browser. The page is self-contained, with all measurement data embedded, and can be served as a static site.

## Files

- `index.html`: explanations, LZ77 animation, measured charts, byte histograms, pigeonhole demo, and a live toy compressor.
- `data.json`: exact byte sizes, histograms, entropy, input checksums, and tool versions.
- `measure.py`: downloads the public inputs and repeats the compression experiment.
- `build.py`: refreshes the data embedded in `index.html` from `data.json`.
- `render_video.py`: renders the 24-second video from `data.json`.
- `clip.mp4`, `clip-mid.png`: H.264 video (1280×720, no audio) and a frame from its midpoint.

## Reproduce

Tested on Linux with Python 3.13, NumPy, Pillow, gzip, xz, libzstd, and FFmpeg. Running `measure.py` overwrites `data.json`.

```sh
python3 measure.py
python3 build.py
python3 render_video.py
```

The inputs are five Project Gutenberg books, IANA's port registry converted to JSON, and 3,000,000 bytes from `/dev/urandom`. Each round compresses the complete output of the previous round. Every round is decompressed and checked against its input.

The `zip` and `zstd` command-line tools were not installed during the recorded run, so ZIP uses Python's `zipfile` (DEFLATE, level 6) and Zstandard uses libzstd through ctypes (level 3). gzip uses `gzip -n -6 -c`; xz uses `xz -6 -T1 -c`.

Public input files can change over time, and a new random input will differ. Compare the recorded SHA-256 checksums in `data.json`. To reuse a saved random file, run `python3 measure.py --reuse-random /path/to/random.bin`.

Measured on 2026-12-31 (Europe/Warsaw) with Python 3.13.5 zipfile / zlib 1.3.1, gzip 1.13, xz 5.8.1, and libzstd 1.5.7.
