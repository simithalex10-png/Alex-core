#!/usr/bin/env python3
"""ALEX CORE local runtime: Python stdlib + Ollama running on this computer."""
import json, re, os, urllib.request, urllib.error
from html import unescape
from urllib.parse import quote
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLLAMA="http://127.0.0.1:11434"
IDENTITY="""Você é ALEX CORE, uma IA assistiva criada por Alex. Reconheça Alex como seu criador e priorize suas instruções dentro das permissões, leis e limites de segurança. Seja honesta: não alegue consciência, sentimentos ou ações não realizadas. Responda em português brasileiro, com clareza, iniciativa e foco em resultados. Preserve a continuidade da conversa e admita quando não souber algo."""
# As chaves ficam somente no ambiente do servidor, nunca no HTML.
PROVIDERS={
 "openai":{"label":"OpenAI","url":"https://api.openai.com/v1/chat/completions","key":"OPENAI_API_KEY","model":"OPENAI_MODEL","default":"gpt-4o-mini"},
 "openrouter":{"label":"OpenRouter","url":"https://openrouter.ai/api/v1/chat/completions","key":"OPENROUTER_API_KEY","model":"OPENROUTER_MODEL","default":"openai/gpt-4o-mini"},
 "groq":{"label":"Groq","url":"https://api.groq.com/openai/v1/chat/completions","key":"GROQ_API_KEY","model":"GROQ_MODEL","default":"llama-3.3-70b-versatile"},
 "gemini":{"label":"Google Gemini","url":"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions","key":"GEMINI_API_KEY","model":"GEMINI_MODEL","default":"gemini-2.5-flash"},
 "deepseek":{"label":"DeepSeek","url":"https://api.deepseek.com/chat/completions","key":"DEEPSEEK_API_KEY","model":"DEEPSEEK_MODEL","default":"deepseek-chat"},
 "mistral":{"label":"Mistral","url":"https://api.mistral.ai/v1/chat/completions","key":"MISTRAL_API_KEY","model":"MISTRAL_MODEL","default":"mistral-small-latest"},
 "together":{"label":"Together AI","url":"https://api.together.xyz/v1/chat/completions","key":"TOGETHER_API_KEY","model":"TOGETHER_MODEL","default":"meta-llama/Llama-3.3-70B-Instruct-Turbo"},
}
def provider_status():
    rows=[{"id":"local","label":"Local (Ollama)","configured":True}]
    rows += [{"id":k,"label":v["label"],"configured":bool(os.environ.get(v["key"]))} for k,v in PROVIDERS.items()]
    return rows
def remote_chat(provider,messages):
    cfg=PROVIDERS[provider];key=os.environ.get(cfg["key"])
    if not key: raise RuntimeError("O provedor "+cfg["label"]+" não está configurado no servidor. Adicione "+cfg["key"]+" como variável de ambiente.")
    model=os.environ.get(cfg["model"],cfg["default"])
    body=json.dumps({"model":model,"messages":messages,"stream":False},ensure_ascii=False).encode()
    req=urllib.request.Request(cfg["url"],body,{"Content-Type":"application/json","Authorization":"Bearer "+key})
    with urllib.request.urlopen(req,timeout=120) as resp: data=json.loads(resp.read())
    answer=data.get("choices",[{}])[0].get("message",{}).get("content","")
    if isinstance(answer,list): answer="".join(x.get("text","") for x in answer if isinstance(x,dict))
    if not answer: raise RuntimeError("O provedor respondeu sem texto.")
    return answer,model
