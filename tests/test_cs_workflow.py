import json
import time
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from ccf_agent.arxiv import Arxiv
from ccf_agent.config import ResearchError
from ccf_agent.jobs import Jobs
from ccf_agent.server import LocalServer
from ccf_agent.service import ResearchAgent
from test_workflow import WorkspaceCase, fake_service, make_pdf

ATOM = '''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<id>http://arxiv.org/abs/2601.00001v1</id><title>Synthetic retrieval fixture</title>
<summary>Fixture abstract only, not a real paper.</summary><published>2026-01-01T00:00:00Z</published>
<author><name>Fixture Author</name></author><category term="cs.IR"/>
</entry></feed>'''


class CSWorkflowTest(WorkspaceCase):
    def test_project_domain_and_invalid_values(self):
        p = self.agent.create_project('Systems', 'Memory budget?', area='systems', phase='reproduce', venue='User chosen venue')
        self.assertEqual(p['area'], 'systems')
        p = self.agent.update_project(p['id'], 'Systems', 'Updated', area='data', phase='writing')
        self.assertEqual((p['area'], p['phase']), ('data', 'writing'))
        with self.assertRaises(ResearchError):
            self.agent.create_project('Bad', 'Question', area='fake-ranking')

    def test_reading_status_is_per_project(self):
        paper = self.import_text()
        other = self.agent.create_project('Other', 'Another')
        self.import_text(other)
        self.agent.store.review_paper(self.project['id'], paper['id'], 'core')
        self.assertEqual(self.agent.store.paper(other['id'], paper['id'])['reading_status'], 'inbox')

    def test_matrix_support_is_validated_and_snapshotted(self):
        paper = self.import_text()
        chunk = self.agent.store.passages(self.project['id'], paper['id'])[0]
        p = self.agent.store.review_paper(self.project['id'], paper['id'], 'read',
            {'claim': 'A claim to check', 'support_id': chunk['id'], 'datasets': 'Fixture'})
        self.assertEqual(p['profile']['support']['text'], chunk['text'])
        self.agent.store.upsert_paper(self.project['id'], paper['id'], p, [{'kind':'text','text':'Changed source'}])
        self.assertEqual(self.agent.store.paper(self.project['id'],paper['id'])['profile']['support']['text'], chunk['text'])
        with self.assertRaises(ResearchError):
            self.agent.store.review_paper(self.project['id'],paper['id'],'read',{'support_id':'foreign:chunk'})

    def test_manual_selection_restricts_context_even_for_unmatched_question(self):
        paper = self.import_text(content='Evidence Alpha. ' * 500)
        chunks = self.agent.store.passages(self.project['id'],paper['id'])
        ctx = self.agent.context(self.project['id'],paper_id=paper['id'],question='unmatchedkeyword',source_ids=[chunks[-1]['id']])
        self.assertEqual(len(ctx['evidence']),1)
        self.assertEqual(ctx['coverage']['retrieval'],'manual-selection')
        self.assertEqual(ctx['evidence'][0]['id'],chunks[-1]['id'])
        with self.assertRaises(ResearchError):
            self.agent.context(self.project['id'],paper_id=paper['id'],source_ids=['foreign'])

    def test_reading_samples_end_of_long_document(self):
        paper = self.import_text(content=('Early method. '*6000)+' UNIQUE_END_LIMITATION')
        self.agent.config.data['llm']['context_chars']=4000
        ctx = self.agent.context(self.project['id'],paper_id=paper['id'],template='reproduction')
        self.assertIn('UNIQUE_END_LIMITATION',ctx['prompt'])
        self.assertIn('随机种子',ctx['question'])
        self.assertTrue(ctx['coverage']['partial'])

    def test_notes_conflict_detection_and_path_boundary(self):
        note = self.agent.save_note(self.project['id'],'# My idea')
        target = self.agent.vault.note_path(self.project,note['path'])
        target.write_text('Edited in Obsidian',encoding='utf-8')
        with self.assertRaisesRegex(ResearchError,'其他编辑器'):
            self.agent.save_note(self.project['id'],'overwrite',note['path'],note['revision'])
        self.assertEqual(target.read_text(encoding='utf-8'),'Edited in Obsidian')
        for path in ('../outside.md','Readings/protected.md','/absolute.md','Notes/../../escape.md'):
            with self.subTest(path=path), self.assertRaises(ResearchError):
                self.agent.save_note(self.project['id'],'bad',path)

    def test_tasks_and_experiments_cannot_cross_projects(self):
        other = self.agent.create_project('Other','Other question')
        task = self.agent.store.save_task(self.project['id'],'Check train/test split')
        with self.assertRaises(ResearchError):
            self.agent.store.save_task(other['id'],'Changed','done',task['id'])
        with self.assertRaises(ResearchError):
            self.agent.store.save_experiment(self.project['id'],{'title':'No result','status':'completed'})
        exp = self.agent.store.save_experiment(self.project['id'],{'title':'Measured experiment','status':'completed','result':'Manually recorded result','command':'echo RECORD_ONLY'})
        self.assertEqual(exp['command'],'echo RECORD_ONLY')
        with self.assertRaises(ResearchError):
            self.agent.store.save_experiment(other['id'],{'title':'Cross project'},exp['id'])

    def test_research_record_export_includes_matrix_and_experiment(self):
        paper = self.import_text()
        self.agent.store.review_paper(self.project['id'],paper['id'],'read',{'method':'Fixture algorithm'})
        self.agent.store.save_experiment(self.project['id'],{'title':'Reproduction run','dataset':'Fixture data'})
        output = self.agent.export_research(self.project['id'])
        text = Path(output['path']).read_text(encoding='utf-8')
        self.assertIn('Fixture algorithm',text)
        self.assertIn('Fixture data',text)

    def test_arxiv_parse_cache_collect_and_project_isolation(self):
        with fake_service(lambda p,b:(200,ATOM,{})) as (base,seen):
            client = Arxiv(self.agent.store,base+'/query')
            result = client.search('retrieval','cs.IR')
            self.assertEqual(len(result['papers']),1)
            self.assertTrue(client.search('retrieval','cs.IR')['cached'])
            self.assertEqual(len(seen),1)
            p = client.collect(self.project['id'],'2601.00001v1')
            sources = self.agent.store.passages(self.project['id'],p['id'])
            self.assertEqual({s['kind'] for s in sources},{'abstract'})
            self.assertIsNone(sources[0]['page'])
            with self.assertRaises(ResearchError):
                client.collect(self.project['id'],'unknown')
        with self.assertRaises(ResearchError):
            Arxiv.parse('<!DOCTYPE foo><feed/>')

    def test_background_jobs_success_failure_and_config_snapshot(self):
        self.import_text()
        runner = Jobs(self.agent)
        try:
            job = runner.submit('context',{'project_id':self.project['id']})
            runner.queue.join()
            result = next(j for j in self.agent.store.jobs() if j['id']==job['id'])
            self.assertEqual(result['status'],'completed')
            self.assertTrue(Path(result['result']['note_path']).exists())
            job = runner.submit('read',{'project_id':self.project['id']})
            runner.queue.join()
            result = next(j for j in self.agent.store.jobs() if j['id']==job['id'])
            self.assertEqual(result['status'],'failed')
            self.assertIn('模型名称',result['message'])
        finally:
            runner.close()
            runner.worker.join(timeout=3)

    def test_workspace_lock_prevents_concurrent_server(self):
        one = LocalServer(self.agent,0)
        try:
            with self.assertRaises(ResearchError):
                LocalServer(self.agent,0)
        finally:
            one.server_close()

    def test_document_preview_only_accepts_project_pdf(self):
        path = self.root/'fixture.pdf'
        make_pdf(path)
        paper = self.agent.import_file(self.project['id'],str(path))
        # Windows runners may spell the same temp directory as RUNNER~1 or runneradmin.
        self.assertTrue(self.agent.document_file(self.project['id'],paper['id']).samefile(path))
        other = self.agent.create_project('Other','Question')
        with self.assertRaises(ResearchError):
            self.agent.document_file(other['id'],paper['id'])


if __name__=='__main__':
    unittest.main()
