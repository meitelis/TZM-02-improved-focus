"""Rebuild local TZM-02 evidence from the six hash-pinned inputs."""
import argparse
import csv
import hashlib
import json
import struct
import tempfile
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import capstone as cs
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC

ROOT = Path(__file__).resolve().parent
BASE = 0x5000
VERSIONS = ("1.1.0", "1.2.0", "1.3.0")
IRQ = {5: "NVMCTRL", 6: "DMAC", 10: "SERCOM1", 15: "TCC0",
       16: "TCC1", 19: "TC4", 20: "TC5"}
decode = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
decode.detail = True


def sha(data):
    return hashlib.sha256(data).hexdigest()


def word(data, va):
    return struct.unpack_from("<I", data, va - BASE)[0]


def literal(data, ins):
    if ins.mnemonic == "ldr" and len(ins.operands) == 2:
        source = ins.operands[1]
        if source.type == ARM_OP_MEM and source.mem.base == ARM_REG_PC:
            address = ((ins.address + 4) & ~3) + source.mem.disp
            if BASE <= address <= BASE + len(data) - 4:
                return address, word(data, address)
    return None


def rows(path, header, values):
    with path.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(values)


def routine(data, start, limit):
    """Traverse immediate branches. Stop at unresolved PC writes."""
    pending = [start]
    seen = {}
    calls = set()
    stops = []
    while pending:
        pc = pending.pop()
        previous = None
        while BASE + 0xb4 <= pc < limit and pc not in seen:
            ins = next(decode.disasm(data[pc-BASE:pc-BASE+4], pc, 1), None)
            if ins is None:
                stops.append((pc, "decode"))
                break
            seen[pc] = ins
            name = ins.mnemonic
            target = ins.operands[-1].imm if ins.operands and ins.operands[-1].type == ARM_OP_IMM else None
            if name == "bl":
                calls.add(target)
                # Thumb switch helpers consume in-line data using LR.
                if data[target-BASE:target-BASE+2] == b"\x03\xb4" and b"\x9e\x46" in data[target-BASE:target-BASE+28]:
                    stops.append((pc, "possible inline switch"))
                    break
            elif name == "blx":
                ref = literal(data, previous) if previous else None
                if ref and previous.operands[0].reg == ins.operands[0].reg and ref[1] & 1:
                    calls.add(ref[1] - 1)
                else:
                    stops.append((pc, "indirect call"))
            elif ins.group(cs.CS_GRP_JUMP) and target is not None:
                pending.append(target)
                if name == "b":
                    break
            elif name == "bx" or (name == "pop" and "pc" in ins.op_str) or ins.op_str.startswith("pc,"):
                if name != "pop" and ins.op_str != "lr":
                    stops.append((pc, "indirect control flow"))
                break
            previous = ins
            pc += ins.size
    return seen, calls, stops


def examine(data, version, out):
    table = struct.unpack_from("<44I", data)
    reset = table[1] - 1
    reset_instructions = list(decode.disasm(data[reset-BASE:reset-BASE+0x90], reset))
    reset_refs = [ref[1] for i in reset_instructions if (ref := literal(data, i))]
    init, ram, _, _, end_init, bss, end_bss, scb, vtor = reset_refs[:9]
    assert ram == 0x20000000 and bss == end_init and scb == 0xe000ed00 and vtor == BASE
    assert init + end_init - ram == BASE + len(data)
    origins = defaultdict(set)
    # Callback registrations in the hash-pinned builds. These two leaf
    # routines lack the prologues used by the general seed heuristic.
    callbacks = (0x5dc0, 0x5dd0) if version == "1.3.0" else (0x5d94, 0x5da4)
    for addr in callbacks:
        origins[addr].add("reviewed callback registration")
    for idx, pointer in enumerate(table[1:], 1):
        if pointer:
            origins[pointer-1].add("vector")
    # Additional seeds require an aligned word and a plausible entry instruction.
    for off in range(0, len(data)-3, 4):
        target = word(data, BASE+off) - 1
        if BASE+0xb4 <= target < init and target % 2 == 0:
            first = data[target-BASE:target-BASE+2]
            if first[1] == 0xb5 or first == b"\x70\x47":
                origins[target].add("pointer+prologue")
    functions = {}
    pending = sorted(origins)
    unresolved = []
    while pending:
        entry = pending.pop()
        if entry in functions:
            continue
        body, calls, gaps = routine(data, entry, init)
        functions[entry] = body
        unresolved.extend((hex(entry),hex(addr),why) for addr,why in gaps)
        for callee in calls:
            if callee is not None and BASE+0xb4 <= callee < init and callee % 2 == 0:
                origins[callee].add("call")
                if callee not in functions:
                    pending.append(callee)
    listing = []
    refs = []
    for entry, body in sorted(functions.items()):
        for addr, ins in sorted(body.items()):
            ref = literal(data, ins)
            listing.append((hex(entry),"+".join(sorted(origins[entry])),hex(addr),ins.bytes.hex(),ins.mnemonic,ins.op_str))
            if ref:
                refs.append((hex(entry),hex(addr),hex(ref[0]),hex(ref[1])))
    rows(out / f"{version}-code.csv", ("entry","seed","va","bytes","mnemonic","operands"),listing)
    rows(out / f"{version}-literals.csv", ("entry","instruction","pool_address","word"), refs)
    rows(out / f"{version}-unresolved.csv", ("entry","va","reason"),sorted(unresolved))
    irq = {IRQ.get(n-16, "reset" if n == 1 else str(n)):hex(p-1)
           for n,p in enumerate(table) if n and p and p != table[2]}
    info = dict(bytes=len(data), sha256=sha(data), base=hex(BASE), end_exclusive=hex(BASE+len(data)),
                initial_sp=hex(table[0]), reset=hex(reset), default=hex(table[2]-1),
                data_load=hex(init), data_start=hex(ram), data_end=hex(end_init),
                bss_end=hex(end_bss), active_vectors=irq,
                trailing_zero_bytes=len(data)-len(data.rstrip(b"\0")),
                last_word_le=hex(word(data,BASE+len(data)-4)),
                crc32_ieee_excluding_last_word=hex(zlib.crc32(data[:-4])),
                sum32_bytes_excluding_last_word=hex(sum(data[:-4]) & 0xffffffff),
                candidate_entries=len(functions),
                distinct_decoded_addresses=len({pc for body in functions.values() for pc in body}))
    return info, functions


