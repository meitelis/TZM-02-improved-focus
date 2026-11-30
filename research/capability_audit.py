"""Read-only capability consumer candidates and full-byte replay checks.

A static direct call is not a reachable camera event. A decoded numeric
field is not a feature name. Keep these distinctions in the output.
"""
import json
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

IDS = tuple(range(24,36)) + tuple(range(51,56))


def predicted(frame):
    # Candidate model from the previous single-bit differential sweep.
    a,b,c,d = frame[9:13]
    return {24:(a>>7)&1,25:(a>>4)&1,26:(a>>2)&1,27:(a>>1)&1,
            28:(b>>4)&1,29:(b>>3)&1,30:(b>>2)&1,31:int(bool(b&3)),
            32:c>>4,33:(c>>1)&1,34:(d>>1)&1,35:d&1,
            51:a,52:b,53:c,54:d,55:d}


def verify_frame(frame, length):
    assert len(frame)==length and frame[0]==0x55 and sum(frame)%256==0


def sweep(model, lens_kind, frame, parser, getter, bank, src, call, write, cpu):
    """Exercise the actual parser and getter, not just direct RAM edits."""
    import struct
    selector=bank+4
    field_get=getter+0x14ec
    obj_id=1 if lens_kind==1 else 11
    mismatches=[]
    total=0
    # Exhaust each byte in isolation, then stress multi-byte combinations.
    values=[(i,v) for i in range(9,13) for v in range(256)]
    patterns=[]
    for i,v in values:
        p=bytearray(frame)
        p[i]=v
        patterns.append(p)
    for combination in ((0,0,0,0),(255,255,255,255),(85,170,85,170),
                        (170,85,170,85),(129,3,242,3)):
        p=bytearray(frame)
        p[9:13]=bytes(combination)
        patterns.append(p)
    try:
        for p in patterns:
            p[-1]=-sum(p[:-1])&255
            verify_frame(p,28)
            write(selector,struct.pack("<I",0))
            inactive=call(getter,obj_id)
            active=call(getter+0x39c,obj_id)
            assert inactive and active and inactive!=active
            old=bytes(cpu.mem_read(active,18))
            write(src,p)
            call(parser,src)
            assert bytes(cpu.mem_read(active,18))==old
            assert bytes(cpu.mem_read(inactive+14,4))==p[9:13]
            write(selector,struct.pack("<I",1))
            assert call(getter+0x39c,obj_id)==inactive
            actual={i:call(field_get,i) for i in IDS}
            expected=predicted(p)
            diff={i:[expected[i],actual[i]] for i in IDS if expected[i]!=actual[i]}
            if diff:mismatches.append([p[9:13].hex(),diff])
            total+=1
    finally:
        # Restore the original identification bytes and selector so this
        # analysis does not affect the rest of the replay fixture.
        write(selector,struct.pack("<I",0))
        write(src,frame)
        call(parser,src)
        write(selector,struct.pack("<I",1))
    print("IDENT_FULL_BYTE_SWEEP",model,lens_kind,total,
          "counterexamples",len(mismatches),json.dumps(mismatches[:20]),flush=True)
    # Counterexamples disprove the candidate model rather than silently
    # being counted as passes. This is intentionally a regression gate.
    assert not mismatches,(model,lens_kind,mismatches[:10])


def consumers(data, model, field_get, refs, base):
    """Find immediate argument + direct branch pairs; no guessed backward slice."""
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    counts={i:0 for i in IDS}
    all_refs=refs(field_get)
    for address in all_refs:
        off=address-base
        if off<4 or off+12>len(data):continue
        ins=list(md.disasm(data[off-4:off+12],address-4))
        if len(ins)<2 or ins[0].address!=address-4 or ins[1].address!=address:continue
        a,b=ins[:2]
        if b.mnemonic not in ("bl","b") or b.op_str!="#"+hex(field_get):continue
        if a.mnemonic!="mov" or not a.op_str.startswith(("w0, #","x0, #")):continue
        try: field_id=int(a.op_str.split("#",1)[1],0)
        except ValueError:continue
        if field_id not in counts:continue
        counts[field_id]+=1
        # Tail branches have no local return consumer. Following bytes
        # after a BL are context only, not a proven data-flow chain.
        after=[(k.mnemonic,k.op_str) for k in ins[2:]] if b.mnemonic=="bl" else []
        print("IDENT_CONSUMER_CANDIDATE",model,field_id,hex(address),
              b.mnemonic,json.dumps(after),flush=True)
        # Bounded disassembly for the candidate, including the branch
        # neighborhood. Do not mistake neighboring routines for the same
        # function; this is a window, not a recovered CFG.
        start=max(0,off-32);end=min(len(data),off+100)
        for k in md.disasm(data[start:end],base+start):
            print("IDENT_CONSUMER_ASM",model,field_id,hex(address),hex(k.address),k.mnemonic,k.op_str,flush=True)
    print("IDENT_CONSUMER_COUNTS",model,len(all_refs),json.dumps(counts),flush=True)
