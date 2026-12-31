"""Optional multi-user document UI check against an isolated local service."""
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


def status(page):
    return page.locator('.studio header [role=status]')


def save(page):
    page.locator('.studio .save').click()
    expect(status(page)).to_contain_text('已保存', timeout=10000)


def open_doc(page, title):
    page.locator('.collab .file').filter(has_text=title).first.click()
    expect(page.locator('.studio')).to_be_visible()


def back(page):
    page.locator('.studio header button').first.click()
    expect(page.locator('.studio')).to_have_count(0)


def run(browser):
    names = ['doc_' + secrets.token_hex(4) for _ in range(3)]
    pages = []
    errors = []
    for i, name in enumerate(names):
        page = browser.new_page(viewport={'width':1280,'height':900})
        auto_close_notices(page)
        page.set_default_timeout(9000)
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.goto(ORIGIN)
        click(page, '没有账号？创建一个')
        page.locator('.signin input').first.fill(name)
        page.locator('input[type=password]').fill(secrets.token_urlsafe(16))
        page.locator('.enter').click()
        page.locator('.identity .live').wait_for()
        pages.append(page)
    a, b, c = pages
    for page in pages:
        click(page, '协作')
    a.get_by_label('新空间名称').fill('协作文档联调')
    click(a, '创建')
    for name, page in zip(names[1:], [b,c]):
        a.get_by_label('邀请用户名').fill(name)
        click(a, '发送邀请')
        click(page, '接受邀请')
    for page in pages:
        page.locator('.sections button').filter(has_text='文档与导图').click()

    # Word-like rich text.
    a.locator('.kinds button').filter(has_text='富文本文档').click()
    a.get_by_label('文档标题').fill('实验报告')
    a.get_by_role('button', name='新建富文本文档', exact=True).click()
    for page in [b,c]:
        open_doc(page, '实验报告')
    for page in pages:
        expect(page.locator('.rich .tiptap')).to_be_visible()
    a.locator('.rich .tiptap').fill('实验结论：多人协作')
    a.locator('.rich .tiptap').press('Control+a')
    a.get_by_role('button', name='加粗', exact=True).click()
    a.locator('.rich .tiptap').press('End')
    a.get_by_role('button', name='插入表格', exact=True).click()
    save(a)
    for page in pages:
        expect(page.locator('.rich .tiptap strong')).to_have_text('实验结论：多人协作')
        expect(page.locator('.rich .tiptap table')).to_be_visible()
    for page in pages:
        back(page)
    print('rich text formatting + three-user sync OK')

    # Markdown source and preview.
    a.locator('.kinds button').filter(has_text='Markdown').click()
    a.get_by_label('文档标题').fill('实验笔记')
    a.get_by_role('button', name='新建Markdown', exact=True).click()
    for page in [b,c]:
        open_doc(page, '实验笔记')
    md = a.locator('.md-workbench .cm-content')
    expect(md).to_be_visible()
    md.click()
    md.press('Control+a')
    page_editor = a.locator('.md-workbench .cm-content')
    page_editor.fill('# 实验笔记\n\n**共享结论**')
    save(a)
    for page in pages:
        expect(page.locator('.md-preview h1')).to_have_text('实验笔记')
        expect(page.locator('.md-preview strong')).to_have_text('共享结论')
    with a.expect_download() as pending:
        a.locator('.md-export').click()
    assert pending.value.suggested_filename.endswith('.md')
    assert '# 实验笔记' in pending.value.path().read_text(encoding='utf-8')
    for page in pages:
        back(page)
    print('Markdown edit + preview + three-user sync OK')

    # Mind map branch, label, style, and layout.
    a.locator('.kinds button').filter(has_text='思维导图').click()
    a.get_by_label('文档标题').fill('项目导图')
    a.get_by_role('button', name='新建思维导图', exact=True).click()
    for page in [b,c]:
        open_doc(page, '项目导图')
    for page in pages:
        expect(page.locator('.mind-map')).to_be_visible()
    a.locator('.mind-node[data-node="root"]').click()
    a.get_by_label('主题文字').fill('课程项目')
    a.get_by_label('主题文字').press('Enter')
    a.get_by_role('button', name='子主题', exact=True).click()
    a.get_by_label('主题文字').fill('需求分析')
    a.get_by_label('主题文字').press('Enter')
    save(a)
    for page in pages:
        expect(page.locator('.mind-node')).to_have_count(2)
        expect(page.locator('.mind-map')).to_contain_text('课程项目')
        expect(page.locator('.mind-map')).to_contain_text('需求分析')
    b.get_by_label('导图布局').select_option('down')
    expect(c.get_by_label('导图布局')).to_have_value('down')
    save(b)
    c.locator('.mind-node[data-node="root"]').click()
    c.get_by_role('button', name='湖蓝', exact=True).click()
    save(c)
    for page in pages:
        expect(page.locator('.mind-node[data-node="root"]')).to_have_css('background-color', 'rgb(41, 104, 150)')
    for page in pages:
        back(page)

    # Reload one participant and reopen the persisted document.
    b.reload()
    click(b, '协作')
    b.locator('.sections button').filter(has_text='文档与导图').click()
    open_doc(b, '项目导图')
    expect(b.locator('.mind-map')).to_contain_text('需求分析')
    expect(b.locator('.mind-node')).to_have_count(2)
    print('mind map editing + style/layout + persisted reload OK')
    a.locator('.kinds button').filter(has_text='富文本文档').click()
    expect(a.get_by_label('文档标题')).to_have_value('未命名富文本文档')
    a.get_by_role('button', name='新建富文本文档', exact=True).click()
    expect(a.locator('.studio h2')).to_have_text('未命名富文本文档')
    back(a)
    print('creation after returning from mind map uses a usable default title OK')
    for page in pages:
        click(page, '退出')
        page.locator('.signin').wait_for()
    assert not errors, errors
    print('three document types logout OK')


if __name__ == '__main__':
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        try:
            run(browser)
        finally:
            browser.close()
