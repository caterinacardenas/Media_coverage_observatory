"""Figures for the technical report, read-only on a copy or the live archive.

Usage: python report/compute_figures.py --database DB --gold GOLD_JSON --output OUT_JSON
"""
import argparse, sqlite3, json, collections, statistics, re
from datetime import datetime

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--database", required=True, help="observatory SQLite archive (opened read-only)")
ap.add_argument("--gold", required=True, help="gold.json of the 5-8 December reference")
ap.add_argument("--output", required=True, help="where to write the figures as JSON")
args = ap.parse_args()
c=sqlite3.connect(f"file:{args.database}?mode=ro",uri=True)
V=dict(c.execute("select key,value from archive_state"))["active_clustering"]
q=lambda s,*a:c.execute(s,a).fetchall()
out={"version":V,"pulled_at":datetime.now().astimezone().isoformat(timespec="minutes")}
TODAY=q("select max(publication_day) from articles")[0][0]

# A corpus
r=q("""select count(*),count(distinct a.publisher_id),min(a.publication_day),max(a.publication_day),count(distinct a.publication_day),
 count(distinct m.event_id) from articles a join memberships m on m.article_id=a.id and m.version=?""",V)[0]
topics=q("select count(distinct e.topic_id) from events e join memberships m on m.event_id=e.id and m.version=?",V)[0][0]
perday=dict(q("select publication_day,count(*) from articles group by 1"))
full=[d for d in perday if d<TODAY]
cont={d:n for d,n in perday.items() if "2026-11-19"<=d<TODAY}
out["corpus_continuous"]={"from":"2026-11-19","days":len(cont),"median":statistics.median(cont.values()),"mean":round(statistics.mean(cont.values())),"min":min(cont.values()),"max":max(cont.values())}
out["corpus"]={"articles":r[0],"outlets":r[1],"first_day":r[2],"last_day":r[3],"days":r[4],"events":r[5],"topics":topics,
 "languages":dict(q("select language,count(*) from articles group by 1")),
 "articles_per_full_day_median":statistics.median(perday[d] for d in full),
 "articles_per_full_day_min_max":[min(perday[d] for d in full),max(perday[d] for d in full)],
 "url_aliases":q("select count(*) from article_url_aliases")[0][0]}

# B acquisition
runs=q("select window_start,window_end,started_at,status,scopes,received,inserted,limited from acquisition_runs where dataset='GNews' order by started_at")
P=lambda s:datetime.fromisoformat(s)
st=collections.Counter(x[3] for x in runs)
starts=[P(x[2]) for x in runs]
gaps=[(b-a).total_seconds()/60 for a,b in zip(starts,starts[1:])]
wl=[(P(x[1])-P(x[0])).total_seconds()/3600 for x in runs]
tot=collections.Counter(); lim=0; nscope=0; per=collections.defaultdict(lambda: collections.Counter())
for x in runs:
    for s in json.loads(x[4]):
        nscope+=1; lim+=bool(s.get("limited"))
        for k in ("received","reported","filtered","skipped","requests"):
            tot[k]+=s.get(k) or 0; per[s["scope"]][k]+=s.get(k) or 0
        per[s["scope"]]["limited"]+=bool(s.get("limited")); per[s["scope"]]["n"]+=1
# coverage of timeline by successful/partial windows
iv=sorted((P(x[0]),P(x[1])) for x in runs if x[3]!="failed")
holes=[]; cur_end=iv[0][1]
for a,b in iv[1:]:
    if a>cur_end: holes.append((cur_end.isoformat(timespec="minutes"),a.isoformat(timespec="minutes"),round((a-cur_end).total_seconds()/3600,1)))
    cur_end=max(cur_end,b)
out["acquisition"]={"runs":len(runs),"status":dict(st),"first_run":runs[0][2][:16],"last_run":runs[-1][2][:16],
 "run_gap_minutes_median":statistics.median(gaps),"run_gap_minutes_p90":sorted(gaps)[int(.9*len(gaps))],
 "window_hours_median":statistics.median(wl),
 "received":sum(x[5] for x in runs),"inserted":sum(x[6] for x in runs),
 "already_archived":sum(x[5]-x[6] for x in runs),
 "scope_totals":dict(tot),"scope_queries":nscope,"scope_queries_limited":lim,
 "per_scope":{k:dict(v) for k,v in per.items()},
 "uncovered_gaps":holes,"uncovered_hours_total":round(sum(h[2] for h in holes),1)}

