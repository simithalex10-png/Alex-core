"""Persistência e ciclo de vida de agentes do ALEX CORE.

Escopo atual: um único proprietário administrativo ("owner"), compatível com a
autenticação existente. Não anuncia isolamento multiusuário inexistente.
"""
import json
import os
import threading
import time
import uuid

_LOCK = threading.RLock()
_READY = False
OWNER = "owner"
TASK_STATES = {"proposed", "pending_approval", "approved", "running", "paused", "completed", "failed", "cancelled"}
TERMINAL = {"completed", "failed", "cancelled"}


def _connect():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL não configurada.")
    import psycopg
    from psycopg.rows import dict_row
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return psycopg.connect(url, connect_timeout=8, row_factory=dict_row)


def ensure_schema():
    global _READY
    if _READY:
        return
    with _LOCK:
        if _READY:
            return
        statements = [
            """CREATE TABLE IF NOT EXISTS alex_agents (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'assistant', personality TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active', config JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(owner_id,id))""",
            """CREATE TABLE IF NOT EXISTS alex_agent_tasks (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, agent_id TEXT NOT NULL,
                title TEXT NOT NULL, description TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'normal',
                risk TEXT NOT NULL DEFAULT 'standard', status TEXT NOT NULL DEFAULT 'pending_approval',
                progress INTEGER NOT NULL DEFAULT 0, result TEXT NULL, error TEXT NULL,
                approved_by TEXT NULL, approved_at TIMESTAMPTZ NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS alex_agent_steps (
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL, owner_id TEXT NOT NULL,
                step_key TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending', result TEXT NULL,
                position INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE(owner_id,task_id,step_key))""",
            """CREATE TABLE IF NOT EXISTS alex_agent_runs (
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL, owner_id TEXT NOT NULL,
                status TEXT NOT NULL, started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                finished_at TIMESTAMPTZ NULL, error TEXT NULL, result TEXT NULL)""",
            """CREATE TABLE IF NOT EXISTS alex_agent_activity (
                id BIGSERIAL PRIMARY KEY, task_id TEXT NOT NULL, owner_id TEXT NOT NULL,
                actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS alex_agent_approvals (
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL, owner_id TEXT NOT NULL,
                approved_by TEXT NOT NULL, decision TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS alex_agent_results (
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL, owner_id TEXT NOT NULL,
                result_type TEXT NOT NULL DEFAULT 'summary', content TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
            "CREATE INDEX IF NOT EXISTS alex_agent_tasks_recent ON alex_agent_tasks(owner_id, status, updated_at DESC)",
            "CREATE INDEX IF NOT EXISTS alex_agent_activity_recent ON alex_agent_activity(owner_id, task_id, created_at DESC)",
            "CREATE INDEX IF NOT EXISTS alex_agent_runs_recent ON alex_agent_runs(owner_id, task_id, started_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_agent_messages (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, task_id TEXT NULL,
                sender_agent_id TEXT NOT NULL, recipient_agent_id TEXT NOT NULL,
                message_type TEXT NOT NULL, content TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
            "CREATE INDEX IF NOT EXISTS alex_agent_messages_recent ON alex_agent_messages(owner_id, task_id, created_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_agent_memory (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, agent_id TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'operational', content TEXT NOT NULL,
                importance INTEGER NOT NULL DEFAULT 3, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), UNIQUE(owner_id,agent_id,content))""",
            "CREATE INDEX IF NOT EXISTS alex_agent_memory_lookup ON alex_agent_memory(owner_id,agent_id,importance DESC,updated_at DESC)",
        ]
        with _connect() as conn, conn.cursor() as cur:
            # Serializa inicializações/migrações entre instâncias durante deploys.
            cur.execute("SELECT pg_advisory_xact_lock(1095515480,1129270853)")
            for sql in statements:
                cur.execute(sql)
            # Lock/alter the task table before the step table. Queue reads join in that order.
            cur.execute("ALTER TABLE alex_agent_tasks ADD COLUMN IF NOT EXISTS autonomy_cycle INTEGER NOT NULL DEFAULT 0")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS last_error TEXT NULL")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS next_attempt_at TIMESTAMPTZ NULL")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS agent_id TEXT NOT NULL DEFAULT 'frieren'")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS depends_on JSONB NOT NULL DEFAULT '[]'::jsonb")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS priority TEXT NOT NULL DEFAULT 'normal'")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS timeout_seconds INTEGER NOT NULL DEFAULT 60")
            cur.execute("ALTER TABLE alex_agent_steps ADD COLUMN IF NOT EXISTS idempotency_key TEXT")
            cur.execute("CREATE INDEX IF NOT EXISTS alex_agent_steps_queue ON alex_agent_steps(owner_id,status,priority,updated_at)")
            cur.execute("""CREATE TABLE IF NOT EXISTS alex_agent_reviews (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, task_id TEXT NOT NULL,
                cycle INTEGER NOT NULL DEFAULT 0, step_key TEXT NOT NULL DEFAULT '',
                reviewer_agent_id TEXT NOT NULL, review_type TEXT NOT NULL,
                decision TEXT NOT NULL, content JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE(owner_id,task_id,cycle,step_key,reviewer_agent_id,review_type))""")
            cur.execute("""CREATE TABLE IF NOT EXISTS alex_agent_plan_versions (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, task_id TEXT NOT NULL,
                version INTEGER NOT NULL, cycle INTEGER NOT NULL, reason TEXT NOT NULL,
                plan JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE(owner_id,task_id,version))""")
            cur.execute("""CREATE TABLE IF NOT EXISTS alex_agent_worker_heartbeats (
                worker_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('running','paused','stopped')),
                process_id INTEGER NOT NULL, details JSONB NOT NULL DEFAULT '{}'::jsonb,
                started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
            cur.execute("CREATE INDEX IF NOT EXISTS alex_agent_worker_heartbeats_recent ON alex_agent_worker_heartbeats(owner_id,updated_at DESC)")

            # Recupera tarefas primeiro e etapas depois para manter a ordem de locks
            # usada pelas operações da fila (task -> step) e evitar deadlocks.
            cur.execute("""UPDATE alex_agent_tasks SET status='approved',updated_at=NOW()
                WHERE status='running' AND owner_id=%s AND EXISTS
                (SELECT 1 FROM alex_agent_steps s WHERE s.task_id=alex_agent_tasks.id
                 AND s.owner_id=alex_agent_tasks.owner_id AND s.status='running'
                 AND s.updated_at < NOW() - INTERVAL '5 minutes')""", (OWNER,))
            cur.execute("""UPDATE alex_agent_steps SET status='pending',updated_at=NOW()
                WHERE status='running' AND owner_id=%s
                AND updated_at < NOW() - INTERVAL '5 minutes'
                AND task_id IN (SELECT id FROM alex_agent_tasks
                    WHERE owner_id=%s AND status='approved')""", (OWNER,OWNER))
            cur.execute("""UPDATE alex_agent_runs SET status='queued',finished_at=NULL
                WHERE status='running' AND owner_id=%s AND task_id IN
                (SELECT id FROM alex_agent_tasks WHERE owner_id=%s AND status='approved')""", (OWNER,OWNER))
            from agent_collaboration import AGENTS, LEGACY_AGENT_ALIASES
            for agent_id, profile in AGENTS.items():
                cur.execute("""INSERT INTO alex_agents(id,owner_id,name,role,personality,status,config)
                    VALUES(%s,%s,%s,%s,%s,'active',%s::jsonb)
                    ON CONFLICT(owner_id,id) DO NOTHING""",
                    (agent_id, OWNER, profile["name"], profile["role"],
                     profile["personality"],
                     json.dumps({"autonomy":"approval_gated","tools":profile["tools"]}, ensure_ascii=False)))
            # Atualiza apenas a personalidade padrão antiga da Frieren; personalizações do admin são preservadas.
            cur.execute("""UPDATE alex_agents SET role='coordinator',personality=%s,updated_at=NOW()
                WHERE owner_id=%s AND id='frieren' AND personality LIKE 'Maga élfica fictícia%'""",
                (AGENTS["frieren"]["personality"], OWNER))
            legacy_ids = list(LEGACY_AGENT_ALIASES)
            if legacy_ids:
                # Mantém perfis e histórico antigos para compatibilidade, sem apagar dados.
                cur.execute("""UPDATE alex_agents SET status='inactive',updated_at=NOW()
                    WHERE owner_id=%s AND id=ANY(%s)""", (OWNER, legacy_ids))
        _READY = True


def _task(cur, task_id):
    cur.execute("""SELECT id,agent_id,title,description,priority,risk,status,progress,result,error,autonomy_cycle,
        approved_by,approved_at,created_at,updated_at FROM alex_agent_tasks
        WHERE owner_id=%s AND id=%s""", (OWNER, task_id))
    task = cur.fetchone()
    if not task:
        return None
    cur.execute("""SELECT id,step_key,title,detail,status,result,position,updated_at,
        agent_id,depends_on,priority,attempts,timeout_seconds,last_error
        FROM alex_agent_steps WHERE owner_id=%s AND task_id=%s ORDER BY position""", (OWNER, task_id))
    task["steps"] = cur.fetchall()
    cur.execute("""SELECT id,actor,action,detail,created_at FROM alex_agent_activity
        WHERE owner_id=%s AND task_id=%s ORDER BY created_at DESC LIMIT 50""", (OWNER, task_id))
    task["activity"] = cur.fetchall()
    return task


def create_task(plan, priority="normal"):
    ensure_schema()
    task_id = str(uuid.uuid4())
    title = plan["title"]
    description = plan["description"]
    status = "pending_approval"
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT COUNT(*) AS active FROM alex_agent_tasks
            WHERE owner_id=%s AND status IN ('pending_approval','approved','running','paused')""", (OWNER,))
        if cur.fetchone()["active"] >= 5:
            raise ValueError("Limite de 5 tarefas ativas atingido. Conclua ou cancele uma tarefa antes de criar outra.")
        cur.execute("""INSERT INTO alex_agent_tasks
            (id,owner_id,agent_id,title,description,priority,risk,status)
            VALUES(%s,%s,'frieren',%s,%s,%s,%s,%s)""",
            (task_id, OWNER, title, description, priority if priority in ("low","normal","high") else "normal", plan["risk"], status))
        for position, step in enumerate(plan["steps"], 1):
            cur.execute("""INSERT INTO alex_agent_steps
                (id,task_id,owner_id,step_key,title,detail,status,position,agent_id,depends_on,priority,timeout_seconds,idempotency_key)
                VALUES(%s,%s,%s,%s,%s,%s,'pending',%s,%s,%s::jsonb,%s,%s,%s)""",
                (str(uuid.uuid4()), task_id, OWNER, step["id"], step["title"], step["detail"], position,
                 step.get("agent_id","frieren"), json.dumps(step.get("depends_on",[])), step.get("priority","normal"),
                 max(10,min(120,int(step.get("timeout_seconds",60)))), task_id+":"+step["id"]))
        initial_plan=[{"id":step["id"],"title":step["title"],"agent_id":step.get("agent_id","frieren"),
                       "depends_on":step.get("depends_on",[]),"tool":json.loads(step["detail"]).get("tool","")}
                      for step in plan["steps"]]
        cur.execute("""INSERT INTO alex_agent_plan_versions(id,owner_id,task_id,version,cycle,reason,plan)
            VALUES(%s,%s,%s,1,0,'Plano inicial gerado e validado pelo Gemini',%s::jsonb)""",
            (str(uuid.uuid4()),OWNER,task_id,json.dumps(initial_plan,ensure_ascii=False)))
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            VALUES(%s,%s,'admin','created','Tarefa criada e enviada para aprovação.')""", (task_id, OWNER))
        return _task(cur, task_id)


def list_tasks(status=""):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        if status and status in TASK_STATES:
            cur.execute("""SELECT id,agent_id,title,description,priority,risk,status,progress,result,error,autonomy_cycle,
                approved_by,approved_at,created_at,updated_at FROM alex_agent_tasks
                WHERE owner_id=%s AND status=%s ORDER BY updated_at DESC LIMIT 100""", (OWNER,status))
        else:
            cur.execute("""SELECT id,agent_id,title,description,priority,risk,status,progress,result,error,autonomy_cycle,
                approved_by,approved_at,created_at,updated_at FROM alex_agent_tasks
                WHERE owner_id=%s ORDER BY updated_at DESC LIMIT 100""", (OWNER,))
        tasks = cur.fetchall()
        for item in tasks:
            cur.execute("SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE status='completed') AS done FROM alex_agent_steps WHERE owner_id=%s AND task_id=%s", (OWNER,item["id"]))
            counts = cur.fetchone()
            item["steps_total"] = counts["total"]
            item["steps_done"] = counts["done"]
        return tasks


def get_task(task_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        return _task(cur, task_id)


def task_action(task_id, action, actor="admin", note=""):
    ensure_schema()
    transitions = {
        "approve": ({"pending_approval","proposed"}, "approved"),
        "reject": ({"pending_approval","proposed"}, "cancelled"),
        "pause": ({"approved","running"}, "paused"),
        "resume": ({"paused"}, "approved"),
        "cancel": ({"pending_approval","proposed","approved","running","paused"}, "cancelled"),
    }
    if action not in transitions:
        raise ValueError("Ação de tarefa inválida.")
    allowed, target = transitions[action]
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT status,risk FROM alex_agent_tasks WHERE owner_id=%s AND id=%s FOR UPDATE", (OWNER,task_id))
        current = cur.fetchone()
        if not current:
            return None
        if action == "approve" and current["risk"] == "critical" and str(note).strip() != "CONFIRMO RISCO CRÍTICO":
            raise ValueError("Missão crítica exige confirmação adicional: CONFIRMO RISCO CRÍTICO.")
        if current["status"] not in allowed:
            raise ValueError("A tarefa não permite essa ação no estado atual.")
        cur.execute("""UPDATE alex_agent_tasks SET status=%s,
            approved_by=CASE WHEN %s='approve' THEN %s ELSE approved_by END,
            approved_at=CASE WHEN %s='approve' THEN NOW() ELSE approved_at END,
            updated_at=NOW() WHERE owner_id=%s AND id=%s""",
            (target, action, actor, action, OWNER, task_id))
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            VALUES(%s,%s,%s,%s,%s)""", (task_id,OWNER,actor,action,note[:500]))
        if action in ("approve","reject"):
            cur.execute("""INSERT INTO alex_agent_approvals(id,task_id,owner_id,approved_by,decision,note)
                VALUES(%s,%s,%s,%s,%s,%s)""",
                (str(uuid.uuid4()),task_id,OWNER,actor,"approved" if action=="approve" else "rejected",note[:500]))
        if action == "approve":
            cur.execute("INSERT INTO alex_agent_runs(id,task_id,owner_id,status) VALUES(%s,%s,%s,'queued')",
                        (str(uuid.uuid4()),task_id,OWNER))
        elif action in ("pause","resume","cancel","reject"):
            run_state = "paused" if action == "pause" else "queued" if action == "resume" else "cancelled"
            cur.execute("""UPDATE alex_agent_runs SET status=%s,
                finished_at=CASE WHEN %s='cancelled' THEN NOW() ELSE finished_at END
                WHERE task_id=%s AND owner_id=%s AND status IN ('queued','running','paused')""",
                (run_state,run_state,task_id,OWNER))
        return _task(cur,task_id)


