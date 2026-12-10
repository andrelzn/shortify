import json, numpy as np, sys
d=json.load(open(sys.argv[1])); F=d["frames"]; fps=d["fps"]
hd=np.array([r.get("hd",0) for r in F])
pk=[i for i in range(1,len(F)-1) if hd[i]>=hd[i-1] and hd[i]>=hd[i+1] and hd[i]>0.08]
cl=[]
for i in pk:
    if cl and i-cl[-1][-1]<=6: cl[-1].append(i)
    else: cl.append([i])
trans=[(c[0],c[-1]) for c in cl]
b=[(0,0)]+trans+[(len(F),len(F))]
out=[]
for (a0,a1),(z0,z1) in zip(b[:-1],b[1:]):
    seg=[r for r in F[a1+1:z0] if "s" in r and r.get("inl",0)>0.25]
    dur=(z0-a1)/fps; tr=round((z1-z0+1)/fps,2) if z0<len(F) else 0
    o=dict(t0=round(a1/fps,2),t1=round(z0/fps,2),dur=round(dur,2),transicao_s=tr,tipo_trans=("corte" if tr<=0.07 else "fusao/whip") if z0<len(F) else "-")
    if len(seg)>=4:
        s=np.array([r["s"] for r in seg]); tx=np.array([r["tx"] for r in seg]); ty=np.array([r["ty"] for r in seg]); rot=np.array([r["rot"] for r in seg])
        sp=np.abs(np.log(s))*100+np.hypot(tx,ty)+np.abs(rot)
        cum=np.cumsum(sp); cum/=cum[-1] if cum[-1]>0 else 1
        t50=float(np.searchsorted(cum,0.5)/len(cum))
        bins=np.array_split(sp,5)
        o.update(zoom_pct=round((float(np.prod(s))-1)*100,1), pan_x=round(float(tx.sum()),1), pan_y=round(float(ty.sum()),1), roll=round(float(rot.sum()),1),
                 vel_media=round(float(sp.mean()),2), t50=round(t50,2), curva=[round(float(x.mean()),1) for x in bins],
                 easing=("ease-out (rápido→lento)" if t50<0.38 else "ease-in (lento→rápido)" if t50>0.62 else "linear/ease-in-out"))
    out.append(o)
json.dump(out,open(sys.argv[2],"w"),indent=1,ensure_ascii=False)
print(len(out),"planos; dur media",round(np.mean([o['dur'] for o in out]),2))
for o in out: print(o)
