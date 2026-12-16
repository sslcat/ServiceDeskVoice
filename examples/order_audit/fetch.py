"""Optional online preparation. Downloads only the four fixed model assets."""
from pathlib import Path
import hashlib
from urllib.request import urlopen

from bench import FILES, REVISION, verify


def main():
    dest = Path("local/model")
    dest.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        target = dest / name
        if target.exists():
            with target.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                    raise ValueError(f"{name} already exists with a different hash")
            continue
        url = f"https://huggingface.co/Systran/faster-whisper-tiny.en/resolve/{REVISION}/{name}"
        with urlopen(url,timeout=90) as stream:
            buf = stream.read(80_000_001)
        if len(buf)>80_000_000 or hashlib.sha256(buf).hexdigest() != digest:
            raise ValueError(f"Download failed verification for {name}")
        with target.open("xb") as handle:
            handle.write(buf)
        print("Verified",name)
    verify(dest)


if __name__ == "__main__":
    main()
