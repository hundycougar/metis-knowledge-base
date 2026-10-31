#!/usr/bin/env python3
"""Run the KG Phase 1 retrieval eval over ONE Metis stdio MCP session (read-only actor).

usage: kg_eval.py <eval.json> <out.json> <runspec> [<runspec> ...]
runspec: tool=assistant.knowledge.search[,mode=lexical|semantic|hybrid|default][,limit=10]
         tool=assistant.knowledge.context[,budget_tokens=2500]
Scores per question type: hit@1, hit@5, MRR@10 over distinct documents, plus ~tokens (chars/4)
of the top-5 passages (search) or of the whole bundle (context). Hybrid/context calls make one
logged rerank model call each (~$0.002).
"""
import json, subprocess, sys, threading, time, collections

CMD = ["/home/box/metis/bin/metis-remote-prod.sh", "--profile", "mcp", "run", "--rm", "--no-deps", "-T",
       "-e", "HERMES_MCP_ACTOR_ID=kg-eval", "-e", "METIS_MCP_READONLY=1", "mcp"]
# KG Phase 2: EVAL_ENV="METIS_KG_ALIASES=0,METIS_KG_SUMMARIES=0" scores the Phase 1 behaviour.
import os as _os
for _kv in filter(None, _os.environ.get("EVAL_ENV", "").split(",")):
    CMD[-1:-1] = ["-e", _kv]

class Session:
    def __init__(self):
        self.p = subprocess.Popen(CMD, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.n = 0
        self.call_raw("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "kg-eval", "version": "1"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"); self.p.stdin.flush()
    def call_raw(self, method, params):
        self.n += 1; i = self.n
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"); self.p.stdin.flush()
        t = threading.Timer(240, self.p.kill); t.start()
        try:
            for line in self.p.stdout:
                line = line.strip()
                if line.startswith("{"):
                    m = json.loads(line)
                    if m.get("id") == i:
                        if "error" in m: raise RuntimeError(m["error"])
                        return m["result"]
        finally: t.cancel()
        raise RuntimeError("server closed")
    def tool(self, name, args):
        r = self.call_raw("tools/call", {"name": name, "arguments": args})
        if r.get("isError"): raise RuntimeError(" ".join(c.get("text", "") for c in r.get("content", []))[:300])
        return r.get("structuredContent") or json.loads(r["content"][0]["text"])
    def close(self):
        self.p.stdin.close(); self.p.wait(60)

import re
def is_junk(text):
    body = re.sub(r"(?m)^\s*#{1,6}\s.*$", "", text or "").strip()
    return len(body) < 40

def ranked_docs(tool, out):
    if tool.endswith(".context"):
        return [s["document_id"] for s in out.get("sources", [])], len(json.dumps(out, ensure_ascii=False)) // 4
    docs, text = [], 0
    for r in out.get("results", []):
        if r["document_id"] not in docs:
            docs.append(r["document_id"])
            if len(docs) <= 5: text += len(r.get("text", ""))
    return docs, text // 4

def main():
    ev, outpath, specs = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3:]
    s = Session(); report = {"eval": ev["name"], "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "runs": []}
    for spec in specs:
        kv = dict(x.split("=", 1) for x in spec.split(",")); tool = kv.pop("tool")
        for k in ("limit", "budget_tokens"):
            if k in kv: kv[k] = int(kv[k])
        if kv.get("mode") == "default": kv.pop("mode")
        if tool.endswith(".search"): kv.setdefault("limit", 10)
        rows = []
        for q in ev["questions"]:
            t0 = time.time()
            try:
                out = s.tool(tool, {"query": q["q"], **kv}); err = None
            except Exception as e:  # noqa: BLE001
                out, err = {}, str(e)[:200]
            docs, toks = ranked_docs(tool, out)
            junk = sum(1 for r in out.get("results", [])[:10] if is_junk(r.get("text", "")))
            exp = set(q["expected_document_ids"])
            rank = next((i + 1 for i, d in enumerate(docs[:10]) if d in exp), None)
            rows.append({"id": q["id"], "type": q["type"], "rank": rank, "tokens": toks, "secs": round(time.time() - t0, 1), "err": err,
                         "top3": docs[:3], "mode": out.get("mode"), "junk_top10": junk})
        by = collections.defaultdict(list)
        for r in rows: by[r["type"]].append(r); by["ALL"].append(r)
        summ = {t: {"n": len(v), "hit1": sum(1 for r in v if r["rank"] == 1) / len(v), "hit5": sum(1 for r in v if r["rank"] and r["rank"] <= 5) / len(v),
                    "mrr10": round(sum(1 / r["rank"] for r in v if r["rank"]) / len(v), 3), "avg_tokens": round(sum(r["tokens"] for r in v) / len(v)),
                    "errors": sum(1 for r in v if r["err"]), "junk_top10": round(sum(r["junk_top10"] for r in v) / len(v), 2)} for t, v in by.items()}
        report["runs"].append({"spec": spec, "summary": summ, "rows": rows})
        a = summ["ALL"]; print(f"{spec}: hit@5 {a['hit5']:.0%} hit@1 {a['hit1']:.0%} MRR {a['mrr10']} tok {a['avg_tokens']} junk/10 {a['junk_top10']} err {a['errors']}", flush=True)
        for t in ("overview", "fact", "recent", "alias", "people", "crossdoc"):
            if t in summ: print(f"   {t:9s} hit@5 {summ[t]['hit5']:.0%} MRR {summ[t]['mrr10']}", flush=True)
    s.close(); json.dump(report, open(outpath, "w"), indent=1)

if __name__ == "__main__":
    main()