def _advance_task_unlocked(task_id, actor="admin"):
    """Executa uma ferramenta autorizada em uma única etapa, com claim atômico."""
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT status FROM alex_agent_tasks WHERE owner_id=%s AND id=%s FOR UPDATE", (OWNER,task_id))
        task = cur.fetchone()
        if not task:
            return None
        if task["status"] not in ("approved","running"):
            raise ValueError("A tarefa precisa estar aprovada e não pausada.")
        cur.execute("""SELECT s.id,s.step_key,s.title,s.detail,s.agent_id,s.depends_on,s.timeout_seconds
            FROM alex_agent_steps s
            WHERE s.owner_id=%s AND s.task_id=%s AND s.status='pending'
            AND (s.next_attempt_at IS NULL OR s.next_attempt_at<=NOW())
            AND NOT EXISTS (
                SELECT 1 FROM jsonb_array_elements_text(s.depends_on) dep(step_key)
                WHERE NOT EXISTS (SELECT 1 FROM alex_agent_steps d WHERE d.owner_id=s.owner_id
                    AND d.task_id=s.task_id AND d.step_key=dep.step_key AND d.status='completed')
            )
            ORDER BY CASE s.priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,
                     s.position LIMIT 1 FOR UPDATE SKIP LOCKED""", (OWNER,task_id))
        step = cur.fetchone()
        if not step:
            raise ValueError("Não há etapas pendentes para executar.")
        cur.execute("UPDATE alex_agent_steps SET status='running',attempts=attempts+1,last_error=NULL,next_attempt_at=NULL,updated_at=NOW() WHERE id=%s AND owner_id=%s AND status='pending'", (step["id"],OWNER))
        if cur.rowcount != 1:
            raise ValueError("Esta etapa já foi reivindicada por outra execução.")
        cur.execute("UPDATE alex_agent_tasks SET status='running',updated_at=NOW() WHERE owner_id=%s AND id=%s", (OWNER,task_id))
        cur.execute("""UPDATE alex_agent_runs SET status='running'
            WHERE task_id=%s AND owner_id=%s AND status='queued'""", (task_id,OWNER))
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            VALUES(%s,%s,%s,'step_started',%s)""", (task_id,OWNER,actor,step["title"]))
    try:
        import json
        from agent_tools import run_tool
        spec = json.loads(step["detail"])
        tool_name = spec.get("tool")
        arguments = spec.get("arguments", {})
        from agent_collaboration import agent_for_tool, allowed_tool
        specialist_id = str(step.get("agent_id") or agent_for_tool(tool_name))
        if not allowed_tool(specialist_id, tool_name):
            raise PermissionError("A ferramenta não está autorizada para o agente especialista.")
        result = run_tool(tool_name, arguments, timeout_seconds=step.get("timeout_seconds",60))
        result_text = json.dumps(result,ensure_ascii=False,default=str)[:12000]
    except Exception as exc:
        fail_task(task_id, type(exc).__name__+": "+str(exc)[:800], actor="executor", step_id=step["id"])
        raise RuntimeError("A ferramenta da etapa falhou: "+type(exc).__name__+": "+str(exc)[:180]) from None
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT status FROM alex_agent_tasks WHERE owner_id=%s AND id=%s FOR UPDATE", (OWNER,task_id))
        current = cur.fetchone()
        if not current or current["status"] not in ("approved","running"):
            interrupted = "cancelled" if current and current["status"] in ("cancelled", "failed") else "pending"
            cur.execute("UPDATE alex_agent_steps SET status=%s,updated_at=NOW() WHERE id=%s AND owner_id=%s AND status='running'", (interrupted,step["id"],OWNER))
            cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
                VALUES(%s,%s,'executor','step_interrupted',%s)""", (task_id,OWNER,"Resultado descartado porque a tarefa foi pausada ou cancelada durante a etapa."))
            return _task(cur,task_id)
        cur.execute("""UPDATE alex_agent_steps SET status='completed',result=%s,updated_at=NOW()
            WHERE id=%s AND owner_id=%s AND status='running'""", (result_text,step["id"],OWNER))
        if cur.rowcount != 1:
            raise RuntimeError("A etapa perdeu sua reserva de execução; resultado não foi aplicado.")
        cur.execute("""SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE status='completed') AS done
            FROM alex_agent_steps WHERE owner_id=%s AND task_id=%s""", (OWNER,task_id))
        counts=cur.fetchone()
        progress=int(counts["done"]*100/max(1,counts["total"]))
        finished=progress>=100
        summary=("Execução concluída. "+step["title"]+": "+result_text[:3500]) if finished else None
        cur.execute("""UPDATE alex_agent_tasks SET status=%s,progress=%s,
            result=CASE WHEN %s THEN %s ELSE result END,updated_at=NOW()
            WHERE owner_id=%s AND id=%s""",
            ("completed" if finished else "running",progress,finished,summary,OWNER,task_id))
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            VALUES(%s,%s,%s,'step_completed',%s)""",
            (task_id,OWNER,actor,step["title"]+": "+result_text[:1000]))
        if finished:
            cur.execute("""UPDATE alex_agent_runs SET status='completed',finished_at=NOW(),result=%s
                WHERE task_id=%s AND owner_id=%s AND status='running'""", (summary,task_id,OWNER))
            cur.execute("""INSERT INTO alex_agent_results(id,task_id,owner_id,result_type,content)
                VALUES(%s,%s,%s,'tool_execution',%s)""", (str(uuid.uuid4()),task_id,OWNER,summary or "Concluído"))
        result = _task(cur,task_id)
        if result is not None:
            result["executed_step_key"] = step["step_key"]
        return result

def fail_task(task_id, message, actor="system", step_id=None):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT status FROM alex_agent_tasks WHERE owner_id=%s AND id=%s FOR UPDATE",(OWNER,task_id))
        task=cur.fetchone()
        if not task or task["status"] not in ("approved","running"):
            cur.execute("""UPDATE alex_agent_steps SET status=%s,updated_at=NOW()
                WHERE owner_id=%s AND task_id=%s AND status='running'""",
                ("cancelled" if task and task["status"] in ("cancelled","failed") else "pending",OWNER,task_id))
            return False
        if step_id:
            cur.execute("""SELECT id,attempts FROM alex_agent_steps
                WHERE owner_id=%s AND task_id=%s AND id=%s AND status='running' FOR UPDATE""",
                (OWNER,task_id,str(step_id)[:100]))
        else:
            cur.execute("""SELECT id,attempts FROM alex_agent_steps
                WHERE owner_id=%s AND task_id=%s AND status='running' ORDER BY updated_at DESC LIMIT 1 FOR UPDATE""",
                (OWNER,task_id))
        step=cur.fetchone()
        if not step:
            return False
        if step["attempts"] < 3:
            delay = 5 * (2 ** (step["attempts"] - 1))
            cur.execute("""UPDATE alex_agent_steps SET status='pending',last_error=%s,
                next_attempt_at=NOW() + (%s * INTERVAL '1 second'),updated_at=NOW()
                WHERE id=%s AND owner_id=%s""",(str(message)[:1000],delay,step["id"],OWNER))
            cur.execute("""UPDATE alex_agent_tasks SET status='approved',error=%s,updated_at=NOW()
                WHERE owner_id=%s AND id=%s""",(str(message)[:1000],OWNER,task_id))
            cur.execute("""UPDATE alex_agent_runs SET status='queued',error=%s
                WHERE task_id=%s AND owner_id=%s AND status IN ('queued','running')""",(str(message)[:1000],task_id,OWNER))
            action="retry_scheduled"
            detail="Tentativa "+str(step["attempts"])+" de 3. Nova tentativa em "+str(delay)+"s: "+str(message)[:350]
        else:
            cur.execute("""UPDATE alex_agent_steps SET status='failed',last_error=%s,updated_at=NOW()
                WHERE id=%s AND owner_id=%s""",(str(message)[:1000],step["id"],OWNER))
            cur.execute("""UPDATE alex_agent_tasks SET status='failed',error=%s,updated_at=NOW()
                WHERE owner_id=%s AND id=%s AND status IN ('approved','running')""",(str(message)[:1000],OWNER,task_id))
            cur.execute("""UPDATE alex_agent_runs SET status='failed',finished_at=NOW(),error=%s
                WHERE task_id=%s AND owner_id=%s AND status IN ('queued','running')""",(str(message)[:1000],task_id,OWNER))
            # Etapas ainda não iniciadas não podem permanecer pendentes em uma missão terminal.
            # Etapas em execução são encerradas pelo próprio worker ao observar o estado failed.
            cur.execute("""UPDATE alex_agent_steps SET status='cancelled',updated_at=NOW()
                WHERE owner_id=%s AND task_id=%s AND status='pending'""",(OWNER,task_id))
            action="failed"
            detail=str(message)[:500]
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            VALUES(%s,%s,%s,%s,%s)""",(task_id,OWNER,actor,action,detail))
        return True



