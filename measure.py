#!/usr/bin/env python3
"""Reproduce the repeated-compression experiment. Run: python3 measure.py"""
import argparse, csv, ctypes as c, hashlib, io, json, math, platform, subprocess
import tempfile, urllib.request, zipfile, zlib
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
ROUNDS = 8
BOOKS = [(2600, "War and Peace"), (1342, "Pride and Prejudice"), (1661, "The Adventures of Sherlock Holmes"), (84, "Frankenstein"), (2701, "Moby-Dick")]

lib = c.CDLL("libzstd.so.1")
lib.ZSTD_versionNumber.restype = c.c_uint
lib.ZSTD_compressBound.argtypes = [c.c_size_t]
lib.ZSTD_compressBound.restype = c.c_size_t
lib.ZSTD_compress.argtypes = [c.c_void_p, c.c_size_t, c.c_void_p, c.c_size_t, c.c_int]
lib.ZSTD_compress.restype = c.c_size_t
lib.ZSTD_getFrameContentSize.argtypes = [c.c_void_p, c.c_size_t]
lib.ZSTD_getFrameContentSize.restype = c.c_ulonglong
lib.ZSTD_decompress.argtypes = [c.c_void_p, c.c_size_t, c.c_void_p, c.c_size_t]
lib.ZSTD_decompress.restype = c.c_size_t
lib.ZSTD_isError.argtypes = [c.c_size_t]
lib.ZSTD_isError.restype = c.c_uint

def checked(n):
    if lib.ZSTD_isError(n):
        raise RuntimeError("libzstd error")
    return n

COMMANDS = {
    "zip": "Python zipfile: ZipFile.writestr(info, data), ZIP_DEFLATED, compresslevel=6",
    "gzip": "gzip -n -6 -c",
    "xz": "xz -6 -T1 -c",
    "zstd": "libzstd: ZSTD_compress(dst, capacity, src, size, 3)",
}

def compress(tool, data):
    if tool == "zip":
        b = io.BytesIO()
        info = zipfile.ZipInfo("data.bin", date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        with zipfile.ZipFile(b, "w") as z:
            z.writestr(info, data, compresslevel=6)
        return b.getvalue()
    if tool == "gzip":
        return subprocess.run(["gzip", "-n", "-6", "-c"], input=data, stdout=subprocess.PIPE, check=True).stdout
    if tool == "xz":
        return subprocess.run(["xz", "-6", "-T1", "-c"], input=data, stdout=subprocess.PIPE, check=True).stdout
    if tool == "zstd":
        cap = lib.ZSTD_compressBound(len(data))
        dst = c.create_string_buffer(cap)
        n = checked(lib.ZSTD_compress(dst, cap, data, len(data), 3))
        return dst.raw[:n]
    raise ValueError(tool)

def decompress(tool, data):
    if tool == "zip":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return z.read("data.bin")
    if tool in ("gzip", "xz"):
        return subprocess.run([tool, "-d", "-c"], input=data, stdout=subprocess.PIPE, check=True).stdout
    cap = lib.ZSTD_getFrameContentSize(data, len(data))
    dst = c.create_string_buffer(cap)
    n = checked(lib.ZSTD_decompress(dst, cap, data, len(data)))
    return dst.raw[:n]

def stats(data):
    h = np.bincount(np.frombuffer(data, dtype=np.uint8), minlength=256)
    n = len(data)
    entropy = -sum((int(k) / n) * math.log2(int(k) / n) for k in h if k) if n else 0.0
    return {"size": n, "entropy": entropy, "distinct": int(np.count_nonzero(h))}

def run_one(args):
    name, path, tool = args
    original = Path(path).read_bytes()
    data = original
    rounds = [{**stats(data), "histogram": np.bincount(np.frombuffer(data, dtype=np.uint8), minlength=256).tolist()}]
    for r in range(1, ROUNDS + 1):
        prev = data
        data = compress(tool, data)
        assert decompress(tool, data) == prev, (name, tool, r)
        item = stats(data)
        item["delta"] = len(data) - len(prev)
        item["sha256"] = hashlib.sha256(data).hexdigest()
        if r <= 2:
            item["histogram"] = np.bincount(np.frombuffer(data, dtype=np.uint8), minlength=256).tolist()
        if r == 1:
            item["head_hex"] = [f"{b:02x}" for b in data[:32]]
        rounds.append(item)
    print(f"{name:7} {tool:5} " + " ".join(str(x["size"]) for x in rounds), flush=True)
    return name, tool, rounds

def version(*cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True).stdout.splitlines()[0]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse-random", type=Path, help="Reuse a saved random input; otherwise read /dev/urandom")
    args = ap.parse_args()
    datasets, inputs = {}, {}
    with tempfile.TemporaryDirectory(prefix="zip-twice-") as tmp:
        tmp = Path(tmp)
        parts, books = [], []
        for bid, title in BOOKS:
            url = f"https://www.gutenberg.org/cache/epub/{bid}/pg{bid}.txt"
            with urllib.request.urlopen(url, timeout=60) as r:
                raw = r.read()
            parts.append(raw)
            books.append({"title": title, "url": url, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
        inputs["books"] = b"".join(parts)
        datasets["books"] = {"label": "Five Project Gutenberg books", "description": "Five complete plain-text eBooks, concatenated without changes.", "sources": books}

        iana = "https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.csv"
        with urllib.request.urlopen(iana, timeout=60) as r:
            raw_csv = r.read()
        records = [
            {"service": row["Service Name"], "port": row["Port Number"], "transport": row["Transport Protocol"], "description": row["Description"]}
            for row in csv.DictReader(io.StringIO(raw_csv.decode("utf-8")))
        ]
        inputs["json"] = (json.dumps(records, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        datasets["json"] = {"label": "IANA port registry as JSON", "description": "IANA's service-name and port-number registry, four columns converted to indented JSON.", "url": iana, "source_sha256": hashlib.sha256(raw_csv).hexdigest()}

        with open("/dev/urandom", "rb") as f:
            inputs["random"] = args.reuse_random.read_bytes() if args.reuse_random else f.read(3_000_000)
        datasets["random"] = {"label": "Random bytes", "description": "Bytes read from Linux /dev/urandom. A new run draws different random bytes."}

        for name, data in inputs.items():
            datasets[name].update(size=len(data), sha256=hashlib.sha256(data).hexdigest(), results={})
            (tmp / name).write_bytes(data)

        jobs = [(name, str(tmp / name), tool) for name in inputs for tool in COMMANDS]
        with ProcessPoolExecutor(max_workers=8) as pool:
            for name, tool, rounds in pool.map(run_one, jobs):
                datasets[name]["results"][tool] = rounds

    zv = lib.ZSTD_versionNumber()
    result = {
        "measured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "versions": {
            "zip": f"Python {platform.python_version()} zipfile, zlib {zlib.ZLIB_RUNTIME_VERSION}",
            "gzip": version("gzip", "--version"),
            "xz": version("xz", "--version"),
            "zstd": f"libzstd {zv // 10000}.{zv // 100 % 100}.{zv % 100}",
        },
        "commands": COMMANDS,
        "rounds": ROUNDS,
        "round_trip_verified": True,
        "datasets": datasets,
    }
    (ROOT / "data.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
