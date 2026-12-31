"""Optional UI integration check against a running local test instance, not cross-device evidence."""
import os
import secrets
from playwright.sync_api import sync_playwright, expect

ORIGIN = os.environ.get('LX_TEST_ORIGIN', 'http://127.0.0.1:8000')

def click(page, text):
    page.get_by_text(text, exact=True).first.click()


def auto_close_notices(page):
    page.add_init_script("""
      document.addEventListener('DOMContentLoaded', () => {
        const close = () => document.querySelector('.notice-pop .notice-close')?.click();
        new MutationObserver(close).observe(document.documentElement, { childList: true, subtree: true });
        close();
      });
    """)


def run(browser):
    names = ['ui_'+secrets.token_hex(4) for _ in range(3)]
    pages = []
    failures = []
    for i, name in enumerate(names):
        page = browser.new_page(viewport={'width': 390 if i == 1 else 1280, 'height': 820})
        auto_close_notices(page)
        page.set_default_timeout(7500)
        page.on('pageerror', lambda err: failures.append(str(err)))
        page.goto(ORIGIN)
        click(page, '没有账号？创建一个')
        page.locator('.signin input').first.fill(name)
        page.locator('input[type=password]').fill(secrets.token_urlsafe(12))
        page.locator('.enter').click()
        page.locator('.identity .live').wait_for()
        pages.append(page)
    a,b,c = pages
    for name, page in zip(names[1:], [b,c]):
        click(a, '＋ 好友')
        a.locator('.chat dialog input').fill(name)
        click(a, '搜索')
        click(a, '发送申请')
        a.locator('.chat dialog button[aria-label=关闭]').click()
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
    for page in pages:
        click(page, '← 空间')
        click(page, '共享资源')
    click(a, '新建目录')
    a.locator('.library dialog input').fill('原始数据')
    click(a, '确认新建目录')
    for page in pages:
        expect(page.locator('.library .link')).to_have_text('原始数据 ›')
    a.locator('.library input[type=file]').set_input_files({'name':'测试.txt','mimeType':'text/plain','buffer':b'hello library'})
    expect(b.locator('.library article strong')).to_have_text('测试.txt')
    b.locator('.library article:has(strong)').get_by_text('重命名', exact=True).click()
    b.locator('.library dialog input').fill('记录.txt')
    click(b, '确认重命名')
    expect(c.locator('.library article strong')).to_have_text('记录.txt')
    c.locator('.library article:has(strong)').get_by_text('移动', exact=True).click()
    c.locator('.library dialog select').select_option(index=1)
    click(c, '确认移动')
    for page in pages:
        expect(page.locator('.library article strong')).to_have_count(0)
        page.locator('.library .link').click()
        expect(page.locator('.library article strong')).to_have_text('记录.txt')
    with b.expect_download() as pending:
        b.locator('.library article').get_by_text('下载', exact=True).click()
    assert pending.value.suggested_filename == '记录.txt' and pending.value.path().read_bytes() == b'hello library'
    click(c, '删除')
    click(c, '确认删除')
    for page in pages:
        expect(page.locator('.library article')).to_have_count(0)
    print('library upload, rename, move, download, delete and live visibility OK')
    for page in [a,b]:
        page.locator('.rail button', has_text='文件').click()
    for source,target,name in [(a,b,names[1]),(b,a,names[0])]:
        source.get_by_label('接收人').select_option(label=name)
        source.locator('.files input[type=file]').first.set_input_files({'name':'sample.txt','mimeType':'text/plain','buffer':b'luoxun test'})
        click(target,'收到的文件')
        with target.expect_download() as pending:
            target.locator('.files article button', has_text='下载').first.click()
        path=pending.value.path()
        assert path.read_bytes()==b'luoxun test'
        with target.expect_file_chooser() as chooser:
            target.locator('.files article button', has_text='选取已保存文件复核').first.click()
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
