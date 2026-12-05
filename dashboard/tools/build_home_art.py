import cv2, numpy as np
from PIL import Image
src=cv2.imread('assets/source/home_reference.jpg')
H,W=src.shape[:2]
P={1:[(191,358),(619,372),(600,531),(131,525)],
2:[(642,374),(1055,379),(1031,535),(613,514)],
3:[(1079,377),(1451,377),(1451,533),(1053,533)],
4:[(152,547),(592,547),(583,697),(118,705)],
5:[(611,549),(1024,552),(1002,698),(583,698)],
6:[(1041,549),(1458,552),(1462,700),(1018,705)]}
img=src.copy()
# --- tone down baked selection frame on card 1 (grade, not inpaint)
poly=np.array(P[1],np.int32)
m_out=np.zeros((H,W),np.uint8); cv2.fillPoly(m_out,[poly],255)
outer=cv2.dilate(m_out,np.ones((61,61),np.uint8)); inner=cv2.erode(m_out,np.ones((29,29),np.uint8))
band=cv2.subtract(outer,inner)
hsv=cv2.cvtColor(src,cv2.COLOR_BGR2HSV).astype(np.float32)
hh,ss,vv=hsv[:,:,0],hsv[:,:,1],hsv[:,:,2]
neon=((hh>25)&(hh<55)&(ss>110)&(vv>110)).astype(np.uint8)*255   # yellow-green
neon=cv2.bitwise_and(neon,band)
core=cv2.dilate(neon,np.ones((5,5),np.uint8))
soft=cv2.GaussianBlur(cv2.dilate(neon,np.ones((25,25),np.uint8)),(0,0),8)/255.0
soft=np.clip(soft,0,1)[:,:,None]
g=src.astype(np.float32)
gray=np.array([200,190,185],np.float32)  # BGR light cool gray like other card edges
# glow: desaturate + darken
hsv2=hsv.copy(); hsv2[:,:,1]*=0.25; hsv2[:,:,2]*=0.72
glow=cv2.cvtColor(hsv2.astype(np.uint8),cv2.COLOR_HSV2BGR).astype(np.float32)
out=g*(1-soft)+glow*soft
c=(cv2.GaussianBlur(core,(0,0),1.0)/255.0)[:,:,None]*(np.array([1.0])[None,None,:])
# thin line only on the strongest edge pixels
line=(cv2.GaussianBlur(cv2.dilate(neon,np.ones((3,3),np.uint8)),(0,0),1.2)/255.0)[:,:,None]
out=out*(1-line*0.92)+np.array([48,44,40],np.float32)*line*0.92
img=np.clip(out,0,255).astype(np.uint8)
# --- remove baked text in stat chips and nav (non-HOME)
def textmask(box):
    x0,y0,x1,y1=box
    sub=img[y0:y1,x0:x1]
    gray=cv2.cvtColor(sub,cv2.COLOR_BGR2GRAY)
    sat=cv2.cvtColor(sub,cv2.COLOR_BGR2HSV)[:,:,1]
    t=((gray>110)&(sat<90)).astype(np.uint8)*255
    t=cv2.dilate(t,np.ones((5,5),np.uint8))
    m=np.zeros((H,W),np.uint8); m[y0:y1,x0:x1]=t; return m
boxes=[(358,292,462,338),(534,292,602,338),(674,292,744,338),(810,292,852,338),(930,292,1003,338),
       (640,24,1190,58)]
tm=np.zeros((H,W),np.uint8)
for bx in boxes: tm=cv2.bitwise_or(tm,textmask(bx))
img=cv2.inpaint(img,tm,5,cv2.INPAINT_TELEA)
cv2.imwrite('assets/ref_clean_1x.png',img)
big=Image.open('assets/ref_clean_1x.png').convert('RGB').resize((3200,1800),Image.LANCZOS)
from PIL import ImageFilter
big=big.filter(ImageFilter.UnsharpMask(radius=2,percent=60,threshold=2))
big.save('assets/ref_bg.jpg',quality=90)
import json; json.dump(P,open('assets/polys.json','w'))
Image.open('assets/ref_clean_1x.png').crop((100,20,1100,560)).save('/tmp/chk.png')
