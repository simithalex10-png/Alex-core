"""Worker persistente do ALEX CORE. Consome a fila PostgreSQL sem depender do navegador."""
import json
import logging
import os
import signal
import socket
import threading
import time

import agent_store

LOG = logging.getLogger("alex.agent_worker")
STOP = threading.Event()
PAUSED = threading.Event()
RUNNING = threading.Event()
WORKER_ID = socket.gethostname()[:100] + ":" + str(os.getpid())
try:
    HEARTBEAT_INTERVAL = max(5, min(60, int(os.getenv("AGENT_HEARTBEAT_INTERVAL_SECONDS", "15"))))
except (TypeError, ValueError):
    HEARTBEAT_INTERVAL = 15
from agent_collaboration import AGENTS, TOOL_AGENT as DEFAULT_TOOL_AGENT, resolve_agent_id
TOOL_AGENT = {
    tool: (agent_id, AGENTS[agent_id]["name"])
    for tool, agent_id in DEFAULT_TOOL_AGENT.items()
}


def _model_review(task, step):
    """Executa revisão Gemini sob identidade e instruções do especialista responsável."""
    from servidor import remote_chat
    from agent_collaboration import agent_for_tool, build_review_messages
    spec = json.loads(step.get("detail") or "{}")
    original_agent_id = str(step.get("agent_id") or agent_for_tool(spec.get("tool", "")))
    agent_id = resolve_agent_id(original_agent_id)
    profile = agent_store.get_agent_profile(agent_id) or agent_store.get_agent_profile(original_agent_id) or {}
    memories = agent_store.list_agent_memory(agent_id, step.get("title", ""), 5)
    if original_agent_id != agent_id:
        memories.extend(agent_store.list_agent_memory(original_agent_id, step.get("title", ""), 5))
    messages = build_review_messages(agent_id, task, step, profile, memories[:5])
    answer, model = remote_chat("gemini", messages)
    review = answer[:1200]
    agent_store.record_agent_message(
        task.get("id"), agent_id, "frieren", "review",
        "Revisão do especialista " + agent_id + ": " + review
    )
    return review, model

def _final_report(task):
    """Monta o relatório a partir das evidências persistidas, sem chamada externa."""
    evidence = []
    for step in task.get("steps", []):
        if step.get("status") == "completed":
            evidence.append({
                "step": str(step.get("title") or "Etapa concluída")[:180],
                "output": str(step.get("result") or "").strip()[:1200],
            })

    title = str(task.get("title") or "Missão").strip()[:180]
    objective = str(task.get("description") or "").strip()[:1200]
    lines = [
        "# Relatório final: " + title,
        "",
        "## Objetivo",
        objective or "Objetivo não informado.",
        "",
        "## Evidências concluídas",
    ]
    if evidence:
        for item in evidence:
            lines.extend([
                "",
                "### " + item["step"],
                item["output"] or "Etapa concluída sem saída textual registrada.",
            ])
    else:
        lines.append("Nenhuma evidência de etapa concluída foi registrada.")

    lines.extend([
        "",
        "## Limitações",
        "Relatório montado localmente a partir dos resultados persistidos. "
        "A revisão independente continua sendo a responsável pela decisão de conclusão. "
        "Itens sem evidência não são considerados realizados.",
    ])
    return "\n".join(lines)[:5000], "ALEX CORE (local)"


def _pull_request_ci_gate(task):
    """Require live CI success on every branch opened by this mission before audit completion."""
    branches = []
    for step in task.get("steps", []):
        try:
            spec = json.loads(step.get("detail") or "{}")
        except (TypeError, ValueError):
            continue
        if spec.get("tool") == "github_open_pull_request":
            branches.append(str((spec.get("arguments") or {}).get("head") or ""))
    for branch in branches:
        if not branch:
            return "blocked", "O PR não registrou uma branch verificável."
        checked = False
        for step in task.get("steps", []):
            if step.get("status") != "completed":
                continue
            try:
                spec = json.loads(step.get("detail") or "{}")
            except (TypeError, ValueError):
                continue
            args = spec.get("arguments") if isinstance(spec.get("arguments"), dict) else {}
            if spec.get("tool") == "github_check_ci" and args.get("branch_name") == branch:
                checked = True
                break
        if not checked:
            return "blocked", "O plano abriu PR sem consultar o CI da branch " + branch + "."
        try:
            from agent_tools import github_check_ci
            latest = github_check_ci(branch_name=branch)
            overall = str(latest.get("overall") or "invalid")
        except Exception as exc:
            return "pending", "Não foi possível atualizar o CI da branch " + branch + " (" + type(exc).__name__ + ")."
        if overall == "pending":
            return "pending", "CI da branch " + branch + " continua em execução."
        if overall != "success":
            return "blocked", "CI da branch " + branch + " não foi aprovado (estado: " + overall + ")."
    return "approved", ""

