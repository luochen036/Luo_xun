"""Optional realtime friend-presence UI check against a running local test service."""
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


def register(browser, name, password):
    page = browser.new_page(viewport={'width':1280,'height':900})
    auto_close_notices(page)
    page.set_default_timeout(10000)
    page.goto(ORIGIN)
    click(page, '没有账号？创建一个')
    page.locator('.signin input').first.fill(name)
    page.locator('input[type=password]').fill(password)
    page.locator('.enter').click()
    page.locator('.identity .live').wait_for()
    return page


def set_status(page, label, text=''):
    page.locator('.identity').click()
    expect(page.locator('.status-dialog')).to_be_visible()
    page.locator('.status-dialog label').filter(has_text=label).locator('input').check()
    if label == '自定义':
        page.get_by_label('自定义状态内容').fill(text)
    page.locator('.status-dialog button.primary').click()
    expect(page.locator('.status-dialog')).not_to_be_visible()


def run(browser):
    name_a = 'online_' + secrets.token_hex(4)
    name_b = 'helper_' + secrets.token_hex(4)
    password = secrets.token_urlsafe(16)
    errors = []
    a = register(browser, name_a, password)
    b = register(browser, name_b, password)
    a.on('pageerror', lambda e: errors.append(str(e)))
    b.on('pageerror', lambda e: errors.append(str(e)))
    click(a, '＋ 好友')
    a.locator('.chat dialog input').fill(name_b)
    click(a, '搜索')
    click(a, '发送申请')
    a.locator('.chat dialog button[aria-label=关闭]').click()
    click(b, '通讯录')
    click(b, '同意')
    expect(b.locator('.friend-presence')).to_contain_text('在线')
    click(a, '通讯录')
    expect(a.locator('.entry').filter(has_text=name_b)).to_contain_text('在线')
    print('friendship and initial online status OK')

    set_status(b, '离线')
    expect(a.locator('.entry').filter(has_text=name_b)).to_contain_text('离线')
    expect(b.locator('.identity')).to_contain_text('离线')
    print('manual offline realtime OK')

    set_status(b, '自定义', '实验中，稍后回复')
    expect(a.locator('.entry').filter(has_text=name_b)).to_contain_text('实验中，稍后回复')
    expect(b.locator('.identity')).to_contain_text('实验中，稍后回复')
    print('custom status realtime OK')

    b.close()
    expect(a.locator('.entry').filter(has_text=name_b)).to_contain_text('离线', timeout=10000)
    print('disconnect offline realtime OK')

    b = browser.new_page(viewport={'width':1280,'height':900})
    auto_close_notices(b)
    b.set_default_timeout(10000)
    b.on('pageerror', lambda e: errors.append(str(e)))
    b.goto(ORIGIN)
    b.locator('.signin input').first.fill(name_b)
    b.locator('input[type=password]').fill(password)
    b.locator('.signin .enter').click()
    b.locator('.identity').wait_for()
    expect(a.locator('.entry').filter(has_text=name_b)).to_contain_text('实验中，稍后回复')
    print('reconnect restores saved custom status OK')

    set_status(b, '在线')
    expect(a.locator('.entry').filter(has_text=name_b)).to_contain_text('在线')
    set_status(a, '自定义', '写报告中')
    expect(a.locator('.identity')).to_contain_text('写报告中')
    print('back online and own custom status OK')

    a.close()
    b.close()
    assert not errors, errors


if __name__ == '__main__':
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        try:
            run(browser)
        finally:
            browser.close()
