"""Run with the optional tuning environment, never import ML packages in the host."""
import json
import subprocess
import sys
from pathlib import Path


def align(model_path, path, words):
    import numpy as np
    import stable_whisper

    with Path(path).open("rb") as audio:
        pcm = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "mp3", "-i", "pipe:0",
             "-t", "1201", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
            stdin=audio, stdout=subprocess.PIPE, timeout=60, check=True).stdout
    if not pcm or len(pcm) > 1200 * 32000:
        raise ValueError("Unsupported duration")
    samples = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
    model = stable_whisper.load_faster_whisper(
        model_path, device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
    language = model.detect_language(audio=samples)[0]
    result = model.align(samples, "\n".join(words), language=language, original_split=True, verbose=None)
    if not result or any(segment.end <= segment.start for segment in result.segments):
        return []
    return [round(float(segment.start) * 1000) for segment in result.segments]


if __name__ == "__main__":
    print(json.dumps(align(sys.argv[1], sys.argv[2], json.load(sys.stdin))))
