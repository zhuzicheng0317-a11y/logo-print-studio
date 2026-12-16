"""End-to-end browser test with a simulated HTTPS Site and real loopback engine.
The fixed Site origin is fulfilled from the repository's frontend assets for this
automated test only; it is not a deployed-site test. No AI calls are allowed.
"""
import argparse
import json
import mimetypes
import zipfile
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
SITE='https://logo-print-studio.forgivingdell32.chatgpt.site'
def test(executable=None,port=8765,output=None):
    checks=[]
    files={'/': ROOT/'website/index.html', '/site.css': ROOT/'website/site.css',
           '/site.mjs': ROOT/'website/site.mjs','/static/project-contract.mjs':ROOT/'static/project-contract.mjs'}
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=executable,headless=True,args=['--no-sandbox','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        context=browser.new_context(accept_downloads=True,viewport={'width':1440,'height':1100})
        errors=[]; ai=[]
        def route_site(route):
            path=urlsplit(route.request.url).path
            f=files.get(path)
            if f: route.fulfill(body=f.read_bytes(),content_type='text/javascript' if f.suffix=='.mjs' else mimetypes.guess_type(f)[0])
            else: route.fulfill(status=404,body='Not found')
        def no_ai(route):
            ai.append(route.request.url);route.abort()
        context.route(SITE+'/**',route_site)
        context.route('**/ai/**',no_ai)
        context.on('page',lambda page:page.on('pageerror',lambda e:errors.append(str(e))))
        page=context.new_page()
        page.goto(SITE+'/')
        page.locator('#file').set_input_files(str(ROOT/'tests/fixtures/heart_flat.png'))
        expect(page.locator('#send')).to_be_enabled()
        page.locator('#colors').select_option('1')
        page.locator('summary').click()
        page.locator('#port').fill(str(port))
        with page.expect_popup() as event:
            page.locator('#send').click()
        local=event.value
        local.set_default_timeout(120000)
        try:
            expect(page.locator('#status')).to_contain_text('本机已载入',timeout=20000)
        except Exception:
            print('local url:',local.url, 'errors:',errors, 'local status:',local.locator('body').inner_text()[:700],flush=True)
            raise
        expect(local.locator('#original')).to_be_visible()
        expect(local.locator('#colors')).to_have_value('1')
        expect(local.locator('#apiKey')).to_have_value('')
        checks.append('actual_cross_origin_project_import')
        local.locator('#go').click()
        expect(local.locator('#save')).to_be_enabled(timeout=120000)
        expect(page.locator('#status')).to_contain_text('已回传',timeout=120000)
        expect(page.locator('#preview')).to_be_visible()
        checks.append('real_geometry_and_result_return')
        with page.expect_download() as result:
            page.locator('#model').click()
        with zipfile.ZipFile(result.value.path()) as z:
            assert z.testzip() is None and '3D/3dmodel.model' in z.namelist()
        checks.append('returned_3mf_valid_zip')
        page.locator('#width').fill('35')
        assert page.locator('#model').get_attribute('href') is None
        checks.append('stale_result_invalidated')
        with page.expect_download() as job:
            page.locator('#saveProject').click()
        path=job.value.path()
        data=json.loads(path.read_text())
        assert 'key' not in data and data['settings']['width']==35
        local.locator('#projectFile').set_input_files({'name':'logo-project.json','mimeType':'application/json','buffer':path.read_bytes()})
        expect(local.locator('#width')).to_have_value('35')
        expect(local.locator('#go')).to_be_enabled()
        expect(local.locator('#save')).to_be_disabled()
        checks.append('manual_project_fallback')
        assert not ai,ai
        assert not errors,errors
        checks.append('no_ai_requests_or_js_errors')
        browser.close()
    report={'passed':len(checks),'checks':checks,'scope':'simulated HTTPS site origin plus actual local geometry and model generation, no paid API'}
    if output:Path(output).write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--browser-executable')
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--output',default=str(ROOT/'reports/team_bridge_checks.json'))
    args=p.parse_args()
    test(args.browser_executable,args.port,args.output)
