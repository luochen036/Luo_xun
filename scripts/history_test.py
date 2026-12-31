"""History view/restore, per-format export and creator-only delete, against an isolated local service.

Requires a migrated isolated service (see README) and Python Playwright with Microsoft Edge.
Run:  $env:LX_TEST_ORIGIN='http://127.0.0.1:8031'; python -X utf8 scripts/history_test.py
"""
import os
import secrets
from xml.etree import ElementTree
from zipfile import ZipFile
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


def sheet_save(page):
    page.locator('#sheet-input').press('Enter')
    expect(page.locator('.editor header [role=status]')).to_contain_text('已保存', timeout=10000)


def doc_save(page):
    page.locator('.studio > header .save').click()
    expect(page.locator('.studio > header [role=status]')).to_contain_text('已保存', timeout=10000)


def run(browser):
    names = ['hist_' + secrets.token_hex(4) for _ in range(2)]
    pages = []
    errors = []
    for name in names:
        page = browser.new_page(viewport={'width': 1280, 'height': 900})
        auto_close_notices(page)
        page.set_default_timeout(10000)
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.on('dialog', lambda dialog: dialog.accept())
        page.goto(ORIGIN)
        click(page, '没有账号？创建一个')
        page.locator('.signin input').first.fill(name)
        page.locator('input[type=password]').fill(secrets.token_urlsafe(16))
        page.locator('.enter').click()
        page.locator('.identity .live').wait_for()
        pages.append(page)
    a, b = pages
    for page in pages:
        click(page, '协作')
    a.get_by_label('新空间名称').fill('历史版本联调')
    click(a, '创建')
    a.get_by_label('邀请用户名').fill(names[1])
    click(a, '发送邀请')
    click(b, '接受邀请')

    # ---- Sheet: two revisions, view R1 snapshot, restore it, both clients converge ----
    a.get_by_label('表格标题').fill('采样表')
    click(a, '新建表格')
    expect(a.locator('.editor')).to_be_visible()
    a.locator('.grid td button').first.click()
    a.locator('#sheet-input').fill('第一版')
    sheet_save(a)
    a.locator('#sheet-input').fill('第二版')
    sheet_save(a)
    expect(a.locator('.editor header [role=status]')).to_contain_text('R2')
    b.locator('.file').filter(has_text='采样表').first.click()
    expect(b.locator('.grid')).to_contain_text('第二版')
    expect(a.locator('.editor header .danger')).to_be_visible()
    expect(b.locator('.editor header .danger')).to_have_count(0)
    a.get_by_role('button', name='历史版本', exact=True).click()
    expect(a.locator('dialog.history')).to_be_visible()
    expect(a.locator('dialog.history .vrow')).to_have_count(2)
    a.locator('dialog.history .vrow').filter(has_text='R1').get_by_role('button', name='查看', exact=True).click()
    expect(a.locator('dialog.history .vgrid')).to_contain_text('第一版')
    expect(a.locator('dialog.history .vgrid')).not_to_contain_text('第二版')
    a.locator('dialog.history').get_by_role('button', name='恢复此版本', exact=True).click()
    expect(a.locator('dialog.history')).to_have_count(0)
    expect(a.locator('.grid')).to_contain_text('第一版')
    expect(a.locator('.grid')).not_to_contain_text('第二版')
    expect(a.locator('.editor header [role=status]')).to_contain_text('R3')
    expect(b.locator('.grid')).to_contain_text('第一版')
    expect(b.locator('.grid')).not_to_contain_text('第二版')
    a.get_by_role('button', name='历史版本', exact=True).click()
    expect(a.locator('dialog.history .vrow')).to_have_count(3)
    expect(a.locator('dialog.history .vrow').first).to_contain_text('恢复自 R1')
    a.locator('dialog.history').get_by_role('button', name='关闭', exact=True).click()
    a.locator('.editor header button').first.click()  # back to space
    b.locator('.editor header button').first.click()
    print('sheet history view + restore + two-client convergence OK')

    # ---- Markdown document: versions, preview, restore, export, creator-only delete ----
    for page in pages:
        page.locator('.sections button').filter(has_text='文档与导图').click()
    a.locator('.kinds button').filter(has_text='Markdown').click()
    a.get_by_label('文档标题').fill('版本笔记')
    a.get_by_role('button', name='新建Markdown', exact=True).click()
    expect(a.locator('.studio')).to_be_visible()
    b.locator('.file').filter(has_text='版本笔记').first.click()
    expect(b.locator('.studio')).to_be_visible()
    md = a.locator('.md-workbench .cm-content')
    md.click()
    md.fill('# 第一版')
    doc_save(a)
    md.fill('# 第二版')
    doc_save(a)
    expect(b.locator('.md-preview h1')).to_have_text('第二版')
    a.get_by_role('button', name='历史版本', exact=True).click()
    expect(a.locator('dialog.versions .vrow')).to_have_count(2)
    a.locator('dialog.versions .vrow').filter(has_text='R1').get_by_role('button', name='查看', exact=True).click()
    expect(a.locator('dialog.preview .md-view h1')).to_have_text('第一版')
    a.locator('dialog.preview').get_by_role('button', name='恢复此版本', exact=True).click()
    expect(a.locator('dialog.preview')).not_to_be_visible()
    expect(a.locator('dialog.versions')).not_to_be_visible()
    expect(a.locator('.md-workbench .cm-content')).to_contain_text('# 第一版')
    expect(b.locator('.md-preview h1')).to_have_text('第一版')
    expect(a.locator('.studio > header [role=status]')).to_contain_text('R3')
    with a.expect_download() as pending:
        a.locator('.studio > header').get_by_role('button', name='导出 .md', exact=True).click()
    assert pending.value.suggested_filename.endswith('.md')
    assert '# 第一版' in pending.value.path().read_text(encoding='utf-8')
    # Non-creator has no delete button; creator deletes and the other client is evicted.
    expect(b.locator('.studio > header').get_by_role('button', name='删除', exact=True)).to_have_count(0)
    a.locator('.studio > header').get_by_role('button', name='删除', exact=True).click()
    expect(a.locator('.studio')).to_have_count(0)
    expect(b.locator('.studio')).to_have_count(0)
    expect(b.locator('.collab .notice')).to_contain_text('文档已被创建者删除')
    expect(a.locator('.file').filter(has_text='版本笔记')).to_have_count(0)
    expect(b.locator('.file').filter(has_text='版本笔记')).to_have_count(0)
    print('document versions + preview + restore + .md export + creator-only delete OK')

    # ---- Rich text export (.docx) ----
    a.locator('.kinds button').filter(has_text='富文本文档').click()
    a.get_by_label('文档标题').fill('导出报告')
    a.get_by_role('button', name='新建富文本文档', exact=True).click()
    expect(a.locator('.rich .tiptap')).to_be_visible()
    a.locator('.rich .tiptap').fill('导出验证正文')
    a.locator('.rich .tiptap').press('Control+a')
    a.get_by_role('button', name='加粗', exact=True).click()
    a.locator('.rich .tiptap').press('End')
    a.get_by_role('button', name='插入表格', exact=True).click()
    doc_save(a)
    with a.expect_download() as pending:
        a.locator('.studio > header').get_by_role('button', name='导出 Word (.docx)', exact=True).click()
    assert pending.value.suggested_filename.endswith('.docx')
    with ZipFile(pending.value.path()) as package:
        xml = ElementTree.fromstring(package.read('word/document.xml'))
        assert '导出验证正文' in ''.join(xml.itertext())
        assert xml.find('.//{*}b') is not None and xml.find('.//{*}tbl') is not None
    a.locator('.studio > header button').first.click()
    print('rich text .docx export OK')

    # ---- Mind map export (.svg) ----
    a.locator('.kinds button').filter(has_text='思维导图').click()
    a.get_by_label('文档标题').fill('导出导图')
    a.get_by_role('button', name='新建思维导图', exact=True).click()
    expect(a.locator('.mind-map')).to_be_visible()
    a.locator('.mind-node[data-node="root"]').click()
    a.get_by_label('主题文字').fill('中心主题甲')
    a.get_by_label('主题文字').press('Enter')
    a.get_by_role('button', name='子主题', exact=True).click()
    a.get_by_label('主题文字').fill('分支乙')
    a.get_by_label('主题文字').press('Enter')
    doc_save(a)
    with a.expect_download() as pending:
        a.locator('.studio > header').get_by_role('button', name='导出 .svg', exact=True).click()
    assert pending.value.suggested_filename.endswith('.svg')
    svg = pending.value.path().read_text(encoding='utf-8')
    assert svg.startswith('<svg xmlns=') and '中心主题甲' in svg and '分支乙' in svg
    a.locator('.studio > header button').first.click()
    print('mind map .svg export OK')

    for page in pages:
        click(page, '退出')
        page.locator('.signin').wait_for()
    assert not errors, errors
    print('history/export/delete checks logout OK')


if __name__ == '__main__':
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        try:
            run(browser)
        finally:
            browser.close()
