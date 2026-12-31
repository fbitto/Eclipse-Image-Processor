"""L7.15. Apparent edge responses, interpolation controls and outer registration."""
import csv
import hashlib
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.special import ndtr, stdtr

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))


def write(path,rows):
    with path.open('x',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def esf(model,x):
    if model=='gaussian':
        return ndtr(x)
    if model=='moffat':
        return stdtr(5,x*np.sqrt(5/3))
    if model=='wings':
        return .9*ndtr(x)+.1*ndtr(x/4)
    if model=='motion':
        return np.mean(ndtr((x[:,None]-np.linspace(-1.3,1.3,13))/.6),axis=1)
    raise ValueError(model)


def fit_edge(x,y,model):
    """Fit an apparent step with low offset, amplitude and a sloping bright side."""
    if not x.size or not np.isfinite(y).all() or not (x.min() < -8 and x.max() > 8):
        return None
    lo,hi = np.median(y[x<-8]),np.median(y[x>8])
    if not np.isfinite([lo,hi]).all() or hi<=lo or hi-lo<.15*abs(hi):
        return None
    y = (y-lo)/(hi-lo)
    def residual(q):
        center,sigma,base,height,slope = q
        return base+(height+slope*x)*esf(model,(x-center)/sigma)-y
    fit = least_squares(residual,[0,2,0,1,0],loss='soft_l1',f_scale=.05,
                        bounds=([-6,.15,-.3,.45,-.04],[6,7,.3,1.55,.04]))
    err = np.median(abs(fit.fun))
    center,sigma = fit.x[:2]
    return dict(model=model,center=center,sigma=sigma,mad=err,
                usable=int(fit.success and not fit.active_mask.any() and err<.08))


def profiles(image,valid,d,angle,meta):
    for sector in range(8):
        use = valid & (np.floor(angle*4/np.pi%8)==sector) & (abs(d)<14)
        if use.sum()<200:
            continue
        bins = np.floor(2*d[use]).astype(int)
        for channel in range(image.shape[-1]):
            z = image[...,channel][use]
            centers,vals = [],[]
            for k in range(-28,28):
                samples = z[bins==k]
                if len(samples)>=3:
                    centers.append((k+.5)/2)
                    vals.append(np.median(samples))
            x,y = np.array(centers),np.array(vals)
            if len(x)<48 or x.min()>-10 or x.max()<10:
                continue
            for model in ('gaussian','moffat','wings','motion'):
                rec = fit_edge(x,y,model)
                if rec:
                    yield dict(**meta,sector=sector,channel=channel,**rec)


def partial(folder,receipt,out):
    import rawpy
    from scripts.research.measure_partial_phase import arcs
    with receipt.open() as stream:
        targets = {int(r['seconds']):r['sha256'] for r in csv.DictReader(stream)}
    records,seen = [],set()
    for path in sorted(folder.glob('*.NEF')):
        stamp = path.stem.split('_')[1]
        seconds = int(stamp[:2])*3600+int(stamp[2:4])*60+int(stamp[4:6])
        if seconds not in targets:
            continue
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=targets[seconds]:
                continue
        with rawpy.imread(str(path)) as raw:
            assert np.array_equal(raw.raw_pattern,[[0,1],[3,2]]) and not raw.sizes.flip
            data = raw.raw_image_visible
            g1 = data[::2,1::2].astype(float)-raw.black_level_per_channel[1]
            g2 = data[1::2,::2].astype(float)-raw.black_level_per_channel[3]
            ceiling = raw.white_level-max(raw.black_level_per_channel)
        green = (g1+g2)/2
        sun,moon = arcs(green,seconds<73786,.5)
        seen.add(seconds)
        for j,(g,ox,oy) in enumerate(((g1,1,0),(g2,0,1))):
            y,x = np.ogrid[:len(g),:g.shape[1]]
            y,x = 2*y+oy,2*x+ox
            box = np.s_[round(sun[1]/2)-210:round(sun[1]/2)+211,
                        round(sun[0]/2)-210:round(sun[0]/2)+211]
            yy,xx = y[box[0]],x[:,box[1]]
            inside = np.hypot(xx-sun[0],yy-sun[1])-sun[2]
            outside = np.hypot(xx-moon[0],yy-moon[1])-moon[2]
            for label,d,other,geo in [('solar',-inside,outside,sun),('lunar',outside,-inside,moon)]:
                theta = np.arctan2(yy-geo[1],xx-geo[0])
                records.extend(profiles(g[box][...,None],(other>16)&(g[box]<.98*ceiling),d,theta,
                                        dict(frame=seconds,plane=j,edge=label)))
    assert len(seen)==11
    write(out,records)


def total(folder,out):
    from scripts.research.study_registration import frames,sample,windows,check_pair,pairs
    rows = frames(folder)
    records,links,phase = [],[],[]
    controls = {}
    for i,r in rows.items():
        f = sample(folder,i)
        cx,cy,radius = [float(r[v]) for v in ('x','y','radius')]
        a = f['green']
        y,x = np.ogrid[:len(a),:a.shape[1]]
        d = np.hypot(x-cx,y-cy)-radius
        angle = np.arctan2(y-cy,x-cx)
        valid = ~f['sat'] & np.isfinite(f['rgb']).all(2)
        records.extend(profiles(f['rgb'],valid,d,angle,
                                dict(frame=i,time=r['time'],exposure=r['exposure'])))
        # Transformation metadata alone cannot identify optical blur.
        inv = np.linalg.inv(f['matrix'])
        yy,xx = np.where((d>0)&(d<32)&valid)
        if len(xx):
            phase.append(dict(frame=i,exposure=r['exposure'],n=len(xx),
                              rotation=np.degrees(np.arctan2(inv[0,1],inv[0,0]))))
        patch = (f['w']>0)&valid
        center = (a.shape[1]/2,len(a)/2)
        patches = {}
        for blur in (0.,1.5):
            if blur:
                # The support erosion keeps gaps out of the smoothing stencil.
                signal = cv2.GaussianBlur(np.where(patch,a,0.),(0,0),blur)
            else:
                signal = a
            ok = cv2.erode(patch.astype('u1'),np.ones((15,15),'u1')).astype(bool)
            patches[blur] = windows(signal,ok,center,[radius+80,radius+140],broad=True)
        controls[i] = patches
        for u,v in pairs(rows):
            if v!=i:
                continue
            for l,b in ((0.,0.),(0.,1.5),(1.5,1.5)):
                fit,tiles = check_pair(controls[u][l],controls[v][b])
                links.append(dict(i=u,j=v,shutter=r['exposure'],left=l,right=b,**fit))
        if i%3==2:
            print(i,len(records),len(links),flush=True)
    write(out/'edge.csv',records)
    write(out/'registration.csv',links)
    write(out/'rotation.csv',phase)


if __name__=='__main__':
    if sys.argv[1]=='partial':
        partial(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=='total':
        total(*map(Path,sys.argv[2:]))


def sampling(out):
    """Output point response and modulation in cycles per native pixel."""
    from scipy.ndimage import map_coordinates
    from scipy.special import j1
    y,x = np.mgrid[-48:49,-48:49].astype(float)
    r = np.hypot(x,y)
    airy = np.ones_like(x)
    airy[r>0] = (2*j1(np.pi*r[r>0])/(np.pi*r[r>0]))**2
    inputs = dict(impulse=(r==0).astype(float),airy=airy,gauss=np.exp(-r*r/2),
                  moffat=(1+r*r/6)**-3.5,line=(x==0).astype(float),
                  edge=(x+.17*y>0).astype(float),sine=.5+.4*np.sin(np.pi*x/2),
                  corona=.4+.2*np.cos(23*np.arctan2(y,x))+.3*np.exp(-((r-12)/1.2)**2))
    results = []
    for name,image in inputs.items():
        for phase in (0.,.25,.5):
            for angle,scale in ((0.,1.),(.012,1.002)):
                c,s = np.cos(angle)/scale,np.sin(angle)/scale
                coords = [48+y*c-x*s+phase,48+x*c+y*s+phase]
                for order in (1,3):
                    def warp(a):
                        return map_coordinates(a,coords,order=order,mode='nearest')
                    z = image
                    for count in (1,2):
                        z = warp(z)
                        roi = np.s_[10:-10,10:-10]
                        t = z[roi]
                        def var(u):
                            return np.average((u[roi]-np.average(u[roi],weights=t))**2,weights=t)
                        results.append(dict(scene=name,phase=phase,angle=angle,scale=scale,order=order,count=count,
                                            minimum=t.min(),maximum=t.max(),vx=var(x),vy=var(y),
                                            modulation=np.std(t)/np.std(image[roi])))
    write(out/'sampling.csv',results)


def footprint(folder,job,settings,out):
    import json
    from scripts.research.study_registration import frames,sample
    from scripts.research.study_lunar_limb import load_source
    src = load_source(str(settings),None,None)
    a = src['full']
    sx,sy,r = src['circle']
    report = json.loads((job/'report.json').read_text())
    oy,ox = report['output']['origin_reference_yx']
    rows = frames(folder)
    theta = np.arange(1024)*np.pi/512
    data = []
    for i,rec in rows.items():
        f = sample(folder,i)
        inv = np.linalg.inv(f['matrix'])
        cx,cy,radius = [float(rec[k]) for k in ('x','y','radius')]
        u,v = np.cos(theta),np.sin(theta)
        x = ox+round(sx)-f['w'].shape[1]//2+cx+radius*u
        y = oy+round(sy)-len(f['w'])//2+cy+radius*v
        fy,fx = (inv[:2] @ np.array([np.rint(y),np.rint(x),np.ones_like(x)]))%1
        variance = v*v*fy*(1-fy)+u*u*fx*(1-fx)
        data.append(dict(i=i,shutter=rec['exposure'],**{'p'+str(q):np.percentile(np.sqrt(variance),q)
                                                       for q in (10,50,90)}))
    write(out/'sampling-phase.csv',data)
    # Detect isolated high-SNR compact sources on full-field observed support.
    peaks = []
    for top in range(0,len(a),512):
        sl = slice(max(0,top-16),min(len(a),top+528))
        tile = a[sl]
        valid = cv2.erode(np.isfinite(tile).astype('u1'),np.ones((25,25),'u1')).astype(bool)
        z = np.nan_to_num(tile)
        hp = cv2.GaussianBlur(z,(0,0),1)-cv2.GaussianBlur(z,(0,0),4)
        scale = np.sqrt(np.maximum(0,cv2.blur(hp**2,(25,25))))
        yy,xx = np.nonzero(valid & (scale>0) & (hp>6*scale) & (hp==cv2.dilate(hp,np.ones((9,9),'u1'))))
        for y,x in zip(yy,xx):
            row = y+sl.start
            if (top<=row<top+512 and np.hypot(row-sy,x-sx)>2.5*r and
                    12<y<len(z)-12 and 12<x<z.shape[1]-12):
                peaks.append((float(hp[y,x]/scale[y,x]),row,x))
    print('compact peaks',len(peaks))
    # Fit the 32 strongest peaks with a free elliptical Gaussian and a planar sky.
    stars = []
    v,u = np.mgrid[-9:10,-9:10]
    for snr,y,x in sorted(peaks,reverse=True)[:32]:
        z = a[y-9:y+10,x-9:x+10].astype(float)
        z -= np.median(z)
        z /= np.max(z)
        def residual(q):
            dx,dy,sx,sy,peak,f,g,h = q
            return (peak*np.exp(-.5*(((u-dx)/sx)**2+((v-dy)/sy)**2))+f+g*u+h*v-z).ravel()
        fit = least_squares(residual,[0,0,1.4,1.4,1,0,0,0],loss='soft_l1',f_scale=.03,
                           bounds=([-2,-2,.35,.35,.2,-.4,-.1,-.1],[2,2,6,6,2,.4,.1,.1]))
        stars.append(dict(y=y,x=x,ratio=snr,sx=fit.x[2],sy=fit.x[3],mad=np.median(abs(fit.fun)),
                          bound=bool(fit.active_mask.any())))
    if stars:
        write(out/'compact.csv',stars)
        from astropy.io import fits
        repeat = []
        matrices = {r['index']:np.array(r['matrix_yx']) for r in report['transformations']}
        for n,i in enumerate(rows):
            prepared = job.parent/'defect-profile'/f'prepared_{i:03d}/data.npy'
            g = np.load(prepared,mmap_mode='r')[...,1]
            weights = fits.getdata(job/f'frame_{n:03d}/weight.fits',memmap=True)
            inv = np.linalg.inv(matrices[i])
            for peak,star in enumerate(stars):
                y,x = star['y'],star['x']
                if not (weights[y-5:y+6,x-5:x+6]>0).all():
                    continue
                j,k,_ = np.rint(inv @ [y+oy,x+ox,1.]).astype(int)
                patch = g[j-9:j+10,k-9:k+10].astype(float)
                if patch.shape!=(19,19) or not np.isfinite(patch).all():
                    continue
                sky = patch[u*u+v*v>=36]
                score = (patch[7:12,7:12].max()-np.median(sky))/max(1e-8,np.std(sky))
                repeat.append(dict(peak=peak,frame=i,half=rows[i]['half'],score=score))
        if repeat:
            write(out/'point-repeat.csv',repeat)


if __name__=='__main__' and sys.argv[1]=='sampling':
    sampling(Path(sys.argv[2]))
    for k,i in zip('AJ',(3,5)):
        footprint(Path(sys.argv[7])/k,Path(sys.argv[i]),Path(sys.argv[i+1]),Path(sys.argv[2])/('opt'+k))


def intervals(folder,partial_csv):
    """Frame-cluster bootstrap for the pooled median apparent width, in pixels."""
    rng = np.random.default_rng(715)
    report = []
    for camera in ('A','J','solar','lunar'):
        path = folder/('opt'+camera)/'edge.csv' if len(camera)==1 else partial_csv
        with path.open() as stream:
            rows = [r for r in csv.DictReader(stream) if r.get('edge',camera)==camera and int(r['usable'])]
        for model,channel in sorted({(r['model'],r['channel']) for r in rows}):
            fit = [r for r in rows if r['model']==model and r['channel']==channel]
            groups = {}
            sectors = {}
            for r in fit:
                groups.setdefault(r['frame'],[]).append(float(r['sigma']))
                sectors.setdefault(r['sector'],[]).append(float(r['sigma']))
            blocks = list(groups.values())
            draws = rng.integers(len(blocks),size=(2000,len(blocks)))
            medians = [np.median(np.concatenate([blocks[i] for i in draw])) for draw in draws]
            low,high = np.percentile(medians,[2.5,97.5])
            sigma = np.median(np.concatenate(blocks))
            direction = [np.median(v) for v in sectors.values()]
            report.append(dict(camera=camera,model=model,channel=channel,n=len(fit),frames=len(blocks),
                               sigma=sigma,low=low,high=high,min_sector=min(direction),max_sector=max(direction),
                               fwhm=sigma*np.sqrt(8*np.log(2)) if model=='gaussian' else None,
                               mtf50=np.sqrt(np.log(2)/2)/(np.pi*sigma) if model=='gaussian' else None,
                               mad=np.median([float(r['mad']) for r in fit])))
    write(folder/'intervals.csv',report)


if __name__=='__main__' and sys.argv[1]=='intervals':
    intervals(*map(Path,sys.argv[2:]))
