"""Sign a reviewed portable build with the release account's DPAPI key."""
import os
from pathlib import Path

import win32crypt
from Cryptodome.PublicKey import ECC
from Cryptodome.Signature import eddsa

from gomusic.update_worker import PUBLIC_KEY, verify
from scripts.windows.build_portable import OUTPUT, digest


if __name__ == "__main__":
    path = Path(os.environ["LOCALAPPDATA"]) / "GoMusicRelease/portable-ed25519.dpapi"
    key = ECC.import_key(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])
    if key.public_key() != ECC.import_key(PUBLIC_KEY):
        raise ValueError("Release key does not match pinned key")
    checksum = OUTPUT.with_suffix(".zip.sha256").read_bytes()
    if checksum != f"{digest(OUTPUT)}  {OUTPUT.name}\n".encode():
        raise ValueError("Rebuild the portable archive and checksum")
    signature = eddsa.new(key, "rfc8032").sign(checksum)
    verify(OUTPUT, checksum, signature)
    OUTPUT.with_suffix(".zip.sig").write_bytes(signature)
    print("Signed and verified", OUTPUT.name)
