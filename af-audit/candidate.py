"""Build the local-feedback experiment in memory from an exact v1.3.0 image."""
from hashlib import sha256
from pathlib import Path
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB

STOCK = "b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e"
EXPECTED = "ef5ead6961221082f1ddf536c51ea751da6c472d1d431eda705fa852b29a26f7"
SECTIONS = (("gated_sample.s",0x5c74,0x5cf8),("target_start.s",0x8a48,0x8a94))


def build(stock):
    if len(stock) != 20500 or sha256(stock).hexdigest() != STOCK:
        raise ValueError("Requires exact official TZM-02 v1.3.0")
    result = bytearray(stock)
    assembler = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    for name, start, end in SECTIONS:
        source = Path(__file__).with_name(name).read_text(encoding="ascii")
        source = "\n".join(line.split("@", 1)[0] for line in source.splitlines())
        code, _ = assembler.asm(source, addr=start, as_bytes=True)
        if len(code) != end - start:
            raise ValueError(f"Unexpected extent for {name}")
        result[start - 0x5000:end - 0x5000] = code
    image = bytes(result)
    if sha256(image).hexdigest() != EXPECTED:
        raise ValueError("Unexpected assembled image")
    return image
