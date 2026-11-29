"""Compile ARM patches from source and build an OFFLINE experimental image.

The known-good installer remains separate. This command never accesses USB.
Requires clang, ld.lld and llvm-objcopy on PATH.
"""
import argparse
from pathlib import Path
import struct
import subprocess
import tempfile
import dock
import firmware

ROOT=Path(__file__).resolve().parent
# Each patch has a fixed entry point and a disjoint, previously verified
# erased allocation. C may use a different instruction sequence.
PATCHES=(
    ("retry","asm/retry.s",0xf940,0xf980),
    ("timeout","asm/timeout.s",0xf980,0xf9c0),
    ("idle_start","asm/idle_start.s",0xf9c0,0xfa10),
    ("arrival","src/arrival.c",0xfa10,0xfc00),
)

def command(*args):
    subprocess.run([str(x) for x in args],check=True)

def compile_patches(patches=PATCHES):
    result={}
    with tempfile.TemporaryDirectory() as temporary:
        temp=Path(temporary)
        for name,source,start,end in patches:
            obj=temp/(name+".o")
            elf=temp/(name+".elf")
            binary=temp/(name+".bin")
            script=temp/(name+".ld")
            script.write_text(
                f"ENTRY({name})\nSECTIONS {{ . = {start:#x}; "
                ".text : { *(.text .text.*) *(.rodata .rodata.*) } "
                ".data : { *(.data .data.*) } "
                ".bss : { *(.bss .bss.*) *(COMMON) } "
                "/DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) } "
                'ASSERT(SIZEOF(.data) == 0, "unexpected initialized RAM") '
                'ASSERT(SIZEOF(.bss) == 0, "unexpected RAM allocation") '
                f'ASSERT(ADDR(.text) == {start:#x}, "wrong origin") '
                f'ASSERT(SIZEOF(.text) <= {end-start}, "patch exceeds allocation") }}\n'
            )
            flags=["--target=arm-none-eabi","-mcpu=cortex-m0plus","-mthumb"]
            if source.endswith(".c"):
                flags+=["-Oz","-std=c11","-Wall","-Wextra","-Werror",
                        "-ffreestanding","-fno-builtin","-fno-unwind-tables",
                        "-fno-asynchronous-unwind-tables","-fno-stack-protector",
                        "-fstack-usage"]
            command("clang",*flags,"-c",ROOT/source,"-o",obj)
            command("ld.lld","--no-undefined","-T",script,obj,"-o",elf)
            header=elf.read_bytes()
            if header[:6]!=b"\x7fELF\x01\x01" or struct.unpack_from("<I",header,24)[0]!=(start|1):
                raise ValueError(f"{name}: wrong ELF architecture or entry")
            command("llvm-objcopy","-O","binary","--only-section=.text",elf,binary)
            payload=binary.read_bytes()
            if not payload or len(payload)>end-start:
                raise ValueError(f"{name}: invalid patch size")
            result[name]=payload
            print(f"{name}: {len(payload)}/{end-start} bytes at {start:#x}")
            usage=temp/(name+".su")
            if usage.exists():
                print(usage.read_text().strip())
    return result

def source_image(backup,stock):
    prefix,known=firmware.images(backup,stock)
    out=bytearray(known["stock"])
    compiled=compile_patches()
    for name,_,start,_ in PATCHES:
        firmware.extension(out,start,compiled[name])
    firmware.replace(out,0x5db4,firmware.word(0x8931),firmware.word(0xf941))
    delta=0xf980-(0x5cc8+4)
    branch=struct.pack("<HH",0xf000|(delta>>12),0xf800|((delta>>1)&0x7ff))
    firmware.replace(out,0x5cc8,bytes.fromhex("094b9847"),branch)
    firmware.replace(out,0x549e,bytes.fromhex("074b9847"),bytes.fromhex("0af08ffa"))
    firmware.replace(out,0x5db8,firmware.word(0x8a09),firmware.word(0xfa11))
    image=bytes(out)
    # No modifications outside the four literal/branch hooks and code slots.
    allowed=set()
    for start,length in [(0x5db4,4),(0x5cc8,4),(0x549e,4),(0x5db8,4)]+[
            (start,len(compiled[name])) for name,_,start,_ in PATCHES]:
        allowed.update(range(start-dock.APP,start-dock.APP+length))
    if len(image)!=len(known["stock"]) or any(i not in allowed for i,(a,b) in enumerate(zip(image,known["stock"])) if a!=b):
        raise ValueError("Unexpected change outside patch allocations")
    return prefix,image

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup",type=Path,required=True)
    parser.add_argument("--stock",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    _,image=source_image(args.backup,args.stock)
    with args.output.open("xb") as file:
        file.write(image)
    print("Source-built application SHA-256:",dock.digest(image))
    print("Offline application image, not a vendor updater binary; do not flash.")

if __name__=="__main__":
    main()
