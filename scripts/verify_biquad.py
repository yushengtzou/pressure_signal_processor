"""Run from any directory. Emits deterministic JSON and per-code DC CSV."""
import csv
import hashlib
import json
import math
from fractions import Fraction as F
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'models'/'psp_models'))
import biquad as m
from biquad import B0, B1, B2, A1, A2, S

if not __debug__:
    raise RuntimeError('Run without -O. Verification requires assertions.')


def dc(b, f, writer):
    # Rows are independent histories. Int64 covers all 44-bit intermediates.
    c = np.arange(4096, dtype=np.int64)[None, :]
    d = np.zeros((4,4096), dtype=np.int64)
    e = d.copy()
    peak = 0
    bad = 0
    lo, hi = d+10**9, d-10**9
    sums, sums_out = d.copy(), d.copy()
    mins, maxs = lo.copy(), hi.copy()
    for n in range(-512,1280):
        x = (np.array([0,4095,4095*(n%2),4095 if n==-1 else 2048],
                      dtype=np.int64)[:, None] if n < 0 else c) - 2048
        u,y,d,e,raw = m.recurrence(x,d,e,b,f)
        for v,w in ((u,44),(y,13+f),(d,29+f),(e,29+f)):
            assert v.min() >= -(1<<(w-1)) and v.max() < (1<<(w-1))
        if n < 256:
            continue
        err = raw.clip(0,4095)-c
        res = y-((c-2048)<<f)
        bad += int(np.count_nonzero(err))
        peak = max(peak,int(abs(err).max()))
        lo,hi = np.minimum(lo,res),np.maximum(hi,res)
        mins,maxs = np.minimum(mins,err),np.maximum(maxs,err)
        sums += res
        sums_out += err
    abs_y = np.maximum(abs(lo),abs(hi))/(1<<f)
    for i in range(4):
        writer.writerows(zip([b]*4096,[f]*4096,[i]*4096,range(4096),
            sums[i]/(1024<<f),abs_y[i],(hi[i]-lo[i])/(1<<f),
            sums_out[i]/1024,np.maximum(abs(mins[i]),abs(maxs[i])),maxs[i]-mins[i]))
    return dict(peak_y=float(abs_y.max()),peak_out=peak,bad=bad,
                out_pp=int((maxs-mins).max()),y_pp=float((hi-lo).max()/(1<<f)))


def bounds():
    # Exact rational taps. After N terms, residual numerator is
    # (h[N] - a2*h[N-1] z^-1) z^-N. ||1/A||_1 < 60.
    a,b=F(A1,S),F(A2,S)
    assert b < F(87522,100000)**2 and 1-a*a/(4*b)> F(13360,100000)**2
    assert F(12478,100000)*F(13360,100000)*60 > 1
    def taps(num):
        h=[]
        for i in range(193):
            h.append((num[i] if i<len(num) else F(0)) -
                     (a*h[-1] if i else 0) - (b*h[-2] if i>1 else 0))
        return h
    g=taps([F(1)])
    h=taps([F(B0,S),F(B1,S),F(B2,S)])
    def norm(v):
        tail=60*(abs(v[192])+abs(b*v[191]))
        return sum(map(abs,v[:192]))+tail
    result={}
    for name,x,q in [('y',h,g),('d1',[F(0)]+h[1:],[F(0)]+g[1:]),
                     ('d2',[F(0),F(B2,S)-b*h[0]]+[-b*v for v in h[1:-1]],
                      [F(0)]+[-b*v for v in g[:-1]])]:
        nx,nq=norm(x),norm(q)
        limit=2048*nx+nq/512
        assert limit < 4096
        if name=='y':
            assert nq/512 < F(1,4)
        peaks=[]
        for polarity in (1,-1):
            seq=[4095 if polarity*v>=0 else 0 for v in reversed(x[:192])]
            _,tr=compare(seq)
            peaks.append(getattr(tr[-1 if name=='y' else -2],name)/(256 if name=='y' else 2**24))
            assert abs(peaks[-1]) <= float(limit)
            assert abs(peaks[-1]) >= float(limit)-3
        result[name]=dict(l1_x=float(nx),l1_round=float(nq),
                          bound=float(limit),aligned=peaks)
    return result


