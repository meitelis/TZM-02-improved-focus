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


def counter_replay(data, model, lens_kind, frame, parser, getter, bank,
                   src, call, write, cpu, base):
    """Execute the actual field-24 gated counter; event meaning is unknown."""
    import struct
    entry, counter = ((0x41085abc,0xa048540f8) if model.startswith("Z_9")
                      else (0x41080068,0xa045b6ac0))
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    ins=list(md.disasm(data[entry-base:entry-base+0x50],entry))
    assert ins[0].mnemonic=="cmp" and ins[0].op_str=="w0, #7"
    assert ins[4].mnemonic=="bl" and int(ins[4].op_str[1:],16)==getter+0x14ec
    # Independently reconstruct the address from the four MOV/MOVK
    # instructions at entry+0x1c, rather than trusting a RAM label.
    addr=0
    for i,k in enumerate(ins[7:11]):
        assert k.mnemonic==("mov" if i==0 else "movk") and k.op_str.startswith("x8, #")
        args=k.op_str.split(", ")
        value=int(args[1][1:],0)
        shift=int(args[2].split("#")[1],0) if len(args)>2 else 0
        addr|=value<<shift
    assert addr==counter
    page=entry&~4095
    write(page,data[page-base:page-base+0x2000])
    # Explicit fixture initialization, no implied real camera state.
    write(counter-1,b"\xaa\x00\x55")
    selector=bank+4
    total=0
    try:
        for enabled in (0,1):
            p=bytearray(frame)
            p[9]=(p[9]&0x7f)|(enabled<<7)
            p[-1]=-sum(p[:-1])&255
            verify_frame(p,28)
            write(selector,struct.pack("<I",0))
            write(src,p);call(parser,src)
            write(selector,struct.pack("<I",1))
            assert call(getter+0x14ec,24)==enabled
            for event in (0,6,7,8,255):
                for old in range(256):
                    write(counter-1,bytes((0xaa,old,0x55)))
                    result=call(entry,event)
                    new=(old+1)&255 if enabled and event==7 else old
                    expected=int(enabled and event==7 and new>10)
                    assert result==expected,(model,lens_kind,enabled,event,old,result,expected)
                    assert bytes(cpu.mem_read(counter-1,3))==bytes((0xaa,new,0x55))
                    total+=1
    finally:
        write(counter-1,b"\0"*3)
        write(selector,struct.pack("<I",0))
        write(src,frame);call(parser,src)
        write(selector,struct.pack("<I",1))
    print("IDENT_FIELD24_COUNTER_PASS",model,lens_kind,total,hex(entry),hex(counter),
          "input7 gate, modulo256 count, threshold greater than10",flush=True)
