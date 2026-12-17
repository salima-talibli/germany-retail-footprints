# Run from repository root with Matplotlib installed to regenerate docs/overview.png.
import matplotlib.pyplot as plt,json,base64
from matplotlib.patches import Rectangle
def paths(s):
 it=iter(base64.b64decode(s))
 def get():
  n=i=0
  for b in it:
   n+=(b&127)<<i
   if b<128:return n
   i+=7
 def delta():
  n=get()
  return -(n+1)//2 if n%2 else n//2
 for j in range(get()):
  x=y=0;p=[]
  for k in range(get()):
   x+=delta();y+=delta();p.append((x,y))
  yield zip(*p)
def load(k):return json.load(open('atlas/source/assets/'+k+'.json'))
b=load('basemap');r=load('catalog')['records']
ink='#102f41';teal='#007c74';orange='#d96a27';gray='#627987'
f=plt.figure(figsize=(14,7.6),facecolor='#f4f8f7')
a=f.add_axes([.48,.085,.51,.88]);a.set_aspect('equal');a.axis('off');a.set_xlim(-295000,480000);a.set_ylim(435000,-470000)
for x,y in paths(b['national']):a.fill(x,y,color='white',ec='#819eaa',lw=.8)
for g in b['states']:
 for x,y in paths(g['p']):a.plot(x,y,color='#b5cbd0',lw=.6)
for k,c in [('toom',teal),('hornbach',orange)]:
 q=[i for i in r if i['brand']==k];a.scatter([i['x'] for i in q],[i['y'] for i in q],s=28,c=c,edgecolor='white',lw=.6,zorder=3)
for n,x,y in b['cities']:
 if n in ['Berlin','Hamburg','München','Köln','Munich','Cologne']:a.annotate(n,(x,y),xytext=(8,7),textcoords='offset points',size=10,color=ink,bbox=dict(fc='white',ec='none',alpha=.92,pad=2),zorder=4)
def t(x,y,s,size=13,c=ink,w='normal'):f.text(x,y,s,fontsize=size,color=c,weight=w)
t(.045,.9,'SALIMA TALIBLI     /     GIS     /     GERMANY',12,teal,'bold')
t(.045,.74,'Retail footprint\natlas',38,ink,'bold')
t(.045,.645,'400 store records across Germany',17)
t(.045,.58,'●  107 HORNBACH',14,orange,'bold');t(.26,.58,'●  293 toom',14,teal,'bold')
t(.045,.46,'How was parking identified?',16,ink,'bold')
x=.045
for i,(n,s,c) in enumerate([(47,'Operator or brand match',ink),(251,'Spatial estimate',teal),(102,'Unavailable','#9db2be')]):
 width=.38*n/400;f.add_artist(Rectangle((x,.4),width,.028,transform=f.transFigure,fc=c));x+=width
 y=.333-.062*i;f.add_artist(Rectangle((.045,y),.009,.017,transform=f.transFigure,fc=c));t(.065,y,s);t(.349,y,f'{n:>3}',14,ink,'bold')
t(.045,.115,'25 November 2026    /    EPSG:25832',11,gray)
t(.045,.04,'© OpenStreetMap contributors (ODbL)   ·   Germany outline: georgique/world-geojson (GPL-3.0)   ·   States: Simplemaps   ·   Cities: GeoNames (CC BY 4.0)',9,gray)
f.savefig('docs/overview.png',dpi=140)
