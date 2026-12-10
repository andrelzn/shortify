import cv2, numpy as np, json, sys
src, out = sys.argv[1], sys.argv[2]
cap = cv2.VideoCapture(src); fps = cap.get(cv2.CAP_PROP_FPS)
prev=None; ph=None; rows=[]; i=0
while True:
    ok, f = cap.read()
    if not ok: break
    g = cv2.cvtColor(cv2.resize(f,(270,480)), cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(cv2.resize(f,(135,240)), cv2.COLOR_BGR2HSV)
    h = cv2.calcHist([hsv],[0,1],None,[16,8],[0,180,0,256]); cv2.normalize(h,h)
    r = {"f":i,"t":round(i/fps,4)}
    if prev is not None:
        r["hd"] = round(1-cv2.compareHist(ph,h,cv2.HISTCMP_CORREL),4)
        p0 = cv2.goodFeaturesToTrack(prev,300,0.01,8)
        if p0 is not None and len(p0)>12:
            p1,st,_ = cv2.calcOpticalFlowPyrLK(prev,g,p0,None)
            m = st.ravel()==1
            if m.sum()>12:
                M,inl = cv2.estimateAffinePartial2D(p0[m],p1[m],method=cv2.RANSAC,ransacReprojThreshold=2)
                if M is not None:
                    s = float(np.hypot(M[0,0],M[1,0])); rot=float(np.degrees(np.arctan2(M[1,0],M[0,0])))
                    # tx/ty in % of frame width/height per frame
                    r.update(s=round(s,5), rot=round(rot,4), tx=round(M[0,2]/270*100,4), ty=round(M[1,2]/480*100,4), inl=round(float(inl.mean()),3))
    rows.append(r); prev=g; ph=h; i+=1
json.dump({"fps":fps,"frames":rows}, open(out,"w"))
print(fps, len(rows))
