"""Read-only comparison of local Nikon lens, FTZ and Techart images.

Inputs: extracted MAFTZ0110.bin, MLZ50F140101.bin, official TZM-02-VER-1-3-0.bin.
No Nikon binaries, masks, or modified images are written or distributed.
"""
from pathlib import Path
from collections import Counter, defaultdict
from hashlib import sha256
import struct
import sys

BASE = 0xfff00000

def decode(blob, count, expected):
    mask = bytes(Counter(blob[i::512]).most_common(1)[0][0] ^ 255 for i in range(512))
    decoded = bytes(value ^ mask[i % 512] for i, value in enumerate(blob))
    records = []
    for j in range(count):
        i = 294 + 262*j
        if decoded[i:i+2] != b'\x04\x01' or struct.unpack_from('<I', decoded, i+2)[0] != BASE + 256*j:
            raise ValueError(f'bad record {j}')
        records.append(decoded[i+6:i+262])
    mapped = b''.join(records)
    if len(mapped) != count*256 or sha256(mapped).hexdigest() != expected:
        raise ValueError('mapped image mismatch')
    return mapped

def common_runs(a, b, k=24):
    index = defaultdict(list)
    for i in range(len(a)-k+1):
        block = a[i:i+k]
        if len(set(block)) >= 8:
            index[block].append(i)
    groups = defaultdict(list)
    matches = 0
    for j in range(0,len(b)-k+1,4):
        positions = index.get(b[j:j+k], ())
        if len(positions) == 1:
            groups[positions[0]-j].append(j)
            matches += 1
    runs = []
    for delta, js in groups.items():
        start = prev = js[0]
        for j in js[1:]:
            if j-prev > k:
                runs.append((prev-start+k,start+delta,start))
                start = j
            prev = j
        runs.append((prev-start+k,start+delta,start))
    return matches, sorted(runs, reverse=True)

def main(ftz, lens, tzm):
    f = decode(ftz,3328,'b0ba264d1a5c3ce2db7333047beb17c4c1b3e8e55c0a80cf9119923bc3e288ce')
    l = decode(lens,3456,'9b033eca9602a4958fd21a441dcefb74ca0628a8438337474244a167f57cbfb8')
    if sha256(tzm).hexdigest() != 'b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e':
        raise ValueError('not pinned stock')
    for name, image, base in [('FTZ',f,BASE),('50mm f/1.4',l,BASE),('TZM',tzm,0x5000)]:
        offset = image.index(b'NIKON')
        print(name, hex(offset-64+base), repr(image[offset-64:offset+5]))
    count, runs = common_runs(f,l)
    print('Overlapping unique FTZ 24-byte matches in 4-byte-sampled lens image:',count)
    for size, i, j in runs[:30]:
        print(size,hex(BASE+i),hex(BASE+j))
    for k in (8,12,16,24):
        for name,image in [('FTZ',f),('lens',l)]:
            hits = [(i,image.find(tzm[i:i+k])) for i in range(0x4804,len(tzm)-k+1)
                    if len(set(tzm[i:i+k]))>=5 and image.find(tzm[i:i+k])>=0]
            print(k,name,len(hits),[(hex(i+0x5000),hex(j+BASE)) for i,j in hits])

if __name__ == '__main__':
    main(*(Path(p).read_bytes() for p in sys.argv[1:4]))
