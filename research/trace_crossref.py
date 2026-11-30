"""Correlate actual Z9 buffer captures with the published Z6 III header/length
dictionary and execute the unmodified stock TZM-02 dispatch path."""
from pathlib import Path
import struct
import sys
from hashlib import sha256
import json

# Capture prefixes, not claimed complete wire transactions.
CAPTURES=(
 ("5515017e0308000c00000000",0x037e,18),
 ("55ed017e02070036",0x027e,16),
 ("55ef017e02070034",0x027e,16),
 ("55f5017e0207002e",0x027e,16),
 ("55f7017e0207002c",0x027e,16),
 ("55fc017e02070027",0x027e,16),
 ("55fe017e02070025",0x027e,16),
 ("5503017e02070020",0x027e,16),
 ("551601760005001915ff3f6d",0x76,12),
 ("551b01760005001400000000",0x76,12),
 ("551f01760005001000000000",0x76,12),
 ("552601760005000900000000",0x76,12),
 ("551a01160001007900000000",0x16,4),
 ("552401160001006f00000000",0x16,4),
 ("55f30116000100a0",0x16,4),
)
MOVES=(
 ("550608ff3f770300",3548),("550608ff3f6c0300",3504),
 ("550608ff3f480300",3360),("550608ff3f620300",3464),
 ("550608ff3f460300",3352),("550608ff3f560300",3416),
)

def header(code,n,seq=0):
    b=bytearray([0x55,seq,1])+bytearray(struct.pack("<HH",code,(n-2)//2))
    b.append(-sum(b)&255)
    return bytes(b)

def decode(buf):
    if len(buf)<8 or buf[0]!=0x55 or buf[2] not in (1,2) or sum(buf[:8])&255:
        return None
    code,words=struct.unpack_from("<HH",buf,3)
    return code,words*2+2

def main(stock,cal,reference):
    data=stock.read_bytes()
    assert sha256(data).hexdigest()=="b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e"
    for h,code,n in CAPTURES:
        assert decode(bytes.fromhex(h))==(code,n),(h,code,n)
    for h,_ in MOVES:assert decode(bytes.fromhex(h)) is None
    assert decode(bytes.fromhex("550608100200004d15ff3f6d")) is None
    print("PASS 15 real Z9 headers: checksum, 16-bit code and word-count length; AF data prefixes are not headers")
    sys.path.insert(0,str(reference/"trace"))
    import persistent
    from test_recovery import raw,tap
    from test_v6_subset import Firmware,RAM,TARGET
    from thumb_subset import UC_HOOK_CODE
    def fixture():
        m=Firmware(data,initial=2115,calibration=cal.read_bytes())
        replies=tap(m)
        sizes=[]
        def staged(c,a,s,d):sizes.append(c.r[2])
        m.cpu.hook_add(UC_HOOK_CODE,staged,begin=0x5e88,end=0x5e88)
        # tap() has its own entry hook; use only sizes here, not its replies.
        return m,sizes,replies
    for code,n in ((0x027e,16),(0x037e,18),(0x067e,14),(0x007e,4)):
        m,sizes,replies=fixture()
        h=header(code,n)
        raw(m,h)
        assert sizes[-1]==n,(hex(code),n,sizes)
        if code in (0x27e,0x37e,0x67e,0x7e):
            assert m.get(RAM+0x831)==n
        print("STOCK_HEADER",hex(code),n,"next_transfer",sizes[-1],"context",m.get(RAM+0x831))
    # Non-AF header lengths above were checked from capture checksums. The
    # 0x0016 handler invokes unmodeled initialization and hits a firmware
    # breakpoint in the partial fixture. Do not stub it as a successful test.
    print("SCOPE: 0016 and 0076 verified as captured headers, not executed body transactions")
    # Actual recovery prefixes: the header chooses a 16-byte phase; bytes
    # 5..6 of its following block map to the exact target in quarter units.
    for h,target in MOVES:
        m,sizes,replies=fixture()
        raw(m,bytes.fromhex("55ed017e02070036"))
        raw(m,bytes.fromhex(h))
        assert m.get(TARGET,2)==target and sizes[-1]==6
        print("PRECISE",h,target,"reply_length",sizes[-1])
    # Actual mode-18 search entry: bytes 5..6 are NOT interpreted as a
    # target in this phase. The old 0x1008 label is an internal data prefix.
    m,sizes,replies=fixture()
    raw(m,bytes.fromhex("5515017e0308000c"))
    raw(m,bytes.fromhex("550608100200004d15ff3f6d"))
    assert m.get(TARGET,2)==6528 and sizes[-1]==6
    print("SEARCH",hex(m.get(TARGET,2)),"reference",m.get(RAM+0xac2,2),"reply_length",sizes[-1])
    print("PASS Z6 III length agreement, actual precise movement and endpoint replay")
    # Full-sized synthetic blocks: missing bytes in original capture are
    # zero-filled, NOT claimed to be recovered bytes. Recompute checksum.
    search=bytes.fromhex("550608100200004d15ff3f6d").ljust(18,b"\0")
    assert int.from_bytes(search[3:5],"little")==2115//4
    def trial(payload,ref=0,position=2115):
        m=Firmware(data,initial=position,calibration=cal.read_bytes())
        replies=tap(m)
        raw(m,header(0x37e,18))
        m.put(RAM+0xac2,ref,2)
        p=bytearray(payload)
        p[-1]=-sum(p[:-1])&255
        raw(m,p)
        return dict(target=m.get(TARGET,2),ref=m.get(RAM+0xac2,2),
                    reply=replies[-1].hex(),position=m.get(RAM+0x754,4))
    # Vary each of the four body-supplied u16 parameters independently.
    # Values are test stimuli, not a reconstruction of actual Nikon intent.
    baseline=trial(search)
    for off in (3,5,7,9):
        results=[]
        for value in (0,32,528,832,833,1632,1709,16383):
            p=bytearray(search)
            struct.pack_into("<H",p,off,value)
            result=trial(p)
            results.append(dict(value=value,**result))
        print("FIELD_SWEEP",off,json.dumps(results),flush=True)
    for ref in (0,832,833,1632):
        result=trial(search,ref)
        assert result["target"]==(6528 if ref<=832 else 128)
        assert result["ref"]==ref
        print("REFERENCE_SWEEP",ref,json.dumps(result),flush=True)
    for position in (128,2115,4000,6528,6836):
        result=trial(search,position=position)
        assert result["target"]==6528
        print("POSITION_SWEEP",position,json.dumps(result),flush=True)
    # Check whether the actual request changes when only the first two
    # body parameters change, using the original control-flag bytes.
    print("BASELINE_REPLY",json.dumps(baseline),flush=True)
    from adapter_fields import investigate
    investigate(data,cal.read_bytes(),header)
    from transport_paths import inspect
    inspect(data,cal.read_bytes(),header)
    from capability_adapter import inspect as capabilities
    capabilities(data,cal.read_bytes(),header)
    from endpoint_reference import inspect as endpoint_reference
    endpoint_reference(data,cal.read_bytes(),header)
    from recorder_sites import inspect as recorder_sites
    recorder_sites(data)
    from af_query_audit import adapter
    adapter(data,cal.read_bytes(),header)


if __name__=="__main__":
    assert __debug__
    main(*(Path(x).resolve() for x in sys.argv[1:]))
