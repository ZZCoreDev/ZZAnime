"""Filtro sin IA de una imagen de capítulo. medir(img) -> números; motivo(m) -> '' si vale o por qué no.
Se mira como se verá: recortada a 16:9 y a 320x180."""
import io
import numpy as np
from PIL import Image,ImageOps,ImageFilter
def abre(b):
    """Abre una imagen de fuera sin fiarse: solo JPEG, PNG o WebP y como mucho 12 millones de puntos (se mira antes de descomprimir)."""
    im=Image.open(b if hasattr(b,'read') else io.BytesIO(b),formats=('JPEG','PNG','WEBP'))
    if im.width*im.height>12_000_000:raise ValueError('imagen enorme')
    im.load();return im
def sin_lados(im):
    """Quita las dos franjas lisas y grises de los lados que llevan los capítulos antiguos en 4:3 (no siempre son negras)."""
    v=np.asarray(im.resize((320,180),Image.BILINEAR),dtype='float32');g=v.mean(2)
    if (v.max(2)-v.min(2))[:,:24].mean()>12:return im
    def lado(c):
        k=0
        while k<80 and c[k].std()<4 and abs(c[k].mean()-c[0].mean())<4:k+=1
        return k
    a,b=lado(g.T),lado(g.T[::-1])
    if not(22<=a<=75 and 22<=b<=75 and abs(a-b)<=6 and abs(g[:,0].mean()-g[:,-1].mean())<6):return im
    return im.crop((round((a+2)/320*im.width),round(.02*im.height),round((318-b)/320*im.width),round(.98*im.height)))
def encuadre(im,w=320,h=180,zona=None):
    """zona: (arriba, abajo[, derecha]) en tanto por uno, para dejar fuera una línea de subtítulos o el logo del borde."""
    im=im.convert('RGB')
    a=np.asarray(im.convert('L'),dtype='int16') # quita franjas negras de los bordes
    f=np.where(np.percentile(a,97,axis=1)>24)[0];c=np.where(np.percentile(a,97,axis=0)>24)[0]
    if len(f)>a.shape[0]*.5 and len(c)>a.shape[1]*.5:im=im.crop((int(c[0]),int(f[0]),int(c[-1])+1,int(f[-1])+1))
    im=sin_lados(im)
    if zona:im=im.crop((0,round(im.height*zona[0]),round(im.width*(zona[2] if len(zona)>2 else 1)),round(im.height*zona[1])))
    return ImageOps.fit(im,(w,h),Image.LANCZOS,centering=(.5,.35))
def huella(im):
    a=np.asarray(im.convert('L').resize((17,16),Image.BILINEAR),dtype='int16');return (a[:,1:]>a[:,:-1]).ravel()
def piezas(mask):
    """Cajas (alto, ancho, fila, puntos) de las manchas unidas; sin librerías."""
    H,W=mask.shape;lab=np.zeros((H,W),int);out=[]
    for y0,x0 in zip(*np.nonzero(mask)):
        if lab[y0,x0]:continue
        k=len(out)+1;st=[(y0,x0)];lab[y0,x0]=k;ys=[];xs=[]
        while st:
            y,x=st.pop();ys.append(y);xs.append(x)
            for j in (y-1,y,y+1):
                for i in (x-1,x,x+1):
                    if 0<=j<H and 0<=i<W and mask[j,i] and not lab[j,i]:lab[j,i]=k;st.append((j,i))
        out.append((max(ys)-min(ys)+1,max(xs)-min(xs)+1,(max(ys)+min(ys))/2,(max(xs)+min(xs))/2,len(ys)))
    return out
def letras(v):
    """Filas de texto: manchas pequeñas sin color (blancas, amarillas claras o negras), misma altura, misma línea y juntas."""
    im=v.resize((640,360),Image.LANCZOS);c=np.asarray(im,dtype='int16');x=np.asarray(im.convert('L'),dtype='int16');b=np.asarray(im.convert('L').filter(ImageFilter.BoxBlur(8)),dtype='int16');filas=[]
    croma=c.max(2)-c.min(2)
    for mask in ((x>b+40)&(x>185)&(croma<70),(x<b-60)&(x<60)&(croma<45)):
        if mask.mean()>.22:continue
        p=[q for q in piezas(mask) if 6<=q[0]<=70 and 2<=q[1]<=76 and q[4]>=10 and .18<q[4]/(q[0]*q[1])<.92]
        for y in range(4,360,6):
            r=[q for q in p if abs(q[2]-y)<=6]
            if len(r)<6:continue
            h=np.array([q[0] for q in r]);xs=np.sort([q[3] for q in r]);d=np.diff(xs)
            if np.percentile(h,80)<=1.7*max(np.percentile(h,20),1) and np.median(d)<2.6*np.median(h) and (d<3*np.median(h)).mean()>.7:filas.append((y,len(r)))
    return filas
