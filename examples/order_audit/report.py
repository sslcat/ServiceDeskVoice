"""Build the browser comparison with validated local data and no remote assets."""
import json
from pathlib import Path
import sys
import hashlib
from scipy.io.wavfile import read
from verify import validate


def build(source):
    data = json.loads(source.read_text(encoding="utf-8"))
    validate(data)
    rows = data["rows"]
    packed = json.dumps(rows, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = Path("report.html").read_text(encoding="utf-8")
    assert template.count("/*ROWS*/") == 1
    out = Path("local")
    out.mkdir(exist_ok=True)
    has_audio = source.resolve() == (out / "run.json").resolve() and all(
        (out / "audio" / (r["pair"] + ".wav")).is_file() for r in rows)
    if has_audio:
        for r in rows:
            if r["mode"] != "plain":
                continue
            hz, clip = read(out / "audio" / (r["pair"] + ".wav"))
            if hz != data["metadata"]["sample_rate"] or hashlib.sha256(clip.tobytes()).hexdigest()!=r["pcm"]:
                raise ValueError("Stale audio for " + r["pair"])
    target = out / "index.html"
    target.write_text(template.replace("/*AUDIO*/",json.dumps(has_audio)).replace("/*ROWS*/",packed),
                      encoding="utf-8")
    print(f"Validated {len(rows)} decodes. Open {target}, local audio {'on' if has_audio else 'off'}.")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv)>1 else Path("results/run.json"))
