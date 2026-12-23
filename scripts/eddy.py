"""Register the 1828 edition of J. H. Eddy's regional map for context only."""
from hashlib import sha256
import json
import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator
import shapely as shp
from acquire_city import ROOT, CACHE, fetch

FILE = "1828_Eddy_Map_of_New_York_City_and_30_Miles_Around_-_Geographicus_-_NewYorkCity-eddy-1828.jpg"
SOURCE = "https://commons.wikimedia.org/wiki/File:" + FILE
# Manually paired regional landmarks, in a 1320 x 1100 half-scale crop at
# (1310,1410) and a north-up reference plot at 30 atlas units / pixel.
# Small islands and bay mouths are approximate. Never infer parcel locations.
TIES = [
    # Staten Island
    ("Tottenville",124,1055,116,1072), ("Arthur Kill bend",130,936,148,931),
    ("NW point",244,706,243,703), ("Port Richmond",350,713,341,711),
    ("St George",477,710,452,700), ("Narrows west",467,748,454,750),
    ("South Beach",495,845,491,814), ("Great Kills",411,942,379,942),
    ("Prince's Bay",337,969,307,976),
    # Harbor, East River and Hudson
    ("Narrows east",552,760,520,757), ("Bay Ridge",554,808,532,802),
    ("Red Hook",599,644,568,650), ("Governors Island",584,599,557,590),
    ("Battery",578,573,567,561), ("Corlears Hook",667,554,637,537),
    ("Wallabout",683,591,646,556), ("Newtown Creek mouth",682,490,666,469),
    ("Greenwich",606,503,575,486), ("Hudson bend",746,208,695,187),
    ("Spuyten Duyvil",785,150,729,116), ("Kingsbridge",818,154,766,129),
    ("Harlem bend",766,278,720,280), ("Harlem mouth",776,361,723,353),
    ("Hallets Point",744,397,701,385), ("Rikers Island",846,363,819,333),
    # Bronx and northern Queens
    ("Hunts Point",868,337,865,312), ("Clason Point",930,342,909,304),
    ("Throgs Neck",1016,352,993,300), ("City Island",1041,230,1004,197),
    ("Hart Island",1067,239,1034,181), ("College Point",905,363,893,329),
    ("Whitestone",967,355,939,312), ("Willets Point",1030,392,1020,320),
    ("Little Neck Bay",1048,498,1061,398), ("Flushing",944,458,878,413),
    ("Jamaica",1001,589,973,559), ("Newtown",814,516,773,494),
    # Southern Brooklyn and Jamaica Bay. Rockaway has extended west since 1828.
    ("Flatbush",702,720,685,705), ("Gravesend",693,806,652,802),
    ("Coney Island",685,899,653,877), ("Sheepshead Bay",774,891,746,854),
    ("Gerritsen inlet",760,813,733,793), ("Canarsie",856,710,839,704),
    ("Far Rockaway",1143,859,1064,810), ("Rockaway Beach",994,883,921,861),
]

def register():
    src = CACHE / "eddy/1828.jpg"
    src.parent.mkdir(exist_ok=True)
    fetch((src, "https://upload.wikimedia.org/wikipedia/commons/8/84/" + FILE))
    assert sha256(src.read_bytes()).hexdigest() == "fa9d0d367d2335a65f66299d7380531759b540c1920c754b741957584cf369a7"
    pts = np.asarray([row[1:] for row in TIES], dtype=float)
    uv, xy = pts[:, :2], pts[:, 2:]
    # Smooth local changes in scale and paper distortion. Check the inverse
    # sampling field for folds and the forward fit against withheld positions.
    def fit(a,b):
        return RBFInterpolator(a,b,smoothing=2400)
    errors = []
    for i in range(len(pts)):
        train = np.arange(len(pts)) != i
        prediction = fit(uv[train],xy[train])(uv[i:i+1])
        errors.append(float(np.linalg.norm(prediction-xy[i])*30/.68))
    rect = [-13720,-15260,32340,33460]
    x,y,w,h = rect
    step = 14
    grid = np.mgrid[0:121,0:121][::-1].transpose(1,2,0).reshape(-1,2)
    query = (grid/120*[w,h]+[x,y])/30+[550,520]
    field = fit(xy,uv)(query).reshape(121,121,2)
    dy,dx = np.gradient(field,axis=(0,1))
    jac = dx[:,:,0]*dy[:,:,1]-dy[:,:,0]*dx[:,:,1]
    assert jac.min()>0
    # Sample cell centres (the outermost grid points denote cell edges).
    iy,ix = np.mgrid[:h//step,:w//step].astype('f')
    coords = cv2.remap(field.astype('f'), (ix+.5)*120*step/w, (iy+.5)*120*step/h, cv2.INTER_LINEAR)
    coords = coords*2 + np.array([1310,1410],dtype='f')
    image = cv2.imread(str(src))
    assert coords.min()>0 and coords.max()<min(image.shape[:2])
    im = cv2.remap(image,coords,None,cv2.INTER_CUBIC)
    out = ROOT / 'public/originals/mosaic/eddy-1828.webp'
    assert cv2.imwrite(str(out),im,[cv2.IMWRITE_WEBP_QUALITY,89])
    median,p90 = np.percentile(errors,[50,90]).round().astype(int).tolist()
    print("Eddy held-out median and p90 (m)",median,p90)
    audit = dict(source=SOURCE,medianMetres=median,p90Metres=p90,
                 heldOutMetres={r[0]:round(e) for r,e in zip(TIES,errors)})
    (ROOT/'data/eddy-registration.json').write_text(json.dumps(audit,indent=2)+'\n')
    return dict(id='eddy-1828',kind='regional',year=1828,until=1898,name='Eddy',
                title='A map of the country thirty miles round the city of New York · regional context, approximate',
                url=SOURCE,rect=rect,controls=len(pts),medianCheckMetres=median), shp.box(x,y,x+w,y+h)

if __name__ == '__main__':
    register()