def _audit_and_finish(task):
    """Auditoria Gemini obrigatória antes de consolidar ou replanejar uma missão."""
    from servidor import remote_chat
    from agent_autonomy import build_audit_messages, parse_audit_decision, build_replan_messages, validate_replan_payload
    task_id=task["id"]
    cycle=int(task.get("autonomy_cycle") or 0)
    ci_state, ci_reason = _pull_request_ci_gate(task)
    if ci_state == "pending":
        agent_store.record_activity(task_id, "frieren", "ci_waiting", ci_reason)
        return {"status":"waiting_ci","reason":"ci_pending"}
    if ci_state == "blocked":
        agent_store.hold_task_for_audit(task_id, ci_reason)
        agent_store.record_activity(task_id, "frieren", "ci_not_approved", ci_reason)
        return {"status":"paused","reason":"ci_not_approved"}
    existing=agent_store.list_agent_reviews(task_id,100)
    # Uma missão paralela só pode ser auditada depois que cada etapa concluída
    # tiver uma revisão especializada persistida. Se uma revisão falhou durante
    # a execução, a fila de auditoria tenta recuperá-la antes do veredito final.
    reviewed_keys = {
        str(r.get("step_key") or "") for r in existing
        if r.get("review_type") == "step"
    }
    for completed_step in task.get("steps", []):
        if completed_step.get("status") != "completed":
            continue
        step_key = str(completed_step.get("step_key") or "")
        if not step_key or step_key in reviewed_keys:
            continue
        try:
            review, model = _model_review(task, completed_step)
            spec = json.loads(completed_step.get("detail") or "{}")
            from agent_collaboration import agent_for_tool, AGENTS, resolve_agent_id
            reviewer_id = resolve_agent_id(str(
                completed_step.get("agent_id") or agent_for_tool(spec.get("tool", ""))
            ))
            agent_store.record_agent_review(
                task_id, int(task.get("autonomy_cycle") or 0), step_key,
                reviewer_id, "step", "reviewed", {"review": review, "model": model}
            )
            agent_store.record_activity(
                task_id, AGENTS[reviewer_id]["name"], "step_reviewed",
                "Modelo " + model + ": " + review
            )
        except Exception as exc:
            agent_store.record_activity(
                task_id, "frieren", "review_waiting",
                "A auditoria aguarda revisão da etapa " + step_key + ": " + type(exc).__name__
            )
            return {"status": "waiting_reviews", "reason": "step_review_unavailable"}
    existing = agent_store.list_agent_reviews(task_id, 100)
    reviewed_keys = {
        str(r.get("step_key") or "") for r in existing
        if r.get("review_type") == "step"
    }
    missing_reviews = [
        str(step.get("step_key") or "") for step in task.get("steps", [])
        if step.get("status") == "completed"
        and str(step.get("step_key") or "") not in reviewed_keys
    ]
    if missing_reviews:
        agent_store.record_activity(
            task_id, "frieren", "review_waiting",
            "Revisões especializadas ainda não persistidas: " + ", ".join(missing_reviews[:10])
        )
        return {"status": "waiting_reviews", "reason": "step_reviews_incomplete"}
    prior=next((r for r in existing if int(r.get("cycle") or 0)==cycle and r.get("review_type")=="audit"),None)
    try:
        if prior:
            audit=prior.get("content") or {}
            if isinstance(audit,str):
                audit=json.loads(audit)
            audit_model=str(audit.get("model") or "Gemini (veredito persistido)")
        else:
            audit_raw,audit_model=remote_chat("gemini",build_audit_messages(task))
            completed_keys=[str(s.get("step_key") or "") for s in task.get("steps",[]) if s.get("status")=="completed"]
            audit=parse_audit_decision(audit_raw,completed_keys)
            agent_store.record_agent_review(task_id,cycle,"__mission__","security","audit",audit["decision"],{**audit,"model":audit_model})
            agent_store.record_agent_message(task_id,"security","frieren","review",
                "Auditoria do ciclo "+str(cycle)+": "+json.dumps(audit,ensure_ascii=False)[:3000])
            agent_store.record_activity(task_id,"security","mission_audited",
                "Modelo "+audit_model+"; decisão "+audit["decision"]+": "+audit["reason"])
    except Exception as exc:
        agent_store.hold_task_for_audit(task_id,"Auditoria independente indisponível ou inválida: "+type(exc).__name__)
        agent_store.record_activity(task_id,"frieren","audit_unavailable",
            "Missão retida; nenhuma conclusão foi declarada. Erro: "+type(exc).__name__)
        return {"status":"paused","reason":"audit_unavailable"}
    decision=audit["decision"]
    if decision=="complete":
        try:
            report,model=_final_report(task)
            if agent_store.record_agent_final(task_id,report):
                agent_store.record_activity(task_id,"frieren","mission_reported",
                    "Auditoria aprovada; relatório consolidado com evidências usando "+model+".")
            return {"status":"completed","audit":"approved"}
        except Exception as exc:
            agent_store.record_activity(task_id,"frieren","final_report_unavailable",
                "Auditoria aprovada, mas relatório final indisponível: "+type(exc).__name__)
            return {"status":"completed","audit":"approved","report":"unavailable"}
    if decision=="replan":
        try:
            raw,model=remote_chat("gemini",build_replan_messages(task,audit))
            steps=validate_replan_payload(raw)
            if not steps:
                agent_store.hold_task_for_audit(task_id,"Frieren não encontrou subtarefas seguras para resolver as lacunas.")
                return {"status":"paused","reason":"no_safe_replan"}
            outcome=agent_store.append_replan(task_id,steps,audit["reason"],max_cycles=3)
            agent_store.record_agent_message(task_id,"frieren","security","handoff",
                "Novo plano do ciclo "+str(outcome["cycle"])+" usando "+model+": "+str(outcome["added"])+" subtarefas.")
            return {"status":"approved","replanned":outcome}
        except Exception as exc:
            agent_store.hold_task_for_audit(task_id,"Replanejamento não pôde ser validado: "+type(exc).__name__)
            agent_store.record_activity(task_id,"frieren","replan_unavailable",
                "Missão retida; não foram criadas subtarefas sem validação. Erro: "+type(exc).__name__)
            return {"status":"paused","reason":"replan_unavailable"}
    if decision=="awaiting_evidence":
        agent_store.hold_task_for_audit(task_id,audit["reason"])
        return {"status":"paused","reason":"awaiting_evidence"}
    agent_store.reject_task_after_audit(task_id,audit["reason"])
    return {"status":"failed","reason":"auditor_rejected"}


