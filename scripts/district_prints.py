"""Recompute middle-scale coverage without parcel plates or their cutouts."""
from functools import reduce
import json
import shapely as shp
from mosaic import PUBLIC, CACHE, read, plans, polygon, ordered, ownership, serialize


def build():
    bounds=reduce(shp.symmetric_difference, map(polygon,read(PUBLIC/'reference/index.json')['clip']))
    index=read(PUBLIC/'mosaic/index.json')
    rows=[]
    areas={}
    for row,wkt in read(CACHE/'mosaic-registrations.json'):
        if row['kind'] not in ('district','regional'):
            continue
        areas[row['id']]=shp.from_wkt(wkt)
    for row,geom in plans():
        areas[row['id']]=geom
    areas['eddy-1828']=bounds
    for key in list(areas):
        row=index['sources'].get(key)
        if not row or row['year']<1828:
            continue
        x,y,w,h=row['rect']
        area=areas[key].buffer(0).intersection(shp.box(x,y,x+w,y+h)).intersection(bounds)
        areas[key]=shp.set_precision(shp.set_precision(area,.1),0)
        rows.append(row)
    rows.sort(key=ordered)
    previous={}
    path=PUBLIC/'continuous/district'
    path.mkdir(exist_ok=True)
    for year in index['years']:
        if not 1828<=year<1898:
            continue
        cuts=ownership(year,rows,areas,previous)
        if year>=1852:
            # Dissolve obsolete regional remnants into a single backdrop.
            # Runtime chooses the matching print even between survey editions.
            local={k:g for k,g in previous.items() if index['sources'][k]['kind']!='regional'}
            backdrop=shp.union_all(list(previous.values())).difference(shp.union_all(list(local.values())))
            cuts=serialize({**local,'eddy-1828':backdrop})
            assert all(index['sources'][k]['kind']!='property' for k,*_ in cuts)
            print(year,len(cuts),[c[0] for c in cuts] if year==1854 else '')
            (path/f'{year}.json').write_text(json.dumps(cuts,separators=(',',':')))


if __name__=='__main__':
    build()
