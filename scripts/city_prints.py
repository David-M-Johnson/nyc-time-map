"""Register one NYPL print per city overview. Never use this fit for buildings."""
from pathlib import Path
import hashlib, json
import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator
from continuous import soften_boundary, ROOT, PUBLIC
from eddy import TIES

WORK = ROOT / 'cache/regional'
OUT = PUBLIC / 'continuous/city'
RECT = [-13720, -15260, 32340, 33460]
# Point pairs on the 1855 impression. Pixel coordinates relative to the
# central 1200px crop of NYPL 5122153 at 3549 x 3609. Targets are atlas
# landmark coordinates from the north-up reference used in eddy.py.
POINTS = {
    'Tottenville':(72,1223), 'Arthur Kill bend':(143,1042), 'NW point':(200,785), 'Port Richmond':(333,784),
    'St George':(452,772), 'Narrows west':(456,843), 'South Beach':(505,912),
    'Great Kills':(390,1070), "Prince's Bay":(307,1115),
    'Narrows east':(542,886), 'Bay Ridge':(568,904), 'Red Hook':(584,687),
    'Governors Island':(590,655), 'Battery':(595,620), 'Corlears Hook':(676,588),
    'Wallabout':(682,631), 'Newtown Creek mouth':(714,514), 'Greenwich':(610,525),
    'Hudson bend':(775,104), 'Spuyten Duyvil':(810,55), 'Kingsbridge':(836,103),
    'Harlem bend':(780,245), 'Harlem mouth':(791,345), 'Hallets Point':(760,404),
    'Rikers Island':(875,365), 'Hunts Point':(906,340), 'Clason Point':(956,325),
    'Throgs Neck':(1101,324), 'City Island':(1109,186), 'Hart Island':(1134,173),
    'College Point':(944,372), 'Whitestone':(1035,350), 'Willets Point':(1120,350),
    'Flushing':(985,456), 'Jamaica':(1073,610), 'Newtown':(856,534),
    'Flatbush':(716,779), 'Gravesend':(683,903), 'Coney Island':(681,990),
    'Sheepshead Bay':(825,982), 'Gerritsen inlet':(805,893), 'Canarsie':(918,787),
    'Rockaway Beach':(1022,985)
}


def fit(a,b):
    return RBFInterpolator(a,b,smoothing=1750)


def features(image):
    h,w=image.shape[:2]
    x,y=w//2-950,h//2-950
    gray=cv2.cvtColor(image[y:y+1900,x:x+1900],cv2.COLOR_BGR2GRAY)
    a=cv2.createCLAHE(4,(24,24)).apply(gray)
    k,d=cv2.SIFT_create(nfeatures=16000,contrastThreshold=.014).detectAndCompute(a,None)
    return np.float32([r.pt for r in k])+[x,y],d


def transfer(ref, image, uv):
    p,d=ref
    q,f=features(image)
    pairs=cv2.FlannBasedMatcher(dict(algorithm=1,trees=5),dict(checks=80)).knnMatch(d,f,k=2)
    good=[(i.queryIdx,i.trainIdx) for i,j in pairs if i.distance < .77*j.distance]
    a,b=map(np.array,zip(*[(p[i],q[j]) for i,j in good]))
    A,m=cv2.estimateAffine2D(a,b,ransacReprojThreshold=18,maxIters=8000)
    a,b=a[m.ravel()>0],b[m.ravel()>0]
    assert len(a)>200 and .75 < np.linalg.det(A[:,:2]) < 1.4
    # Correct slowly varying paper shrinkage using median agreement per cell.
    cells=np.floor(a/150).astype(int)
    samples=[]
    for cell in np.unique(cells,axis=0):
        take=np.all(cells==cell,axis=1)
        if take.sum()>=3:
            samples.append((np.median(a[take],axis=0),np.median(b[take]-a[take]@A[:,:2].T,axis=0)))
    x,y=map(np.array,zip(*samples))
    assert len(x)>=18
    return uv@A[:,:2].T+fit(x,y)(uv),len(a)