def record_agent_review(task_id, cycle, step_key, reviewer_agent_id, review_type, decision, content):
    """Persiste revisão idempotente e impede o agente avaliado de assinar sua própria auditoria."""
    ensure_schema()
    from agent_collaboration import AGENT_IDS, LEGACY_AGENT_ALIASES, resolve_agent_id
    reviewer_raw = str(reviewer_agent_id)[:80]
    if reviewer_raw not in set(AGENT_IDS) | set(LEGACY_AGENT_ALIASES):
        raise ValueError("Revisor inválido.")
    reviewer = resolve_agent_id(reviewer_raw)
    kind = str(review_type)[:40]
    if kind == "audit" and reviewer != "security":
        raise PermissionError("Somente Security pode registrar uma auditoria.")
    if kind == "step" and reviewer not in AGENT_IDS:
        raise ValueError("Revisor inválido.")
    if decision not in ("reviewed","approved","approved_with_notes","rejected","awaiting_evidence","complete","replan","reject"):
        raise ValueError("Decisão de revisão inválida.")
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_agent_reviews
            (id,owner_id,task_id,cycle,step_key,reviewer_agent_id,review_type,decision,content)
            SELECT %s,%s,id,%s,%s,%s,%s,%s,%s::jsonb FROM alex_agent_tasks
            WHERE owner_id=%s AND id=%s
            ON CONFLICT(owner_id,task_id,cycle,step_key,reviewer_agent_id,review_type) DO NOTHING""",
            (str(uuid.uuid4()),OWNER,int(cycle),str(step_key)[:80],reviewer,kind,decision,
             json.dumps(content,ensure_ascii=False)[:10000],OWNER,str(task_id)[:100]))
        return cur.rowcount == 1


def hold_task_for_audit(task_id, reason):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE alex_agent_tasks SET status='paused',error=%s,updated_at=NOW() WHERE owner_id=%s AND id=%s AND status='completed'",
                    (str(reason)[:1000],OWNER,task_id))
        if cur.rowcount:
            cur.execute("UPDATE alex_agent_runs SET status='paused' WHERE owner_id=%s AND task_id=%s AND status IN ('running','queued','completed')",(OWNER,task_id))
            cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
                VALUES(%s,%s,'security','awaiting_evidence',%s)""",(task_id,OWNER,str(reason)[:1000]))
        return cur.rowcount == 1


