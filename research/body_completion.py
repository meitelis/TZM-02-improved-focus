"""Inspect the actual completion callbacks passed by the movement event cases."""
import json
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from body_xrefs import BASE,instructions,dump,movwide_refs
import numpy as np

def inspect(data,model,getter,delta,refs):
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    shift=0 if model.startswith("Z_9") else -0x5914
    # The callbacks' addresses are reconstructed from the actual
    # MOVZ/MOVK instructions at the producer call, not presumed offsets.
    callbacks={}
    for op,site in ((0x27e,0x410715e8),(0x37e,0x4107166c)):
        p=site+shift
        callback=0
        count=0
        for ins in instructions(md,data,p-24,p):
            if ins.mnemonic not in ("mov","movk") or not ins.op_str.startswith("x2, #"):continue
            args=ins.op_str.split(", ")
            v=int(args[1][1:],0)
            sh=int(args[2].split("#")[1],0) if len(args)>2 else 0
            if ins.mnemonic=="mov":callback=v
            else:callback=(callback&~(0xffff<<sh))|(v<<sh)
            count+=1
        assert count==4 and BASE<=callback<BASE+len(data)
        callbacks[op]=callback
        print("CALLBACK",model,hex(op),hex(callback),flush=True)
        dump(md,data,callback,callback+0x100,model+" completion "+hex(op))
        for i in instructions(md,data,callback,callback+0x58):
            if i.mnemonic not in ("bl","b"):continue
            target=int(i.op_str.lstrip("#"),16)
            if BASE<=target<BASE+len(data) and not callback<=target<callback+0x58:
                print("COMPLETION_EDGE",model,hex(op),hex(i.address),hex(target),flush=True)
                dump(md,data,target,target+0x90,model+" completion callee "+hex(target),True)
    # Inspect the request-case common helper and the adjacent cases.
    # This reveals where the queue payload is passed, not who produced it.
    dump(md,data,0x41071598+shift,0x410716a0+shift,model+" event cases")
    # Search for pointers to the callback and the event case region.
    words=np.frombuffer(data[:len(data)//4*4],dtype="<u4")
    for p in (0x41071598+shift,0x4107161c+shift):
        needle=p.to_bytes(8,"little")
        at=data.find(needle)
        hits=[]
        while at>=0:
            hits.append(hex(at));at=data.find(needle,at+1)
        print("EVENT_CASE_POINTERS",model,hex(p),json.dumps(hits),flush=True)

    from completion_replay import replay
    replay(data,model,callbacks)

    # The producer's generic transport constructor supplies this callback.
    # Locate the result consumer which invokes the registered one-shot
    # movement callback; this is a communication result, not a sensor read.
    transport_done=getter-0xde0
    print("TRANSPORT_COMPLETION_CANDIDATE",model,hex(transport_done),flush=True)
    dump(md,data,transport_done,transport_done+0x250,model+" transport completion")
    for p in refs(transport_done)[:12]:
        dump(md,data,p-24,p+44,model+" transport completion direct caller")
