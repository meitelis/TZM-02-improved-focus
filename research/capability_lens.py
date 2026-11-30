"""Find exact identification metadata anchors in decoded RX firmware.

A match in data is not proof of a transmitted response. No native firmware
bytes are printed except short known identity/capability metadata windows.
"""
import json
def compare(data,name):
    signatures={"ftz_name":b"Mount Adapter FTZ","vendor":b"NIKON",
        "identity_payload":bytes.fromhex("05000003300101008000000000feffffff"),
        "identity_prefix":bytes.fromhex("050000033001010080"),
        "profile_prefix":bytes.fromhex("00632c00160effff4bf80d1f168d11"),
        "native_lens_name":b"NIKKOR Z 50mm f/1.4"}
    for label,needle in signatures.items():
        hits=[];p=data.find(needle)
        while p>=0:
            hits.append(hex(0xfff00000+p));p=data.find(needle,p+1)
        print("LENS_IDENTITY_ANCHOR",name,label,json.dumps(hits[:40]),"total",len(hits),flush=True)