def process_task_once(task_id):
    """Executa uma etapa e exige auditoria independente antes da conclusão."""
    task=agent_store.advance_task(task_id,actor="frieren")
    if not task:
        return {"status":"missing"}
    completed=[step for step in task.get("steps",[]) if step.get("status")=="completed"]
    executed_key = task.get("executed_step_key")
    step = next((item for item in completed if item.get("step_key") == executed_key), None) if executed_key else (completed[-1] if completed else None)
    if step:
        reviews=agent_store.list_agent_reviews(task_id,100)
        already=any(r.get("review_type")=="step" and r.get("step_key")==step.get("step_key") for r in reviews)
        if not already:
            try:
                review,model=_model_review(task,step)
                spec=json.loads(step.get("detail") or "{}")
                from agent_collaboration import agent_for_tool, AGENTS, resolve_agent_id
                agent_id = resolve_agent_id(str(step.get("agent_id") or agent_for_tool(spec.get("tool", ""))))
                agent_store.record_agent_review(task_id, int(task.get("autonomy_cycle") or 0),
                    str(step.get("step_key") or ""), agent_id, "step", "reviewed",
                    {"review": review, "model": model})
                agent_store.record_activity(task_id, AGENTS[agent_id]["name"],
                    "step_reviewed", "Modelo " + model + ": " + review)
            except Exception as exc:
                agent_store.record_activity(task_id,"frieren","review_unavailable",
                    "Etapa executada; revisão do especialista indisponível: "+type(exc).__name__)
    if task.get("status")=="completed":
        return _audit_and_finish(task)
    return {"status":task.get("status"),"progress":task.get("progress",0)}


def process_audit_once(task_id):
    """Retoma aplicação de vereditos persistidos após reinicialização do worker."""
    task=agent_store.get_task(task_id)
    if not task or task.get("status")!="completed":
        return {"status":"missing_or_not_completed"}
    return _audit_and_finish(task)


