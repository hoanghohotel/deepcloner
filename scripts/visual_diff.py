#!/usr/bin/env python3
"""Visual inspection helper. Pixel mismatch metric is not a fidelity guarantee."""
import argparse, json
from pathlib import Path
from PIL import Image, ImageChops

p=argparse.ArgumentParser(description='Generate visual diff of same-sized screenshots')
p.add_argument('reference'); p.add_argument('local'); p.add_argument('--out', default='docs/deepcloner/diffs')
a=p.parse_args(); out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
ref=Image.open(a.reference).convert('RGB'); loc=Image.open(a.local).convert('RGB')
if ref.size != loc.size:
    result={'status':'SIZE_MISMATCH','reference_size':ref.size,'local_size':loc.size,'pixel_diff_percent':None}
    (out/'metrics.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result));raise SystemExit(1)
diff=ImageChops.difference(ref,loc)
# Different RGB pixel count; fully deterministic, no tolerance.
pix=diff.load(); count=sum(1 for y in range(ref.height) for x in range(ref.width) if pix[x,y] != (0,0,0))
diff.save(out/'diff.png')
Image.blend(ref,loc,.5).save(out/'overlay.png')
metrics={'status':'COMPARED','dimensions':ref.size,'pixel_diff_percent':round(100*count/(ref.width*ref.height),4),'changed_pixels':count,'total_pixels':ref.width*ref.height,'method':'RGB exact pixel mismatch; no masks or normalization'}
(out/'metrics.json').write_text(json.dumps(metrics,indent=2))
print(json.dumps(metrics,indent=2))