def reject_task_after_audit(task_id, reason):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE alex_agent_tasks SET status='failed',error=%s,updated_at=NOW() WHERE owner_id=%s AND id=%s AND status='completed'",
                    (str(reason)[:1000],OWNER,task_id))
        if cur.rowcount:
            cur.execute("UPDATE alex_agent_runs SET status='failed',finished_at=NOW(),error=%s WHERE owner_id=%s AND task_id=%s AND status IN ('running','queued','paused','completed')",(str(reason)[:1000],OWNER,task_id))
            cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
                VALUES(%s,%s,'security','mission_rejected',%s)""",(task_id,OWNER,str(reason)[:1000]))
        return cur.rowcount == 1


def append_replan(task_id, normalized_steps, reason, max_cycles=3):
    """Acrescenta subtarefas novas em transação; somente IDs novos e DAG validado."""
    ensure_schema()
    if not isinstance(normalized_steps,list) or not 1 <= len(normalized_steps) <= 6:
        raise ValueError("Replanejamento precisa conter de 1 a 6 novas etapas.")
    from agent_orchestrator import validate_plan_steps
    payload = [{
        "id":s["id"],"title":s["title"],"tool":s["tool"],"arguments":s["arguments"],
        "agent_id":s["agent_id"],"depends_on":s.get("depends_on",[]),
        "priority":s.get("priority","normal"),"timeout_seconds":s.get("timeout_seconds",60)
    } for s in normalized_steps]
    normalized = validate_plan_steps(payload,max_steps=6)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT status,autonomy_cycle FROM alex_agent_tasks WHERE owner_id=%s AND id=%s FOR UPDATE",(OWNER,task_id))
        task=cur.fetchone()
        if not task or task["status"] not in ("completed","paused"):
            raise ValueError("Missão não está em estado válido para replanejar.")
        cycle=int(task.get("autonomy_cycle") or 0)
        if cycle >= max(1,min(3,int(max_cycles))):
            raise ValueError("Limite de ciclos autônomos atingido.")
        cur.execute("SELECT step_key,status FROM alex_agent_steps WHERE owner_id=%s AND task_id=%s",(OWNER,task_id))
        existing=cur.fetchall()
        known={row["step_key"] for row in existing}
        completed={row["step_key"] for row in existing if row["status"]=="completed"}
        if any(s["id"] in known for s in normalized):
            raise ValueError("O replanejamento tentou duplicar uma subtarefa existente.")
        for s in normalized:
            if any(dep not in {x["id"] for x in normalized} and dep not in completed for dep in s["depends_on"]):
                raise ValueError("Nova subtarefa depende de etapa anterior ainda não concluída.")
        cur.execute("SELECT COALESCE(MAX(position),0) AS position FROM alex_agent_steps WHERE owner_id=%s AND task_id=%s",(OWNER,task_id))
        position=cur.fetchone()["position"]
        for s in normalized:
            detail=json.dumps({"tool":s["tool"],"arguments":s["arguments"]},ensure_ascii=False)
            cur.execute("""INSERT INTO alex_agent_steps
                (id,task_id,owner_id,step_key,title,detail,status,position,agent_id,depends_on,priority,timeout_seconds,idempotency_key)
                VALUES(%s,%s,%s,%s,%s,%s,'pending',%s,%s,%s::jsonb,%s,%s,%s)""",
                (str(uuid.uuid4()),task_id,OWNER,s["id"],s["title"],detail,position+1,s["agent_id"],
                 json.dumps(s["depends_on"]),s["priority"],s["timeout_seconds"],task_id+":"+s["id"]))
            position+=1
        next_cycle=cycle+1
        cur.execute("UPDATE alex_agent_tasks SET status='approved',autonomy_cycle=%s,error=NULL,updated_at=NOW() WHERE owner_id=%s AND id=%s",
                    (next_cycle,OWNER,task_id))
        cur.execute("UPDATE alex_agent_runs SET status='queued',finished_at=NULL WHERE owner_id=%s AND task_id=%s AND status IN ('paused','completed','failed')",(OWNER,task_id))
        if cur.rowcount == 0:
            cur.execute("INSERT INTO alex_agent_runs(id,task_id,owner_id,status) VALUES(%s,%s,%s,'queued')",(str(uuid.uuid4()),task_id,OWNER))
        cur.execute("SELECT COALESCE(MAX(version),0)+1 AS version FROM alex_agent_plan_versions WHERE owner_id=%s AND task_id=%s",(OWNER,task_id))
        version=cur.fetchone()["version"]
        plan=[{"id":s["id"],"title":s["title"],"agent_id":s["agent_id"],"depends_on":s["depends_on"],"tool":s["tool"]} for s in normalized]
        cur.execute("""INSERT INTO alex_agent_plan_versions(id,owner_id,task_id,version,cycle,reason,plan)
            VALUES(%s,%s,%s,%s,%s,%s,%s::jsonb)""",
            (str(uuid.uuid4()),OWNER,task_id,version,next_cycle,str(reason)[:1000],json.dumps(plan,ensure_ascii=False)))
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            VALUES(%s,%s,'frieren','mission_replanned',%s)""",
            (task_id,OWNER,"Ciclo "+str(next_cycle)+": "+str(reason)[:800]))
        cur.execute("SELECT COUNT(*) AS total,COUNT(*) FILTER (WHERE status='completed') AS done FROM alex_agent_steps WHERE owner_id=%s AND task_id=%s",(OWNER,task_id))
        counts=cur.fetchone()
        progress=int(counts["done"]*100/max(1,counts["total"]))
        cur.execute("UPDATE alex_agent_tasks SET progress=%s WHERE owner_id=%s AND id=%s",(progress,OWNER,task_id))
        return {"cycle":next_cycle,"version":version,"added":len(normalized)}


