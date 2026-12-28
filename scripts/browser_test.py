"""Optional UI integration check against a running local test instance, not cross-device evidence."""
import secrets
from playwright.sync_api import sync_playwright, expect


def click(page, text):
    page.get_by_text(text, exact=True).first.click()


def run(browser):
    names = ['ui_'+secrets.token_hex(4) for _ in range(3)]
    pages = []
    failures = []
    for i, name in enumerate(names):
        page = browser.new_page(viewport={'width': 390 if i == 1 else 1280, 'height': 820})
        page.set_default_timeout(7500)
        page.on('pageerror', lambda err: failures.append(str(err)))
        page.goto('http://127.0.0.1:8000')
        click(page, '没有账号？创建一个')
        page.locator('.signin input').first.fill(name)
        page.locator('input[type=password]').fill(secrets.token_urlsafe(12))
        page.locator('.enter').click()
        page.locator('.identity .live').wait_for()
        pages.append(page)
    a,b,c = pages
    for name, page in zip(names[1:], [b,c]):
        click(a, '＋ 好友')
        a.locator('dialog input').fill(name)
        click(a, '搜索')
        click(a, '发送申请')
        a.locator('dialog button[aria-label=关闭]').click()
        page.locator('.chat nav button').last.click()
        click(page, '同意')
        page.locator('.entry').first.wait_for()
    click(a, '新建群聊')
    a.get_by_label('群聊名称').fill('联调小组')
    for name in names[1:]:
        a.get_by_label(name).check()
    click(a,'创建群聊')
    for page in [b,c]:
        page.locator('.chat nav button').first.click()
        page.locator('.chat .entry').first.click()
    for i,page in enumerate(pages):
        page.locator('textarea').fill(f'实验编号 {i}')
        page.locator('textarea').press('Enter')
    for page in pages:
        expect(page.locator('.message:not(.pending)')).to_have_count(3)
    b.reload()
    b.locator('.chat .entry').first.click()
    expect(b.locator('.message')).to_have_count(3)
    print('accounts, contacts, group, mobile viewport, reload OK')
    for page in pages:
        click(page, '协作')
    a.get_by_label('新空间名称').fill('实验室')
    click(a,'创建')
    for name,page in zip(names[1:], [b,c]):
        a.get_by_label('邀请用户名').fill(name)
        click(a,'发送邀请')
        click(page,'接受邀请')
    a.get_by_label('表格标题').fill('采样')
    click(a,'新建表格')
    for page in [b,c]:
        page.locator('.collab .file').first.click()
    for page in pages:
        page.get_by_text('参与者 3').wait_for()
    a.locator('#sheet-input').fill('样本 01')
    a.locator('#sheet-input').press('Enter')
    for page in pages:
        expect(page.locator('td button').first).to_have_text('样本 01')
    print('three-user collaboration OK')
    for page in [a,b]:
        click(page,'文件')
    for source,target,name in [(a,b,names[1]),(b,a,names[0])]:
        source.get_by_label('接收人').select_option(label=name)
        source.locator('input[type=file]').first.set_input_files({'name':'sample.txt','mimeType':'text/plain','buffer':b'luoxun test'})
        click(target,'收到的文件')
        with target.expect_download() as pending:
            click(target,'下载')
        path=pending.value.path()
        assert path.read_bytes()==b'luoxun test'
        with target.expect_file_chooser() as chooser:
            click(target,'选取已保存文件复核')
        chooser.value.set_files(path)
        target.locator('.files .completed').first.wait_for()
    print('two-way browser saves and verification OK')
    for page in pages:
        click(page,'退出')
        page.locator('.signin').wait_for()
    assert not failures, failures
    print('logout OK')


if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge', headless=True)
        try:
            run(browser)
        finally:
            browser.close()