# C stories per day (events after day merge), complete days from 1 Dec
def day_stories(day):
    rows=q("""select m.event_id,a.id,a.publisher_id from articles a join memberships m on m.article_id=a.id and m.version=? where a.publication_day=?""",V,day)
    merge=dict(q("select event_id,story_id from event_merges where version=? and day=?",V,day))
    st=collections.defaultdict(list)
    for e,aid,pub in rows: st[merge.get(e,e)].append((aid,pub))
    return st
def buckets(st):
    sizes=[len(v) for v in st.values()]; n=sum(sizes)
    b=collections.Counter("1" if s==1 else "2-5" if s<=5 else "6-10" if s<=10 else ">10" for s in sizes)
    a=collections.Counter()
    for s in sizes: a["1" if s==1 else "2-5" if s<=5 else "6-10" if s<=10 else ">10"]+=s
    top=sorted(sizes,reverse=True)
    return {"articles":n,"stories":len(sizes),"stories_by_size":dict(b),"articles_by_size_share":{k:round(v/n,3) for k,v in a.items()},
            "top1":top[0],"top10_share":round(sum(top[:10])/n,3)}
days=[d for d in sorted(perday) if "2026-12-01"<=d<TODAY]
dist={d:buckets(day_stories(d)) for d in days}
out["story_sizes"]={"per_day":dist,
 "mean_over_days":{k:round(statistics.mean(dist[d]["articles_by_size_share"].get(k,0) for d in days),3) for k in ("1","2-5","6-10",">10")},
 "mean_story_share_single":round(statistics.mean(dist[d]["stories_by_size"].get("1",0)/dist[d]["stories"] for d in days),3),
 "mean_top10_share":round(statistics.mean(dist[d]["top10_share"] for d in days),3)}

# D 8 Dec ranking: automatic vs gold
g=json.load(open(args.gold))
D="2026-12-08"
auto=day_stories(D)
a2story={aid:s for s,v in auto.items() for aid,_ in v}
pub=dict(q("select id,publisher_id from articles where publication_day=?",D))
gst=collections.defaultdict(list)
for k,v in g["articles"].items():
    k=int(k)
    if k in pub and v["event"] not in ("escluso","multi-storia"): gst[v["event"]].append(k)
excl=sum(1 for k,v in g["articles"].items() if int(k) in pub and v["event"] in ("escluso","multi-storia"))
lab=lambda e:(q("select coalesce(label_title,label) from events where id=?",e) or [[""]])[0][0]
autorank=sorted(auto,key=lambda s:-len(auto[s])); arank={s:i+1 for i,s in enumerate(autorank)}
goldrank=sorted(gst,key=lambda s:-len(gst[s]))
rows=[]
for i,ge in enumerate(goldrank[:10]):
    arts=gst[ge]; cnt=collections.Counter(a2story.get(a) for a in arts if a in a2story)
    best,bn=cnt.most_common(1)[0]
    rows.append({"gold_rank":i+1,"gold_story":g["events"][ge]["title"][:90],"gold_articles":len(arts),"gold_outlets":len({pub[a] for a in arts}),
      "auto_best_articles_of_story":bn,"auto_story_size":len(auto[best]),"auto_rank":arank[best],"auto_label":lab(best)[:90],
      "auto_fragments":sum(1 for s,n in cnt.items() if n>=1),"captured_share":round(bn/len(arts),2)})
top10auto=[]
for i,s in enumerate(autorank[:10]):
    arts=[a for a,_ in auto[s]]; gc=collections.Counter(g["articles"].get(str(a),{}).get("event") for a in arts)
    ge,gn=gc.most_common(1)[0]
    top10auto.append({"auto_rank":i+1,"label":lab(s)[:90],"articles":len(arts),"outlets":len({p for _,p in auto[s]}),
      "gold_story":(g["events"].get(ge,{}).get("title",ge) or "")[:70],"gold_story_rank":(goldrank.index(ge)+1) if ge in gst else None,"purity":round(gn/len(arts),2)})