def balance(im,year):
    # Preserve cartographic tints. Compensate for the dark backing and aging
    # of individual copies using robust per-channel paper and ink levels.
    lo,hi=np.percentile(im[::4,::4], [1,98],axis=(0,1))
    mid=np.array([210,229,239],np.float32)
    ink=np.array([47,50,54],np.float32)
    out=(im.astype('f')-lo.astype('f'))/(hi-lo).astype('f')
    out=np.clip(out,0,1.09)
    if year==1854:
        # Reduce the chromatic cast of the varnish. The horizontal crease
        # is still part of the scan, with no synthesized or borrowed linework.
        gray=out.mean(axis=2,keepdims=True)
        out=np.clip(gray+.45*(out-gray),0,1)**.58
    return np.clip(ink+out*(mid-ink),0,255).astype('B')


def catalog():
    clip=json.loads((PUBLIC/'reference/index.json').read_text())['clip']
    (OUT/'boundary.json').write_text(json.dumps(clip,separators=(',',':')))


def build():
    WORK.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(parents=True,exist_ok=True)
    def read(row):
        import requests
        name=str(row['image'])
        path=WORK/(name+'.jpg')
        if not path.exists():
            url='https://iiif.nypl.org/iiif/2/'+name+'/full/'+str(row['width'])+',/0/default.jpg'
            data=requests.get(url,timeout=90)
            data.raise_for_status()
            path.write_bytes(data.content)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
        return cv2.imread(str(path))
    catalog()
    sources=json.loads((ROOT/'data/colton.json').read_text())
    ref=features(read(sources['1855']))
    targets={name:(x,y) for name,_,_,x,y in TIES}
    # Use the west bend of the Kill, the Great Kills spit and the
    # southern edge of Red Hook identifiable on this particular engraving.
    targets.update({'Arthur Kill bend':(147,930), 'Great Kills':(357,946),
                    "Prince's Bay":(303,978), 'Red Hook':(555,620)})
    xy=np.array([targets[n] for n in POINTS],float)
    uv=np.array(list(POINTS.values()),float)+[1174,1204]
    x,y,w,h=RECT
    grid=np.mgrid[:121,:121][::-1].transpose(1,2,0).reshape(-1,2)
    query=(grid/120*[w,h]+[x,y])/30+[550,520]
    audit={}
    for key,row in sources.items():
        cv2.setRNGSeed(1234)
        im=read(row)
        pts,n=(uv,0) if key=='1855' else transfer(ref,im,uv)
        residuals=[]
        for i in range(len(pts)):
            keep=np.arange(len(pts))!=i
            residuals.append(float(np.linalg.norm(fit(pts[keep],xy[keep])(pts[i:i+1])-xy[i])*30/.68))
        field=fit(xy,pts)(query).reshape(121,121,2)
        dy,dx=np.gradient(field,axis=(0,1))
        det=dx[:,:,0]*dy[:,:,1]-dx[:,:,1]*dy[:,:,0]
        assert det.min()>0 and field.min()>0 and np.all(field.max(axis=(0,1))<im.shape[1::-1])
        iy,ix=np.mgrid[:h//20,:w//20].astype('f')
        coords=cv2.remap(field.astype('f'),(ix+.5)*2400/w,(iy+.5)*2400/h,cv2.INTER_LINEAR)
        scan=cv2.remap(im,coords,None,cv2.INTER_CUBIC)
        view=soften_boundary(balance(scan,int(key)),RECT)
        assert cv2.imwrite(str(OUT/('colton-'+key+'.webp')),view,[cv2.IMWRITE_WEBP_QUALITY,89])
        median,p90=np.percentile(residuals,[50,90]).round().astype(int).tolist()
        print(key,n,median,p90,round(det.min(),2),flush=True)
        audit[key]=dict(matches=n,medianMetres=median,p90Metres=p90,
            omittedPointMetres=dict(zip(POINTS,map(round,residuals))))
    (ROOT/'data/colton-registration.json').write_text(json.dumps(audit,indent=2)+'\n')


if __name__=='__main__':
    build()