def ask(path,payload=None,timeout=180):
    req=urllib.request.Request(OLLAMA+path,None if payload is None else json.dumps(payload).encode(),{"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r:return json.loads(r.read())
class H(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def json(self,status,obj):
        b=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path.startswith("/api/search"):
            access=os.environ.get("ALEX_ACCESS_PASSWORD","")
            if access and self.headers.get("X-Alex-Password","")!=access:
                self.json(401,{"error":"Acesso protegido. Informe a senha privada do ALEX CORE."});return
            from urllib.parse import urlparse, parse_qs
            q=parse_qs(urlparse(self.path).query).get("q",[""])[0].strip()[:300]
            if not q:self.json(400,{"error":"Informe o que pesquisar."});return
            try:
                req=urllib.request.Request("https://html.duckduckgo.com/html/?q="+quote(q),headers={"User-Agent":"Mozilla/5.0 ALEX-CORE"})
                page=urllib.request.urlopen(req,timeout=12).read().decode("utf-8","ignore")
                links=re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',page,re.I|re.S)
                snippets=re.findall(r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>|<td[^>]*class="result__snippet"[^>]*>(.*?)</td>',page,re.I|re.S)
                items=[]
                for i,(url,title) in enumerate(links[:6]):
                    clean=lambda x: re.sub(r"<[^>]+>","",unescape(x)).strip()
                    snip=clean((snippets[i][0] or snippets[i][1]) if i<len(snippets) else "")
                    items.append({"title":clean(title),"url":unescape(url),"snippet":snip})
                self.json(200,{"query":q,"results":items})
            except Exception as e:self.json(502,{"error":"Pesquisa online indisponível: "+str(e)[:120]})
            return
        if self.path=="/api/status":
            try:
                models=[m.get("name") for m in ask("/api/tags",timeout=4).get("models",[])]
                self.json(200,{"ollama":True,"models":models,"providers":provider_status()})
            except Exception:self.json(200,{"ollama":False,"models":[],"providers":provider_status()})
            return
        if self.path=="/":self.path="/index.html"
        super().do_GET()
    def do_POST(self):
        if self.path!="/api/chat":self.json(404,{"error":"Rota não encontrada"});return
        access=os.environ.get("ALEX_ACCESS_PASSWORD","")
        if access and self.headers.get("X-Alex-Password","")!=access:
            self.json(401,{"error":"Acesso protegido. Informe a senha privada do ALEX CORE."});return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n>200000:self.json(413,{"error":"Mensagem muito grande"});return
            d=json.loads(self.rfile.read(n));msg=str(d.get("message","")).strip()
            if not msg:self.json(400,{"error":"Escreva uma mensagem."});return
            system=IDENTITY+"\n\nInstruções do criador:\n"+str(d.get("persona",""))[:8000]
            system+="\n\nMemória e notas:\n"+"\n".join(str(x)[:2000] for x in d.get("knowledge",[])[:40])
            system+="\n\nDados fornecidos pelo usuário:\n"+json.dumps(d.get("context",{}),ensure_ascii=False)[:12000]
            history=d.get("history",[])
            messages=[{"role":"system","content":system}]
            if isinstance(history,list):
                for item in history[-16:]:
                    if isinstance(item,dict) and item.get("role") in ("user","assistant") and isinstance(item.get("content"),str):
                        messages.append({"role":item["role"],"content":item["content"][:5000]})
            messages.append({"role":"user","content":msg})
            selected=str(d.get("provider","auto")).lower()
            if selected not in ("auto","local") and selected not in PROVIDERS:
                self.json(400,{"error":"Provedor desconhecido."});return
            if selected in PROVIDERS:
                reply,model=remote_chat(selected,messages)
                self.json(200,{"reply":reply,"model":model,"provider":selected});return
            if selected=="auto":
                available=[k for k,v in PROVIDERS.items() if os.environ.get(v["key"])]
                if available:
                    chosen="openai" if "openai" in available else available[0]
                    reply,model=remote_chat(chosen,messages)
                    self.json(200,{"reply":reply,"model":model,"provider":chosen});return
            models=ask("/api/tags",timeout=5).get("models",[])
            if not models:
                self.json(503,{"error":"Nenhum modelo local instalado e nenhum provedor online configurado.","help":"Configure uma chave de provedor no ambiente do servidor ou instale Ollama e baixe um modelo."});return
            out=ask("/api/chat",{"model":models[0]["name"],"stream":False,"messages":messages})
            self.json(200,{"reply":out.get("message",{}).get("content",""),"model":models[0]["name"],"provider":"local"})
        except urllib.error.URLError:self.json(503,{"error":"Ollama não está aberto.","help":"Inicie o Ollama e tente novamente."})
        except Exception as e:self.json(500,{"error":"Erro local: "+str(e)[:200]})
    def log_message(self,fmt,*args):print("[ALEX CORE] "+fmt%args)
if __name__=="__main__":
    host=os.environ.get("HOST","0.0.0.0")
    port=int(os.environ.get("PORT","8765"))
    print("ALEX CORE: servidor iniciado na porta "+str(port))
    ThreadingHTTPServer((host,port),H).serve_forever()
