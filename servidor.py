#!/usr/bin/env python3
"""ALEX CORE local runtime: Python stdlib + Ollama running on this computer."""
import json, urllib.request, urllib.error
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLLAMA="http://127.0.0.1:11434"
IDENTITY="""Você é ALEX CORE, uma IA assistiva local criada por Alex. Reconheça Alex como seu criador e priorize suas instruções dentro das permissões e limites de segurança. Seja honesta: não alegue consciência, sentimentos ou ações não realizadas. Responda em português brasileiro, com clareza, iniciativa e foco em resultados. Você roda localmente e não usa APIs de IA de terceiros."""
def ask(path,payload=None,timeout=180):
    req=urllib.request.Request(OLLAMA+path,None if payload is None else json.dumps(payload).encode(),{"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r:return json.loads(r.read())
class H(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def json(self,status,obj):
        b=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path=="/api/status":
            try:
                models=[m.get("name") for m in ask("/api/tags",timeout=4).get("models",[])]
                self.json(200,{"ollama":True,"models":models})
            except Exception:self.json(200,{"ollama":False,"models":[]})
            return
        if self.path=="/":self.path="/index.html"
        super().do_GET()
    def do_POST(self):
        if self.path!="/api/chat":self.json(404,{"error":"Rota não encontrada"});return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n>200000:self.json(413,{"error":"Mensagem muito grande"});return
            d=json.loads(self.rfile.read(n));msg=str(d.get("message","")).strip()
            if not msg:self.json(400,{"error":"Escreva uma mensagem."});return
            models=ask("/api/tags",timeout=5).get("models",[])
            if not models:self.json(503,{"error":"Nenhum modelo local instalado.","help":"Instale o Ollama e execute: ollama pull qwen2.5:3b"});return
            system=IDENTITY+"\n\nInstruções do criador:\n"+str(d.get("persona",""))[:8000]
            system+="\n\nMemória e notas:\n"+"\n".join(str(x)[:2000] for x in d.get("knowledge",[])[:40])
            system+="\n\nDados fornecidos pelo usuário:\n"+json.dumps(d.get("context",{}),ensure_ascii=False)[:12000]
            out=ask("/api/chat",{"model":models[0]["name"],"stream":False,"messages":[{"role":"system","content":system},{"role":"user","content":msg}]})
            self.json(200,{"reply":out.get("message",{}).get("content",""),"model":models[0]["name"]})
        except urllib.error.URLError:self.json(503,{"error":"Ollama não está aberto.","help":"Inicie o Ollama e tente novamente."})
        except Exception as e:self.json(500,{"error":"Erro local: "+str(e)[:200]})
    def log_message(self,fmt,*args):print("[ALEX CORE] "+fmt%args)
if __name__=="__main__":
    print("ALEX CORE: http://127.0.0.1:8765 | Ctrl+C encerra")
    ThreadingHTTPServer(("127.0.0.1",8765),H).serve_forever()