def list_plan_versions(task_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT version,cycle,reason,plan,created_at FROM alex_agent_plan_versions
            WHERE owner_id=%s AND task_id=%s ORDER BY version DESC LIMIT 20""",(OWNER,str(task_id)[:100]))
        return cur.fetchall()


def list_agent_reviews(task_id, limit=50):
    ensure_schema()
    limit=max(1,min(100,int(limit)))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT cycle,step_key,reviewer_agent_id,review_type,decision,content,created_at
            FROM alex_agent_reviews WHERE owner_id=%s AND task_id=%s ORDER BY created_at DESC LIMIT %s""",
            (OWNER,str(task_id)[:100],limit))
        return cur.fetchall()


def list_agents():
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,name,role,personality,status,config,created_at,updated_at
            FROM alex_agents WHERE owner_id=%s AND status='active' ORDER BY created_at""", (OWNER,))
        return cur.fetchall()


def record_result(task_id, content, actor="admin"):
    ensure_schema()
    content = str(content or "").strip()[:5000]
    if not content:
        raise ValueError("Informe o resultado.")
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT status FROM alex_agent_tasks WHERE owner_id=%s AND id=%s FOR UPDATE", (OWNER,task_id))
        task = cur.fetchone()
        if not task:
            return None
        cur.execute("""INSERT INTO alex_agent_results(id,task_id,owner_id,result_type,content)
            VALUES(%s,%s,%s,'manual_result',%s)""", (str(uuid.uuid4()),task_id,OWNER,content))
        cur.execute("""UPDATE alex_agent_tasks SET result=%s,updated_at=NOW()
            WHERE owner_id=%s AND id=%s""", (content,OWNER,task_id))
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            VALUES(%s,%s,%s,'result_recorded',%s)""", (task_id,OWNER,actor,content[:500]))
        return _task(cur,task_id)