def run_worker(poll_seconds=None):
    from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
    poll = float(poll_seconds if poll_seconds is not None else os.getenv("AGENT_WORKER_POLL_SECONDS", "3"))
    poll = max(1.0, min(30.0, poll))
    # Render Free permanece conservador por padrão. Em planos/ambientes compatíveis,
    # a concorrência por missão pode ser habilitada explicitamente via ambiente.
    concurrency = max(1, min(2, int(os.getenv("AGENT_MAX_CONCURRENCY", "1"))))
    max_parallel_steps_per_task = max(
        1, min(concurrency, int(os.getenv("AGENT_MAX_PARALLEL_STEPS_PER_TASK", str(concurrency))))
    )
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    in_flight = {}
    schema_ready_logged = False
    RUNNING.set()
    last_heartbeat = 0.0
    LOG.info("ALEX CORE worker iniciado; intervalo %.1fs; concorrência %d; identidade %s", poll, concurrency, WORKER_ID)
    try:
        with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="alex-agent") as pool:
            while not STOP.is_set():
                try:
                    now = time.monotonic()
                    if now - last_heartbeat >= HEARTBEAT_INTERVAL:
                        try:
                            agent_store.heartbeat_worker(
                                WORKER_ID, "paused" if PAUSED.is_set() else "running",
                                {"poll_seconds": poll, "max_concurrency": concurrency},
                            )
                            last_heartbeat = now
                        except Exception as heartbeat_error:
                            LOG.warning("Heartbeat do worker indisponível (%s)", type(heartbeat_error).__name__)
                    finished = [future for future in in_flight if future.done()]
                    for future in finished:
                        task_id = in_flight.pop(future)
                        try:
                            LOG.info("Missão %s: %s", task_id, future.result())
                        except Exception as exc:
                            LOG.exception("Falha ao processar missão %s (%s)", task_id, type(exc).__name__)
                    if PAUSED.is_set():
                        STOP.wait(0.5)
                        continue
                    recovered = agent_store.recover_stale_steps()
                    if not schema_ready_logged:
                        LOG.info("PostgreSQL acessível; schema multiagente validado; %d etapa(s) recuperadas", recovered)
                        schema_ready_logged = True
                    slots = concurrency - len(in_flight)
                    if slots > 0 and not STOP.is_set():
                        active_counts = {}
                        for active_task_id in in_flight.values():
                            active_counts[active_task_id] = active_counts.get(active_task_id, 0) + 1
                        # Consulta novamente após cada claim: uma missão pode fornecer várias
                        # etapas independentes, limitadas pela concorrência configurada.
                        while slots > 0 and not STOP.is_set():
                            candidates = agent_store.list_runnable_tasks(limit=5)
                            scheduled = False
                            for task_id in candidates:
                                if active_counts.get(task_id, 0) >= max_parallel_steps_per_task:
                                    continue
                                in_flight[pool.submit(process_task_once, task_id)] = task_id
                                active_counts[task_id] = active_counts.get(task_id, 0) + 1
                                slots -= 1
                                scheduled = True
                                break
                            if not scheduled:
                                break
                        if slots > 0 and not STOP.is_set():
                            for task_id in agent_store.list_pending_audit_tasks(limit=3):
                                if slots <= 0:
                                    break
                                if active_counts.get(task_id, 0):
                                    continue
                                in_flight[pool.submit(process_audit_once, task_id)] = task_id
                                active_counts[task_id] = 1
                                slots -= 1
                    if not in_flight:
                        STOP.wait(poll)
                    else:
                        wait(tuple(in_flight), timeout=min(poll, 0.5), return_when=FIRST_COMPLETED)
                except Exception as exc:
                    LOG.exception("Falha ao consultar fila (%s)", type(exc).__name__)
                    STOP.wait(min(15.0, poll * 2))
            if in_flight:
                wait(tuple(in_flight), timeout=25)
    finally:
        try:
            agent_store.heartbeat_worker(WORKER_ID, "stopped", {"reason": "graceful_shutdown"})
        except Exception as heartbeat_error:
            LOG.warning("Não foi possível persistir encerramento do worker (%s)", type(heartbeat_error).__name__)
        RUNNING.clear()
        LOG.info("ALEX CORE worker encerrado de forma controlada.")


def _handle_signal(signum, _frame):
    LOG.info("Sinal %s recebido; encerrando após a etapa atual.", signum)
    STOP.set()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    run_worker()
