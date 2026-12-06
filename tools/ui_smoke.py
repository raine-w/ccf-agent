"""Browser QA against a temporary synthetic workspace, never a user's browser profile."""
import argparse
import json
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from ccf_agent.demo import seed
from ccf_agent.server import LocalServer
from ccf_agent.service import ResearchAgent


def main():
    args = argparse.ArgumentParser()
    args.add_argument('--channel',default='msedge')
    args.add_argument('--output',type=Path,default=Path('.qa-ui'))
    options = args.parse_args()
    options.output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        agent = ResearchAgent(Path(temporary))
        project = seed(agent)
        server = LocalServer(agent,0)
        worker = threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            with sync_playwright() as engine:
                launch = {'headless':True}
                if options.channel != 'chromium':
                    launch['channel']=options.channel
                browser = engine.chromium.launch(**launch)
                page = browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
                page.set_default_timeout(12000)
                errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(server.origin)
                expect(page.get_by_role('heading',name='科研工作台',exact=True)).to_be_visible()
                # User requested monochrome: brand and primary controls must have equal RGB channels.
                color=page.locator('.btn.primary').first.evaluate('(e)=>getComputedStyle(e).backgroundColor')
                assert color in ('rgb(34, 34, 34)','rgb(0, 0, 0)'),color
                page.screenshot(path=str(options.output/'overview.png'),full_page=True)
                page.get_by_role('button',name='项目文献 3',exact=True).click()
                expect(page.locator('.data-table tbody tr')).to_have_count(3)
                page.get_by_role('button',name='阅读',exact=True).first.click()
                expect(page.locator('.document-panel')).to_be_visible()
                page.get_by_role('button',name='选作证据',exact=True).first.click()
                expect(page.locator('#selection-label')).to_contain_text('已选择 1')
                page.get_by_role('button',name='导出材料',exact=True).click()
                expect(page.locator('#answer-markdown')).to_contain_text('阅读指令',timeout=15000)
                page.screenshot(path=str(options.output/'reader.png'),full_page=True)
                page.get_by_role('button',name='查看证据 ↗',exact=True).click()
                expect(page.locator('#modal .evidence-item')).to_have_count(1)
                page.get_by_role('button',name='关闭',exact=True).click()
                page.get_by_role('button',name='证据矩阵',exact=True).click()
                expect(page.locator('.matrix-table tbody tr')).to_have_count(3)
                page.locator('.matrix-table .table-title-button').first.click()
                page.locator('#review-form [name="method"]').fill('Edited browser fixture method')
                page.get_by_role('button',name='保存方法与证据',exact=True).click()
                expect(page.locator('.matrix-table')).to_contain_text('Edited browser fixture method')
                page.get_by_role('button',name='实验复现',exact=True).click()
                page.get_by_role('button',name='新增实验',exact=True).click()
                page.locator('#experiment-form [name="title"]').fill('Browser QA experiment')
                page.locator('#experiment-form [name="dataset"]').fill('Fixture data')
                page.get_by_role('button',name='保存实验记录',exact=True).click()
                expect(page.get_by_role('heading',name='Browser QA experiment',exact=True)).to_be_visible()
                page.get_by_role('button',name='项目笔记',exact=True).click()
                page.get_by_role('button',name='新建笔记',exact=True).first.click()
                page.locator('#note-editor').fill('# Browser note\n\nMy reproducibility hypothesis.')
                page.get_by_role('button',name='保存',exact=True).click()
                expect(page.locator('#note-status')).to_contain_text('已载入')
                assert any('Browser note' in p.read_text(encoding='utf-8') for p in agent.config.vault.rglob('*.md'))
                page.get_by_role('button',name='预览 / 编辑',exact=True).click()
                expect(page.locator('#note-preview h1')).to_have_text('Browser note')
                page.screenshot(path=str(options.output/'notes.png'),full_page=True)
                page.get_by_role('button',name='连接设置',exact=True).click()
                expect(page.locator('#settings-form')).to_be_visible()
                page.get_by_role('button',name='论文发现',exact=True).click()
                expect(page.get_by_role('heading',name='从你的研究问题出发',exact=True)).to_be_visible()
                # Mobile layout: navigation opens and the document body does not overflow horizontally.
                page.set_viewport_size({'width':390,'height':844})
                page.get_by_role('button',name='切换导航',exact=True).click()
                page.get_by_role('button',name='项目概览',exact=True).click()
                expect(page.get_by_role('heading',name='科研工作台',exact=True)).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'mobile horizontal overflow'
                page.screenshot(path=str(options.output/'mobile.png'),full_page=True)
                assert not errors,errors
                browser.close()
                result={'browser_qa':'passed','javascript_errors':errors,'viewport_desktop':[1440,1000],
                        'viewport_mobile':[390,844],'checks':['overview','monochrome','library','reader-selection',
                        'background-context','evidence','matrix-edit','experiment-create','note-save-preview','settings','discovery-empty','mobile']}
                (options.output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps(result,ensure_ascii=False))
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)


if __name__=='__main__':
    main()