def normalized(body):
    indexes = {a:i for i,a in enumerate(sorted(body))}
    result = []
    for a,ins in sorted(body.items()):
        op = ins.op_str
        if ins.mnemonic == "bl":
            op = "<callee>"
        elif ins.group(cs.CS_GRP_JUMP) and ins.operands[-1].type == ARM_OP_IMM:
            op = "block " + str(indexes.get(ins.operands[-1].imm, "outside"))
        elif ins.mnemonic == "ldr" and "[pc" in op:
            op = op.split(",")[0] + ", <literal>"
        result.append((ins.mnemonic,op))
    return tuple(result)


def compare(old, new, out):
    def index(fns, key):
        result = defaultdict(list)
        for addr,body in fns.items():
            result[key(body)].append(addr)
        return result

    def raw(body):
        return b"".join(bytes(body[pc].bytes) for pc in sorted(body))
    pairs = {}
    remaining = dict(new)
    for key,label in [(raw,"instruction bytes"),(normalized,"normalized instructions")]:
        left = index({a:b for a,b in old.items() if a not in pairs}, key)
        right = index(remaining,key)
        for signature, before in left.items():
            after = right.get(signature, [])
            if len(before) == len(after) == 1:
                pairs[before[0]] = (after[0],label)
                del remaining[after[0]]
    # Same roles established from dispatch, data flow and call sites.
    # Separate these from automatic signature matches.
    for before, after in ((0x55e4, 0x55e4), (0x8794, 0x8804)):
        if before not in pairs and after in remaining:
            pairs[before] = (after, "reviewed changed routine")
            del remaining[after]
    values = [(hex(a),hex(b),label,len(old[a]),len(new[b])) for a,(b,label) in sorted(pairs.items())]
    values += [(hex(a),"","unpaired",len(old[a]),"") for a in sorted(set(old)-pairs.keys())]
    values += [("",hex(b),"unpaired","",len(new[b])) for b in sorted(remaining)]
    rows(out/"1.2.0-to-1.3.0-functions.csv",("old","new","basis","old_instructions","new_instructions"),values)
    return dict(Counter(label for b,label in pairs.values()))


def run(source, destination):
    if cs.__version__ != "5.0.6":
        raise ValueError("Use Capstone 5.0.6 to reproduce the listings.")
    if source == destination or source in destination.parents or destination.exists():
        raise ValueError("Choose a new report directory outside the source directory.")
    files = {}
    for line in (ROOT/"SHA256SUMS").read_text("ascii").splitlines():
        digest, name = line.split("  ")
        data = (source/name).read_bytes()
        if sha(data) != digest:
            raise ValueError(f"Input hash mismatch for {name}")
        files[name] = data
    images = []
    functions = []
    report = {}
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        out = Path(staging)/"report"
        out.mkdir()
        for v in VERSIONS:
            name = "TZM-02-VER-" + v.replace(".","-")
            data = files[name+".bin"]
            info, fns = examine(data,v,out)
            report[v] = dict(info, release_note=files[name+".txt"].decode("gbk"))
            images.append(data)
            functions.append(fns)
        a,b,c = images
        report["1.1.0-to-1.2.0"] = [(hex(i),hex(x),hex(y)) for i,(x,y) in enumerate(zip(a,b,strict=True)) if x != y]
        report["1.2.0-to-1.3.0"] = compare(functions[1],functions[2],out)
        # Compare the equally sized runtime data at its SRAM address.
        start_old = int(report["1.2.0"]["data_load"],16)-BASE
        start_new = int(report["1.3.0"]["data_load"],16)-BASE
        rows(out/"initialized-data-diff.csv",("sram","old_flash","new_flash","old","new"),
             ((hex(0x20000000+i),hex(BASE+start_old+i),hex(BASE+start_new+i),hex(x),hex(y))
              for i,(x,y) in enumerate(zip(b[start_old:],c[start_new:],strict=True)) if x!=y))
        (out/"summary.json").write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
        out.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("originals",type=Path)
    parser.add_argument("new_report_directory",type=Path)
    args = parser.parse_args()
    run(args.originals.resolve(),args.new_report_directory.resolve())
    print(f"Verified six input hashes. Wrote {args.new_report_directory.resolve()}")