def update_agent_profile(agent_id, changes):
    ensure_schema()
    allowed = {"personality","communication_style","simulated_state","active_objectives","model"}
    if not isinstance(changes, dict) or set(changes)-allowed:
        raise ValueError("Configuração de agente contém campos não permitidos.")
    personality = str(changes.get("personality","")).strip()[:2000]
    if "personality" in changes and not personality:
        raise ValueError("A personalidade não pode ficar vazia.")
    safe = {}
    for key in ("communication_style","simulated_state","model"):
        if key in changes:
            value = str(changes[key]).strip()[:160]
            if key == "simulated_state" and value not in ("calm","curious","focused","reflective","playful"):
                raise ValueError("Estado comportamental inválido.")
            safe[key] = value
    if "active_objectives" in changes:
        objectives = changes["active_objectives"]
        if not isinstance(objectives,list) or len(objectives)>10:
            raise ValueError("Informe até 10 objetivos.")
        safe["active_objectives"] = [str(value).strip()[:180] for value in objectives if str(value).strip()]
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT config,personality FROM alex_agents WHERE owner_id=%s AND id=%s FOR UPDATE",(OWNER,agent_id))
        row=cur.fetchone()
        if not row:
            return None
        config=row["config"] or {}
        if personality:
            row["personality"]=personality
        config.update(safe)
        cur.execute("""UPDATE alex_agents SET personality=%s,config=%s::jsonb,updated_at=NOW()
            WHERE owner_id=%s AND id=%s""",(row["personality"],json.dumps(config,ensure_ascii=False),OWNER,agent_id))
        cur.execute("SELECT id,name,role,personality,status,config,created_at,updated_at FROM alex_agents WHERE owner_id=%s AND id=%s",(OWNER,agent_id))
        return cur.fetchone()



