"""V5 recovery logger, pinned Clang 17 Cortex-M0+ output. No AF behavior change."""
import struct
import persistent as old
APP=old.APP
LOG=old.LOG
SIZE=old.SIZE
RX=0xfa11
TX=0xfa75
SERVICE=0xfad1
SECTIONS=(
 (0xf900,"07480268002007498a4208d1612212068b685b03934202d1088c0006c00f70470c0c002000400041","5ac1e9229dbf4b2a557fd36dde219fcb87f67f872de71a9d1ce9906026bbdf2c"),
 (0xf958,"0020010a022906d83f2292028258521c001d002af5d0022901d80020704701207047","0ceb967db3df50cda54b47a5f12cb57da1a06c8f08eb9d1a8728c709476b515b"),
 (0xf994,"0248817800780843c0b2704765070020","e8b05ff83f82dcb28333b56c8e5d592d123069e707d8c571d9a3a26f6b7c7876"),
 (0xfa10,"b0b502af1248046845681248804712490868002802d08868002800d0b0bd200cca69521cca610d4988420bd0ff210902214003225202914204d00949884201d00c28ebd1012021462a4600f09ff8b0bd88090020e555000008100020017e000001160000f8b504af14460d460246124e3068002819d0b0682a2c16d1002814d1b069401cb0610092fff77cff009a00280bd12968080cf2688242009a05d0f0606a68022000f072f8009a044b1046294622469847f8bdc04608100020f9690000f8b504af27488047274c2069002800d0f8bdfff757ff0028fad12448056806893320c001a168002922d08642f0d0204800781028ecd101202061fff7f9fe0028e6d0fff721ff0028e2d0a583e683194820600020184a1b492346032805d0c02816d01d6855404d432a461b1d401cf4e70f4909781229cbd18642c9d1290a1929c6d30121a160258360830f486061f8bde2603f208102032003020848084d2246a847f8bd755c0000001000205407002031080020545a4d35c59d1c81fc0b00205168000093010001ffff0000f8b504af104c2568102d2b4602d30f232b40103314265e433619f1677c3672600a490a8832810a4a136873811289b281084a1288f2813074c8787074fff7dcfeb074681c2060f8bd041000202e08002054070020c20a0020","b79f408dcf00d6df0c2efe28b331968ea5a06ebfad0fdf94d9a577df4e7a1c6a"),
)
HOOKS={0x5da8:(0x55e5,RX),0x5f8c:(0x69f9,TX),0x8904:(0x5c75,SERVICE),0x61a8:(0x20000e24,0x20001300)}
LIMITS={0xf900:0xf940,0xf958:0xf980,0xf994:0xf9c0,0xfa10:0xfc00}
def build(base):
    if old.digest(base)!=old.V2_SHA:raise ValueError("unrecognized V2 image")
    out=bytearray(base)
    for address,h,s in SECTIONS:
        payload=bytes.fromhex(h);off=address-APP
        if old.digest(payload)!=s or address+len(payload)>LIMITS[address]:raise ValueError("payload checksum or bounds")
        if base[off:off+len(payload)]!=b"\xff"*len(payload):raise ValueError("extension not erased")
        out[off:off+len(payload)]=payload
    for address,(prior,new) in HOOKS.items():
        off=address-APP
        if struct.unpack_from("<I",base,off)[0]!=prior:raise ValueError("unexpected hook literal")
        struct.pack_into("<I",out,off,new)
    if base[LOG-APP:LOG-APP+SIZE]!=b"\xff"*SIZE:raise ValueError("log area not erased")
    return bytes(out)
def decode(raw):
    if len(raw)!=SIZE:raise ValueError("wrong capture extent")
    if raw==b"\xff"*SIZE:return {"status":"erased"}
    magic,count,armed,hash_,done,last_report,ep,et,stop,st,tx,rx=struct.unpack_from("<4s5I4H2I",raw)
    if magic!=b"TZM5" or hash_!=old.checksum(raw) or armed!=1 or done!=1 or ep<6400 or et!=6528 or st==et or count>rx+tx:
        raise ValueError("incomplete or corrupt recovery capture")
    indices=list(range(min(count,16)))+list(range(max(16,count-16),count))
    events=[]
    for i in indices:
        slot=i if i<16 else 16+(i&15)
        prefix,phase,pos,target,ref,kind,mode,active,aux=struct.unpack_from("<8s4H4B",raw,128+20*slot)
        if kind not in (1,2) or phase>=2000 or aux:raise ValueError("invalid event")
        e=dict(sequence=i,phase=phase,position=pos,target=target,reference=ref,mode=mode,active=active,kind="rx" if kind==1 else "periodic_tx_staged",prefix=prefix.hex())
        if kind==1:e["opcode"]=f"0x{int.from_bytes(prefix[2:4],'little'):04x}"
        else:e["reported_position_units"]=int.from_bytes(prefix[2:4],"little")
        events.append(e)
    return dict(status="valid",endpoint_position=ep,endpoint_target=et,stop_position=stop,stop_target=st,rx_dispatches=rx,periodic_tx_calls=tx,event_count=count,omitted_events=max(0,count-32),last_idle_report_units=None if last_report==65535 else last_report,events=events)
