"""Decode new and previous Early2 journal rows without changing either."""
import struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"early2"))
from journal import decode as old_decode,SIZE,START
MAGIC=0x31474e54
HEADER=struct.Struct("<II4H")
EVENT=struct.Struct("<18s14s4H")
def decode(data):
    if len(data)!=SIZE:raise ValueError("expected complete 32 KiB journal")
    rows={r["row"]:r for r in old_decode(data)}
    for index in range(SIZE//256):
        block=data[index*256:(index+1)*256]
        magic,digest,seq,session,count,omitted=HEADER.unpack_from(block)
        if magic!=MAGIC:continue
        h=2166136261
        for i,(word,) in enumerate(struct.iter_unpack("<I",block)):
            if i!=1:h=((h^word)*16777619)&0xffffffff
        if digest!=h or seq!=index or not 1<=session<=seq+1 or not 1<=count<=6:
            rows[index]={"row":index,"status":"incomplete_or_unknown"}
            continue
        events=[]
        for i in range(count):
            rx,tx,n,meta,pos,target=EVENT.unpack_from(block,HEADER.size+EVENT.size*i)
            valid_header=rx[0]==0x55 and rx[2] in (1,2) and sum(rx[:8])%256==0
            op,words=struct.unpack_from("<HH",rx,3)
            events.append(dict(rx_snapshot=rx[:8 if valid_header else min(meta>>11,18)].hex(),
                opcode=hex(op) if valid_header else None,
                header_data_length=words*2+2 if valid_header else None,
                mode_before=meta>>11,phase=meta&2047,measured=pos,target=target,
                staged_length=n,staged_prefix=tx[:min(n,14)].hex()))
        rows[index]=dict(row=index,session=session,status="negotiation",omitted=omitted,events=events)
    return list(rows.values())
if __name__=="__main__":
    import json
    print(json.dumps(decode(Path(sys.argv[1]).read_bytes()),indent=2))
