"""Read-only RGGB headroom in the mapped large prominence. Run with CoronaHDR's rawpy."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import rawpy


def inspect(job, out, mask):
    report = json.loads(job.read_text())
    x,y,*_ = json.loads((out/'source.log').read_text().splitlines()[0])['crop']
    oy,ox = report['output']['origin_reference_yx']
    yy,xx = np.nonzero(mask)
    matrices = {a['index']:np.array(a['matrix_yx']) for a in report['transformations']}
    with (out/'sensor.csv').open('x') as stream:
        writer = csv.writer(stream)
        writer.writerow(['frame','exposure','samples','R','G1','G2','B'])
        for i,item in enumerate(report['inputs']):
            path = Path(item['path'])
            meta = item['metadata']
            with path.open('rb') as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==meta['source_sha256']
            assert meta['cfa_pattern']=='RGGB' and not meta['orientation_applied']
            gy,gx,_ = np.linalg.inv(matrices[i]) @ np.stack((yy+oy+y,xx+ox+x,np.ones_like(yy)))
            u,v = np.unique(np.stack((gy//2,gx//2)).astype(int),axis=1)*2
            with rawpy.imread(str(path)) as raw:
                a = raw.raw_image_visible
                assert a.shape==tuple(meta['active_area_xywh'][:1:-1])
                assert u.min()>=0 and v.min()>=0 and u.max()+1<len(a) and v.max()+1<a.shape[1]
                writer.writerow([i,meta['exposure_s'],len(u),*[
                    (a[u+j//2,v+j%2]>=level).sum() for j,level in enumerate(meta['white_level'])]])


if __name__=='__main__':
    folder = Path(sys.argv[2])
    inspect(Path(sys.argv[1]),folder,np.load(folder/'region.npy'))