def list_runnable_tasks(limit=5):
    """Lista tarefas prontas; repete deadlocks transitórios durante deploys concorrentes."""
    ensure_schema()
    limit=max(1,min(5,int(limit)))
    query="""SELECT t.id FROM alex_agent_tasks t
        WHERE t.owner_id=%s AND t.status IN ('approved','running')
        AND EXISTS (SELECT 1 FROM alex_agent_runs r WHERE r.task_id=t.id
            AND r.owner_id=t.owner_id AND r.status IN ('queued','running'))
        AND EXISTS (SELECT 1 FROM alex_agent_steps s WHERE s.task_id=t.id
            AND s.owner_id=t.owner_id AND s.status='pending'
            AND (s.next_attempt_at IS NULL OR s.next_attempt_at<=NOW())
            AND NOT EXISTS (
                SELECT 1 FROM jsonb_array_elements_text(s.depends_on) dep(step_key)
                WHERE NOT EXISTS (SELECT 1 FROM alex_agent_steps d WHERE d.owner_id=s.owner_id
                    AND d.task_id=s.task_id AND d.step_key=dep.step_key AND d.status='completed')
            ))
        ORDER BY t.priority DESC,t.created_at ASC LIMIT %s"""
    for attempt in range(3):
        try:
            with _connect() as conn, conn.cursor() as cur:
                cur.execute(query,(OWNER,limit))
                return [row["id"] for row in cur.fetchall()]
        except Exception as exc:
            # PostgreSQL 40P01: deadlock_detected. Só repetimos esse erro transitório;
            # erros de permissão, schema ou conexão continuam visíveis ao worker.
            if getattr(exc,"sqlstate",None)!="40P01" or attempt==2:
                raise
            time.sleep(0.1*(attempt+1))
    return []


def list_pending_audit_tasks(limit=3):
    """Recupera missões concluídas cujo relatório final ainda não foi persistido."""
    ensure_schema()
    limit=max(1,min(5,int(limit)))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT t.id FROM alex_agent_tasks t
            WHERE t.owner_id=%s AND t.status='completed'
            AND NOT EXISTS (SELECT 1 FROM alex_agent_results r
                WHERE r.owner_id=t.owner_id AND r.task_id=t.id AND r.result_type='agent_final')
            AND NOT EXISTS (SELECT 1 FROM alex_agent_activity a
                WHERE a.owner_id=t.owner_id AND a.task_id=t.id
                AND a.action IN ('ci_waiting','review_waiting')
                AND a.created_at > NOW() - INTERVAL '15 seconds')
            ORDER BY t.updated_at ASC LIMIT %s""",(OWNER,limit))
        return [row["id"] for row in cur.fetchall()]


def recover_stale_steps():
    """Recupera claims abandonados com ordem de locks consistente (task -> step)."""
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT t.id FROM alex_agent_tasks t
            WHERE t.owner_id=%s AND t.status='running'
            AND EXISTS (SELECT 1 FROM alex_agent_steps s
                WHERE s.owner_id=t.owner_id AND s.task_id=t.id
                AND s.status='running' AND s.updated_at < NOW() - INTERVAL '5 minutes')
            ORDER BY t.updated_at FOR UPDATE SKIP LOCKED""", (OWNER,))
        task_ids=[row["id"] for row in cur.fetchall()]
        if not task_ids:
            return 0
        cur.execute("""UPDATE alex_agent_tasks SET status='approved',updated_at=NOW()
            WHERE owner_id=%s AND id=ANY(%s) AND status='running'""", (OWNER,task_ids))
        cur.execute("""UPDATE alex_agent_steps SET status='pending',updated_at=NOW()
            WHERE owner_id=%s AND task_id=ANY(%s) AND status='running'
            AND updated_at < NOW() - INTERVAL '5 minutes'""", (OWNER,task_ids))
        recovered=cur.rowcount
        if recovered:
            cur.execute("""UPDATE alex_agent_runs SET status='queued',finished_at=NULL
                WHERE owner_id=%s AND status='running' AND task_id=ANY(%s)""", (OWNER,task_ids))
        return recovered


def record_activity(task_id, actor, action, detail):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_agent_activity(task_id,owner_id,actor,action,detail)
            SELECT id,%s,%s,%s,%s FROM alex_agent_tasks WHERE owner_id=%s AND id=%s""",
            (OWNER,str(actor)[:80],str(action)[:80],str(detail)[:2000],OWNER,task_id))
        return cur.rowcount == 1


def record_agent_final(task_id, content):
    """Grava o resumo final com chave determinística para ser idempotente."""
    ensure_schema()
    content=str(content or "").strip()[:5000]
    if not content:
        raise ValueError("Resumo final vazio.")
    result_id="final-"+str(task_id)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT status FROM alex_agent_tasks WHERE owner_id=%s AND id=%s FOR UPDATE",(OWNER,task_id))
        task=cur.fetchone()
        if not task or task["status"]!="completed":
            return False
        cur.execute("""INSERT INTO alex_agent_results(id,task_id,owner_id,result_type,content)
            VALUES(%s,%s,%s,'agent_final',%s)
            ON CONFLICT(id) DO UPDATE SET content=EXCLUDED.content""",(result_id,task_id,OWNER,content))
        cur.execute("UPDATE alex_agent_tasks SET result=%s,updated_at=NOW() WHERE owner_id=%s AND id=%s",(content,OWNER,task_id))
        return True


def get_agent_profile(agent_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,name,role,personality,status,config,created_at,updated_at
            FROM alex_agents WHERE owner_id=%s AND id=%s""", (OWNER, str(agent_id)[:80]))
        return cur.fetchone()


