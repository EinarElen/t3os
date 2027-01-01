"""Update GRUB in the appended EFI System Partition of a remastered Fedora DVD."""
import struct
import subprocess
import sys
import uuid
from pathlib import Path


def efi_offset(image):
    with image.open("rb") as iso:
        iso.seek(512)
        header = iso.read(512)
        if header[:8] != b"EFI PART":
            raise ValueError("Missing GPT on the generated ISO")
        table, count, size = struct.unpack_from("<QII", header, 72)
        iso.seek(512 * table)
        for _ in range(count):
            entry = iso.read(size)
            if uuid.UUID(bytes_le=entry[:16]) == uuid.UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b"):
                return struct.unpack_from("<Q", entry, 32)[0] * 512
    raise ValueError("Missing EFI System Partition on the generated ISO")


if __name__ == "__main__":
    image, menu = map(Path, sys.argv[1:])
    device = f"{image}@@{efi_offset(image)}"
    for name in ("grub.cfg", "BOOT.conf"):
        target = f"::/EFI/BOOT/{name}"
        subprocess.run(["mcopy", "-o", "-i", device, menu, target], check=True)
        if subprocess.check_output(["mtype", "-i", device, target]) != menu.read_bytes():
            sys.exit(f"Failed to verify {target}")
