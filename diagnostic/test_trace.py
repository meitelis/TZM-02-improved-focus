"""Run source-built logger with the actual stock instruction interpreter."""
import json,sys,struct
from pathlib import Path
from build_trace import apply,decode,sha,LOG,SIZE,RAM,START,END
import firmware,dock
backup,stock,reference,bundle=map(Path,sys.argv[1:])
sys.path.insert(0,str(reference.resolve()/"trace"))
from test_marker import Model,STACK,RETURN,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC
from test_recovery import raw,tap,state
from test_v6_subset import TARGET,ENABLED,PENDING
prefix,images=firmware.images(backup,stock)
base=images["stock"];spec=json.loads(bundle.read_text());image=apply(base,spec)
assert sha(image)==spec["image_sha256"]
cal=(backup/"calibration.bin").read_bytes()
def header(op,n):
    h=bytearray([0x55,0,1])+bytearray(struct.pack("<HH",op,(n-2)//2))
    h.append(-sum(h)&255);return bytes(h)
def frame(prefix,n):
    b=bytearray(bytes.fromhex(prefix).ljust(n,b"\0"));b[-1]=-sum(b[:-1])&255
    return bytes(b)
search=frame("550608100200004d15ff3f6d",18)
precise=frame("550608ff3f770300",16)
def service(m):
    m.put(0x20000830,1)
    entry=m.get(0x8904,4)
    m.cpu.reg_write(UC_ARM_REG_SP,STACK);m.cpu.reg_write(UC_ARM_REG_LR,RETURN|1)
    m.cpu.emu_start(entry,RETURN,count=100000)
    assert m.cpu.reg_read(UC_ARM_REG_PC)==RETURN and m.cpu.reg_read(UC_ARM_REG_SP)==STACK
def capture(m):return decode(bytes(m.cpu.mem_read(LOG,SIZE)))
def stop(m,pos):
    m.at(pos);m.refresh();m.call(0x8a94);m.motor_off()
def pair():
    a=Model(base,initial=2115,calibration=cal);b=Model(image,initial=2115,calibration=cal)
    ra,rb=tap(a),tap(b)
    def both(action):
        for m in (a,b):action(m)
        assert state(a)==state(b) and ra==rb and a.frames==b.frames
    return a,b,both
a,b,both=pair()
both(lambda m:raw(m,header(0x27e,16)));both(lambda m:raw(m,precise))
both(lambda m:stop(m,2115));both(service)
assert capture(b)["status"]=="erased" and not b.ops
both(lambda m:raw(m,header(0x37e,18)));both(lambda m:raw(m,search))
assert b.get(TARGET,2)==6528
both(lambda m:stop(m,6653));both(service)
assert b.get(RAM+8,4)==2 and capture(b)["status"]=="erased"
both(lambda m:m.send())
for i in range(9):
    # One omitted synthetic movement-like block selects the stock no-stage path.
    data=frame("550708100200004d15ff3f6d",18) if i==4 else search
    both(lambda m:raw(m,header(0x37e,18)));both(lambda m:raw(m,data))
    both(lambda m:stop(m,6653));both(service)
    both(lambda m:m.send())
    assert capture(b)["status"]=="erased"
both(lambda m:raw(m,header(0x27e,16)));both(lambda m:raw(m,precise))
both(lambda m:stop(m,3548));both(lambda m:m.send())
for _ in range(3):both(service)
result=capture(b)
assert result["status"]=="valid",result
assert result["before_stop_count"]==1 and result["after_stop_count"]==10
assert result["post_precise"]==1 and result["post_endpoint"]==9 and result["omitted_movement_records"]==4
assert result["post_no_staged_reply"]==1 and result["post_with_staged_reply"]==9
assert result["events"][0]["request"]==search.hex()
assert result["events"][-1]["request"]==precise.hex()
assert all(e["staged_length"]==6 and e["staging_calls_minimum"]==1 for e in result["events"])
assert result["events"][0]["staged_reply"]=="55000d00009e"
assert result["events"][-1]["staged_reply"]=="55000b0000a0"
assert result["periodic_calls"]==11 and result["endpoint_position"]==6653
assert len(b.ops)==10 and not a.ops
both(service);assert len(b.ops)==10
print("DIAGNOSTIC_RECOVERY_PASS",json.dumps(result),flush=True)
# No recovery: capture must persist even with no subsequent commands.
a,b,both=pair()
both(lambda m:raw(m,header(0x37e,18)));both(lambda m:raw(m,search))
both(lambda m:stop(m,6653));both(service);both(lambda m:m.send())
for i in range(200):both(service)
r=capture(b);assert r["status"]=="valid" and r["after_stop_count"]==0 and r["idle_service_ticks"]==200
assert len(b.ops)==10 and not a.ops
bad=bytearray(b.cpu.mem_read(LOG,SIZE));bad[-1]^=1
try:decode(bad)
except ValueError:pass
else:raise AssertionError("corruption accepted")
print("DIAGNOSTIC_NO_RECOVERY_PASS",json.dumps(r),flush=True)
# Guards: corrupt geometry and still verify ordinary stock behavior.
for address,value,size in ((0x20000c0c,0,4),(0x41004008,0,4),(0x41004020,0xff7f,2),(LOG,0,4)):
    a,b,both=pair()
    both(lambda m:raw(m,header(0x37e,18)));both(lambda m:raw(m,search));both(lambda m:stop(m,6653));both(service)
    b.put(address,value,size)
    # Force only the diagnostic deadline; do not model physical waiting.
    b.put(RAM+56,199,4)
    service(b)
    assert not b.ops,(address,b.ops)
print("DIAGNOSTIC_GUARDS_PASS",flush=True)

# Continuous retries cannot renew the absolute diagnostic deadline.
a,b,both=pair()
both(lambda m:raw(m,header(0x37e,18)));both(lambda m:raw(m,search))
both(lambda m:stop(m,6653));both(service)
both(lambda m:raw(m,header(0x27e,16)));both(lambda m:raw(m,precise))
b.put(RAM+184,399,4)
both(service)
assert not b.ops and b.get(ENABLED)
both(lambda m:stop(m,3548));both(service)
assert capture(b)["status"]=="valid" and capture(b)["post_service_ticks"]==401
assert len(b.ops)==10 and not a.ops
# Use actual historical image constructors; do not guess live-image hashes.
from persistent import build as legacy_build
import persistent_endpoint,persistent_marker,persistent_failure,persistent_recovery
legacy_images={"legacy-trace":legacy_build(images["v2"])}
for name,module in (("endpoint",persistent_endpoint),("marker",persistent_marker),
                    ("failure",persistent_failure),("recovery",persistent_recovery)):
    legacy_images["legacy-"+name]=module.build(images["v2"])
legacy={name:sha(im) for name,im in legacy_images.items()}
print("DIAGNOSTIC_LEGACY_HASHES",json.dumps(legacy,separators=(",",":")),flush=True)
# Run exact detection and the real updater packet/preflight/readback path.
from install_trace import detect_image,normalized
from test_relocated_install import Dock
from install import images_with_guard
import contextlib,io
p,known=images_with_guard(backup,stock);assert p==prefix
for name,im in known.items():assert detect_image(im,known,image,legacy)==name
for name,im in legacy_images.items():
    assert detect_image(im,known,image,legacy)==name
    data=bytearray(im);data[0xfc00-dock.APP]=0
    assert detect_image(bytes(data),known,image,legacy)==name
d=Dock(prefix,known["early-arrival"])
captured=bytes(b.cpu.mem_read(LOG,SIZE))
with contextlib.redirect_stdout(io.StringIO()):
    dock.full_preflight(d,prefix,known["early-arrival"],base)
    dock.program(d,prefix,image);assert d.writes==701
    d.writing=False;d.pointer=0;dock.verify(d,prefix,image)
    d.flash[LOG:END]=captured
    live=dock.read_range(d,dock.APP,dock.READ_END)
    assert detect_image(live,known,image,legacy)=="diagnostic"
    assert normalized(live,LOG)==image
    dock.full_preflight(d,prefix,live,base)
    dock.program(d,prefix,known["early-arrival"]);assert d.writes==1402
    d.writing=False;d.pointer=0;dock.verify(d,prefix,known["early-arrival"])
    assert bytes(d.flash)==prefix+known["early-arrival"]
    for addr in (0x403f,0x4100,0x5000,0xa040,0xf900,0xff00,0x13fff):
        d.flash[addr]^=1;n=d.writes
        try:dock.full_preflight(d,prefix,known["early-arrival"],base)
        except ValueError:pass
        else:raise AssertionError("mismatch accepted")
        assert d.writes==n;d.flash[addr]^=1
unknown=bytearray(image);unknown[0x5da8-dock.APP]^=1
try:detect_image(bytes(unknown),known,image,legacy)
except ValueError:pass
else:raise AssertionError("unknown image accepted")
print("DIAGNOSTIC_DOCK_ROLLBACK_PASS",flush=True)