def record_agent_message(task_id, sender, recipient, message_type, content):
    ensure_schema()
    from agent_collaboration import validate_agent_message
    item = validate_agent_message({"sender":sender,"recipient":recipient,"type":message_type,"content":content})
    message_id = str(uuid.uuid4())
    with _connect() as conn, conn.cursor() as cur:
        if task_id:
            cur.execute("SELECT id FROM alex_agent_tasks WHERE owner_id=%s AND id=%s", (OWNER,str(task_id)[:100]))
            if not cur.fetchone():
                raise ValueError("Missão não encontrada para vincular a mensagem.")
        cur.execute("""INSERT INTO alex_agent_messages
            (id,owner_id,task_id,sender_agent_id,recipient_agent_id,message_type,content)
            VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (message_id,OWNER,str(task_id)[:100] if task_id else None,item["sender"],
             item["recipient"],item["type"],item["content"]))
    return message_id


def list_agent_messages(task_id=None, limit=50):
    ensure_schema()
    limit=max(1,min(100,int(limit)))
    with _connect() as conn, conn.cursor() as cur:
        if task_id:
            cur.execute("""SELECT id,task_id,sender_agent_id,recipient_agent_id,message_type,content,created_at
                FROM alex_agent_messages WHERE owner_id=%s AND task_id=%s
                ORDER BY created_at DESC LIMIT %s""",(OWNER,str(task_id)[:100],limit))
        else:
            cur.execute("""SELECT id,task_id,sender_agent_id,recipient_agent_id,message_type,content,created_at
                FROM alex_agent_messages WHERE owner_id=%s ORDER BY created_at DESC LIMIT %s""",(OWNER,limit))
        return cur.fetchall()


def save_agent_memory(agent_id, content, category="operational", importance=3):
    ensure_schema()
    agent_id=str(agent_id)[:80]
    content=str(content or "").strip()[:2000]
    if not content or (agent_id != "shared" and not get_agent_profile(agent_id)):
        raise ValueError("Agente inexistente ou memória vazia.")
    importance=max(1,min(5,int(importance)))
    memory_id=str(uuid.uuid4())
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_agent_memory(id,owner_id,agent_id,category,content,importance)
            VALUES(%s,%s,%s,%s,%s,%s)
            ON CONFLICT(owner_id,agent_id,content) DO UPDATE SET
            category=EXCLUDED.category,importance=EXCLUDED.importance,updated_at=NOW()""",
            (memory_id,OWNER,agent_id,str(category)[:40],content,importance))
        cur.execute("SELECT id FROM alex_agent_memory WHERE owner_id=%s AND agent_id=%s AND content=%s",
            (OWNER,agent_id,content))
        return cur.fetchone()["id"]


def list_agent_memory(agent_id, query="", limit=20):
    ensure_schema()
    agent_id=str(agent_id)[:80]
    query=str(query or "").strip()[:120]
    limit=max(1,min(50,int(limit)))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,agent_id,category,content,importance,created_at,updated_at
            FROM alex_agent_memory WHERE owner_id=%s
            AND (agent_id=%s OR (%s<>'shared' AND agent_id='shared'))
            AND (%s='' OR content ILIKE %s)
            ORDER BY importance DESC,updated_at DESC LIMIT %s""",
            (OWNER,agent_id,agent_id,query,"%"+query+"%",limit))
        return cur.fetchall()


# O claim usa SELECT ... FOR UPDATE por missão e UPDATE condicional da etapa.
# Isso permite paralelismo entre missões sem permitir duas claims da mesma etapa.
def advance_task(task_id, actor="admin"):
    return _advance_task_unlocked(task_id, actor)


def heartbeat_worker(worker_id, status="running", details=None):
    """Persist worker liveness with a strict allowlist of non-sensitive metadata."""
    ensure_schema()
    worker_id = str(worker_id or "").strip()[:160]
    if not worker_id or status not in ("running", "paused", "stopped"):
        raise ValueError("Identidade ou estado do worker inválido.")
    safe_details = {}
    if isinstance(details, dict):
        for key in ("poll_seconds", "max_concurrency"):
            value = details.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                safe_details[key] = value
        if details.get("reason") is not None:
            safe_details["reason"] = str(details["reason"])[:120]
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_agent_worker_heartbeats
            (worker_id, owner_id, status, process_id, details)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            ON CONFLICT(worker_id) DO UPDATE SET
                status=EXCLUDED.status,
                process_id=EXCLUDED.process_id,
                details=EXCLUDED.details,
                started_at=CASE
                    WHEN alex_agent_worker_heartbeats.process_id <> EXCLUDED.process_id
                    THEN NOW() ELSE alex_agent_worker_heartbeats.started_at END,
                updated_at=NOW()""",
            (worker_id, OWNER, status, os.getpid(), json.dumps(safe_details, ensure_ascii=False)))
    return True


def list_worker_heartbeats(stale_after_seconds=45, limit=20):
    """List workers and distinguish live heartbeats from stale process records."""
    ensure_schema()
    stale_after_seconds = max(15, min(300, int(stale_after_seconds)))
    limit = max(1, min(50, int(limit)))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT worker_id, status, process_id, details, started_at, updated_at,
            (status <> 'stopped' AND updated_at > NOW() - (%s * INTERVAL '1 second')) AS alive
            FROM alex_agent_worker_heartbeats
            WHERE owner_id=%s
            ORDER BY updated_at DESC LIMIT %s""",
            (stale_after_seconds, OWNER, limit))
        return cur.fetchall()