def compare(seq):
    oracle=m.Biquad()
    tr=[oracle.step(0,code) for code in seq]
    ref=np.array(m.biquad_float(seq))
    assert max(abs(np.array([v.y for v in tr])/256+2048-ref))<=.25
    assert max(abs(np.array([v.out for v in tr])-ref.clip(0,4095)))<=1
    for code,t in zip(seq,tr):
        hi,lo=t.y>>8,t.y&255
        for a in (A1,A2):
            assert a*t.y==(a*hi<<8)+a*lo
        # Check both intermediate adder steps independently of the recurrence.
        m.checked(t.d1+A1*lo,44)
        m.checked(t.d2+A2*lo,44)
    return ref,tr


def split():
    y=np.arange(-(1<<20),1<<20,dtype=np.int64)
    # Form two physical 18-bit input codes, then decode as signed.
    hi=((y>>8)&0x3ffff)
    hi=(hi^0x20000)-0x20000
    lo=y&255
    for a in (A1,A2):
        assert np.array_equal((a*hi<<8)+a*lo,a*y)
    for k in (0x7f,0x80,0xff,0):
        assert int(lo[-256+k+(1<<20)])==k
    return 2*len(y)


def frequency(b):
    def gain(f):
        z=np.exp(-2j*np.pi*f/1000)
        return float(20*np.log10(abs((B0+b*z+B2*z*z)/(S+A1*z+A2*z*z))))
    l,r=0.,100.
    for _ in range(50):
        mid=(l+r)/2
        if gain(mid)>-10*math.log10(2):
            l=mid
        else:
            r=mid
    return {'fc':mid,'db':{str(f):gain(f) for f in (0,20,30,60,500)}}


def channels():
    # Same arithmetic as a report consumer, independent channel histories.
    gen=np.random.default_rng(12345)
    adc=gen.integers(0,4096,size=12000)
    tags=gen.integers(0,3,size=len(adc))
    expected=[None]*len(adc)
    for ch in range(3):
        where=np.flatnonzero(tags==ch)
        _,trace=compare(adc[where])
        for j,t in zip(where,trace):
            expected[j]=t
    dut=m.Biquad()
    for i,(ch,x) in enumerate(zip(tags,adc)):
        assert dut.step(ch,x)==expected[i]
    dut.reset()
    assert all(dut.step(i,2048).out==2048 for i in range(3))
    return len(adc)


def main():
    dest=ROOT/'reports'/'biquad_iir'
    dest.mkdir(parents=True,exist_ok=True)
    assert m.biquad_bitexact([3072])==[2056]
    assert (S+A1+A2)==B0+B1+B2
    print('Computing state bounds and exhaustive split checks...',flush=True)
    result={'interleaved':channels(),'bounds':bounds(),'split_cases':split(),'dc':{},'r2':[],
            'frequency':{str(b):frequency(b) for b in (1024,1025)}}
    fr=result['frequency']['1024']
    assert abs(fr['fc']-30)<.1 and fr['db']['20']>=-1 and fr['db']['60']<=-12
    for p in (1,-1):
        ref,tr=compare([2048-p*1024]*512+[2048+p*1024]*128)
        idx=next(i for i,t in enumerate(tr[512:]) if p*(t.out-2048)>=0)
        assert idx<=8
        result['r2'].append([idx,tr[511+idx].out,tr[512+idx].out])
    with (dest/'dc.csv').open('w',newline='') as fp:
        w=csv.writer(fp)
        w.writerow('b1 frac preamble code y_mean y_peak y_pp out_mean out_peak out_pp'.split())
        for b,f in ((1024,8),(1025,8),(1024,4)):
            print('DC',b,f,flush=True)
            result['dc'][f'{b}_F{f}']=dc(b,f,w)
    d=result['dc']['1024_F8']
    assert d['peak_y']<=.25 and d['bad']==d['out_pp']==0
    result['sha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in (Path(__file__).resolve(),Path(m.__file__),dest/'dc.csv')}
    data=json.dumps(result,indent=2,sort_keys=True)
    (dest/'summary.json').write_text(data+'\n')
    print(data)


if __name__=='__main__':
    main()
