from __future__ import annotations

import json
import queue
import threading
from copy import deepcopy

from .arxiv import Arxiv
from .config import ResearchError
from .db import now, uid
from .service import ResearchAgent


class Jobs:
    ACTIONS = {"read", "ask", "context", "sync", "discover"}

    def __init__(self, agent: ResearchAgent):
        self.agent = agent
        self.queue = queue.Queue(maxsize=8)
        with agent.store.connect() as db:
            db.execute("UPDATE jobs SET status='failed',message='上次服务已结束，请重新发起任务。',updated=? WHERE status IN ('queued','running')", (now(),))
        self.worker = threading.Thread(target=self._work, daemon=True, name="ccf-agent-jobs")
        self.worker.start()

    def submit(self, action: str, payload: dict) -> dict:
        if action not in self.ACTIONS:
            raise ResearchError("未知任务类型。")
        project_id = payload.get("project_id", "")
        self.agent.store.project(project_id)
        if action == "ask" and not payload.get("question", "").strip():
            raise ResearchError("请输入研究问题。")
        if self.queue.full():
            raise ResearchError("任务队列已满，请等待当前任务完成。")
        job = {"id": uid(), "action": action, "project_id": project_id,
               "status": "queued", "message": "等待处理", "result": "{}", "created": now(), "updated": now()}
        with self.agent.store.connect() as db:
            db.execute("INSERT INTO jobs VALUES (:id,:action,:project_id,:status,:message,:result,:created,:updated)", job)
        self.queue.put((job["id"], action, deepcopy(payload), deepcopy(self.agent.config.data)))
        return {**job, "result": {}}

    def _update(self, job_id, status, message, result=None):
        with self.agent.store.connect() as db:
            db.execute("UPDATE jobs SET status=?,message=?,result=?,updated=? WHERE id=?",
                       (status, message, json.dumps(result or {}, ensure_ascii=False), now(), job_id))

    def _work(self):
        while True:
            item = self.queue.get()
            if item is None:
                self.queue.task_done()
                return
            job_id, action, payload, settings = item
            self._update(job_id, "running", {"sync": "正在读取 Zotero 文献和附件", "discover": "正在检索 arXiv",
                                             "context": "正在整理项目材料"}.get(action, "正在准备证据并等待模型回答"))
            try:
                agent = ResearchAgent(self.agent.config.root)
                agent.config.data = settings
                project_id = payload["project_id"]
                if action == "sync":
                    result = agent.sync(project_id)
                elif action == "discover":
                    result = Arxiv(agent.store).search(payload.get("query", ""), payload.get("category", "cs.AI"))
                else:
                    result = agent.run(project_id, question=payload.get("question", ""),
                                       paper_id=payload.get("paper_id") or None,
                                       template=payload.get("template", "reading"), context_only=action == "context",
                                       source_ids=payload.get("source_ids"))
                self._update(job_id, "completed", "已完成", result)
            except ResearchError as exc:
                self._update(job_id, "failed", str(exc))
            except OSError:
                self._update(job_id, "failed", "无法读写所选文件，请检查路径与权限。")
            except Exception:
                self._update(job_id, "failed", "任务执行失败，请检查本地服务配置与文献状态。")
            finally:
                self.queue.task_done()

    def close(self):
        try:
            self.queue.put_nowait(None)
        except queue.Full:
            pass