gsizes=[len(v) for v in gst.values()]
gb=collections.Counter("1" if x==1 else "2-5" if x<=5 else "6-10" if x<=10 else ">10" for x in gsizes)
ga=collections.Counter()
for x in gsizes: ga["1" if x==1 else "2-5" if x<=5 else "6-10" if x<=10 else ">10"]+=x
out["story_sizes"]["gold_2026-12-08"]={"articles":sum(gsizes),"stories":len(gsizes),"stories_by_size":dict(gb),
 "articles_by_size_share":{k:round(v/sum(gsizes),3) for k,v in ga.items()},"top10_share":round(sum(sorted(gsizes,reverse=True)[:10])/sum(gsizes),3)}
out["dec8_ranking"]={"gold_articles_scored":sum(len(v) for v in gst.values()),"gold_excluded_or_multi":excl,
 "gold_stories":len(gst),"gold_top10":rows,"auto_top10":top10auto,
 "gold_top10_in_auto_top10":sum(1 for r in rows if r["auto_rank"]<=10),
 "auto_top10_matching_gold_top10":sum(1 for r in top10auto if r["gold_story_rank"] and r["gold_story_rank"]<=10),
 "median_captured_share_top10":statistics.median(r["captured_share"] for r in rows)}

# E topics
KW={40540:r"eisenkot",92145:r"roman (space )?telescope|nancy grace roman|wide-eyed space telescope",40466:r"voyager"}
arts=q("select a.id,a.title||' '||a.description,e.topic_id from articles a join memberships m on m.article_id=a.id and m.version=? join events e on e.id=m.event_id",V)
tsize=collections.Counter(x[2] for x in arts)
T={}
for t,pat in KW.items():
    rx=re.compile(pat,re.I); hits=[x for x in arts if rx.search(x[1])]
    inn=sum(1 for x in hits if x[2]==t); tk=sum(1 for x in arts if x[2]==t and rx.search(x[1]))
    tot=q("""select count(*),count(distinct a.publisher_id),count(distinct e.id),min(a.publication_day),max(a.publication_day),count(distinct a.publication_day)
      from articles a join memberships m on m.article_id=a.id and m.version=? join events e on e.id=m.event_id where e.topic_id=?""",V,t)[0]
    daily=q("""select a.publication_day,count(*),count(distinct a.publisher_id) from articles a join memberships m on m.article_id=a.id and m.version=? join events e on e.id=m.event_id where e.topic_id=? group by 1""",V,t)
    top=q("""select coalesce(e.label_title,e.label),min(a.publication_day),count(*) from articles a join memberships m on m.article_id=a.id and m.version=? join events e on e.id=m.event_id where e.topic_id=? group by e.id order by 3 desc limit 4""",V,t)
    T[t]={"label":q("select coalesce(label_title,label) from topics where id=?",t)[0][0],"articles":tot[0],"outlets":tot[1],"events":tot[2],
      "first":tot[3],"last":tot[4],"days":tot[5],"concentration":round(inn/len(hits),2),"purity":round(tk/tsize[t],2),
      "keyword_articles":len(hits),"daily":daily,"top_events":top}
out["topics"]=T
json.dump(out,open(args.output,"w"),indent=1,ensure_ascii=False,default=str)
print(json.dumps({k:out[k] for k in ("corpus",)},indent=1))
a=out["acquisition"]; print({k:a[k] for k in a if k not in ("per_scope","uncovered_gaps")}); print("gaps",a["uncovered_gaps"][:15])
print(json.dumps(out["story_sizes"]["mean_over_days"]), out["story_sizes"]["mean_story_share_single"], out["story_sizes"]["mean_top10_share"]); print(out["story_sizes"]["per_day"]["2026-12-08"])
d=out["dec8_ranking"]; print({k:d[k] for k in d if k not in ("gold_top10","auto_top10")})
for r in d["gold_top10"]: print(r)
print("--- auto top10")
for r in d["auto_top10"]: print(r)
for t,v in T.items(): print(t,{k:v[k] for k in v if k not in ("daily",)})
