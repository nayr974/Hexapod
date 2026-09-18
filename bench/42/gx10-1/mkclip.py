import cv2, numpy as np, os, base64, json
D="/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/sev"
W,H=1280,720
def frames(n):
    out=[]
    for i in range(n):
        img=np.full((H,W,3),40,np.uint8)
        img[H-120:,:]= (90,90,90)
        x=int(60+(W-260)*i/max(n-1,1))
        # a person-ish white bar that also RISES (stands up) so temporal order is readable
        h=int(150+260*i/max(n-1,1))
        cv2.rectangle(img,(x,H-120-h),(x+140,H-120),(230,230,230),-1)
        cv2.circle(img,(x+70,H-120-h-45),44,(200,180,160),-1)
        out.append(img)
    return out
for n,fps,name in ((16,4.0,"clip16_4fps"),(8,2.0,"clip08_2fps"),(1,4.0,"clip01"),(2,4.0,"clip02")):
    fr=frames(n)
    p=f"{D}/{name}.mp4"
    vw=cv2.VideoWriter(p,cv2.VideoWriter_fourcc(*"mp4v"),fps,(W,H))
    for f in fr: vw.write(f)
    vw.release()
    print(name,n,fps,os.path.getsize(p),"bytes")
# jpeg frames for the frame-list case, q65
fr=frames(16)
jp=[]
for f in fr:
    ok,buf=cv2.imencode(".jpg",f,[int(cv2.IMWRITE_JPEG_QUALITY),65]); jp.append(base64.b64encode(buf).decode())
json.dump(jp,open(f"{D}/frames16_q65.json","w"))
print("jpeg total bytes", sum(len(x) for x in jp)*3//4)