def medir(im,zona=None):
    v=encuadre(im,zona=zona);g=np.asarray(v.convert('L'),dtype='float64');c=np.asarray(v,dtype='float64')
    lap=np.abs(4*g[1:-1,1:-1]-g[:-2,1:-1]-g[2:,1:-1]-g[1:-1,:-2]-g[1:-1,2:]);bl=lap[:176,:].reshape(-1)
    z=[np.percentile(b,98) for f in np.array_split(lap,4) for b in np.array_split(f,6,axis=1)]
    h=np.histogram(g,64,(0,256))[0]/g.size;h=h[h>0];L=letras(v)
    return dict(luz=g.mean(),contraste=g.std(),nitidez=float(np.percentile(bl,98)),zonas=float(np.mean(np.array(z)>28)),variedad=float(-(h*np.log2(h)).sum()),
        oscuro=float((g<28).mean()),blanco=float((g>242).mean()),color=float((c.max(2)-c.min(2)).mean()),letras=sum(n for _,n in L),arriba=sum(1 for y,_ in L if y<262),abajo=sum(1 for y,_ in L if y>=262),huella=huella(v))
def motivo(m,oficial=False):
    if m['luz']<(32 if oficial else 38) or m['oscuro']>(.72 if oficial else .62):return 'oscura'
    if m['blanco']>.45 or m['luz']>225:return 'quemada'
    if m['contraste']<(16 if oficial else 24) or m['variedad']<3.6:return 'plana'
    if oficial:return 'borrosa' if m['nitidez']<34 else ''
    # 15/12 (Robin: «filtro más estricto»): ante la duda, portada.
    if m['nitidez']<80 or m['zonas']<.74:return 'borrosa'
    if m['luz']<58 or m['oscuro']>.4:return 'oscura'
    if m['blanco']>.10 or m['luz']>185:return 'quemada'
    if m['contraste']<34 or m['variedad']<4.2:return 'plana'
    if m['color']>92:return 'chillona'
    return 'letras' if m['letras'] else ''
JK=(.07,.80) # en JK siempre fuera la marca de la esquina y la franja de subtítulos
def logo(v):
    """Logo amarillo de JK entrando por el borde derecho, siempre a la misma altura (imagen ya encuadrada en 320x180)."""
    a=np.asarray(v,dtype='int16')[108:145,-4:];c=((a[...,0]>200)&(a[...,1]>190)&(a[...,2]<110)).mean(1)>.5
    return 4<=c.sum()<=22
def elegir(im,oficial=False):
    """(zona, medidas, motivo)"""
    z=None if oficial else JK
    if not oficial and logo(encuadre(im,zona=z)):z=(*JK,.92)
    m=medir(im,z);q=motivo(m,oficial)
    if oficial and not q:
        # subtítulo pegado en la imagen: si está solo abajo se recorta por encima; si no se puede, no vale (créditos, carteles)
        T=[l for l in lineas(encuadre(im))+(lineas(encuadre(im,640,360)) if im.width>=600 else []) if l[0]>=9 or l[0]>=5 and l[1]>=285 and abs((l[3]+l[4])/2-320)<40]
        if T:
            z=(0,(min(l[1] for l in T)-T[0][2]-6)/360)
            if z[1]<.68:return z,m,'letras'
            m=medir(im,z);q=motivo(m,True) or ('letras' if any(l[0]>=9 for l in lineas(encuadre(im,640,360,zona=z))) else '')
    return z,m,q
def lineas(v):
    """Líneas de letra pequeña y blanca (subtítulos, créditos): [letras seguidas, fila, alto, desde, hasta] en 640x360."""
    im=v.resize((640,360),Image.LANCZOS);c=np.asarray(im,dtype='int16');g=im.convert('L');x=np.asarray(g,dtype='int16');b=np.asarray(g.filter(ImageFilter.BoxBlur(6)),dtype='int16');croma=c.max(2)-c.min(2)
    out=renglones((x>b+45)&(x>195)&(croma<60),range(8,356,4))
    # subtítulo en gris o más apagado: solo se busca abajo y centrado
    for m,k in (((x>b+32)&(x>140)&(croma<45),8),((x>b+30)&(c[...,0]>190)&(c[...,1]>165)&(c[...,2]<150),8)): # gris · amarillo
        m[:268]=False;out+=[l for l in renglones(m,range(276,356,4)) if l[0]>=k and abs((l[3]+l[4])/2-320)<45]
    return out
def renglones(mask,filas):
    out=[]
    if mask.mean()>.15:return out
    p=[q for q in piezas(mask) if 5<=q[0]<=34 and 2<=q[1]<=40 and q[4]>=8 and .2<q[4]/(q[0]*q[1])<.9]
    for y in filas:
        r=sorted((q for q in p if abs(q[2]-y)<=4),key=lambda q:q[3])
        if len(r)<5:continue
        h=np.median([q[0] for q in r]);t=[]
        for q in r:
            if not .45*h<q[0]<1.7*h:continue
            if t and q[3]-t[-1][-1][3]<2.4*h:t[-1].append(q)
            else:t.append([q])
        m=max(t,key=len)
        if len(m)>=5:out.append((len(m),y,int(h),int(m[0][3]),int(m[-1][3])))
    return out
