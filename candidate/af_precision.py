"""Stock v1.3.0 feedback and recovery candidate; no Nikon code copied."""
from hashlib import sha256
STOCK = 'b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
EXPECTED = 'd5641c9053e9bf38a603894df9396ea3b688e475f43f8d6a71543c40f487f8ca'
REGIONS = {
    0x5c74: bytes.fromhex('70b54b4d2879002825d0002028711c4c2878002805d1e07f002802d000f024f817d1a189ea8b8a1a2282e98302f0c6ff02f0b0fe2423e05400280ad1607f002809d0208c322802d00130208403e00020206602f0e5fefc35287c002803d000202874fff7adff70bde0b5e568e68802f025fee168884201d0e560e680e0bdc04648070020'),
    0x8a48: bytes.fromhex('70b505460f4ce07f002806d10e480078002802d1fdf73ef912d101226277a80000b2a082e27700232384638424256355e168884203dc0132884200db0132227770bdc046480700202c080020'),
    0x8930: bytes.fromhex('70b5012000f0f0f9114c2081218a401a00b2104a914204d9002807da0f4a801804e00d4a904201dd0c4a101a0a4a904203d860618110e18170bd2721625c002a05d005460022a26600f08cf8284670bd40070020ff1f000010270000ff3f0000'),
}

def build(stock):
    if len(stock) != 20500 or sha256(stock).hexdigest() != STOCK:
        raise ValueError('not the pinned original v1.3.0')
    out = bytearray(stock)
    for addr, code in REGIONS.items():
        start = addr - 0x5000
        out[start:start+len(code)] = code
    result = bytes(out)
    if sha256(result).hexdigest() != EXPECTED or sum(a!=b for a,b in zip(stock,result)) != 272:
        raise ValueError('unexpected build')
    for start,end in ((0x5000,0x5c74),(0x5cf8,0x8930),(0x8998,0x8a48),(0x8a94,0xa014)):
        if stock[start-0x5000:end-0x5000] != result[start-0x5000:end-0x5000]:
            raise ValueError('protected application region changed')
    return result
