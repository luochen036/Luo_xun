"""Optional browser check for the admin console. Needs an isolated test service and an admin account.

Set LX_ADMIN_USERNAME / LX_ADMIN_PASSWORD (and optionally LX_TEST_ORIGIN, LX_SCREENSHOT_DIR).
The script changes settings and restores the original values before finishing.
"""
import json
import os
import secrets
import sys

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get('LX_TEST_ORIGIN', 'http://127.0.0.1:8000')
ADMIN = os.environ.get('LX_ADMIN_USERNAME', '')
PASSWORD = os.environ.get('LX_ADMIN_PASSWORD', '')
SHOTS = os.environ.get('LX_SCREENSHOT_DIR', '')


def run(browser):
    errors = []
    normal_ctx = admin_ctx = None
    ap = np = None
    original = None
    try:
        admin_ctx = browser.new_context(viewport={'width': 1600, 'height': 1000})
        ap = admin_ctx.new_page()
        ap.set_default_timeout(12000)
        ap.on('pageerror', lambda error: errors.append(str(error)))
        ap.goto(f'{ORIGIN}/#/admin')
        ap.get_by_label('管理员用户名').fill(ADMIN)
        ap.get_by_label('管理员密码').fill(PASSWORD)
        ap.get_by_role('button', name='进入控制台').click()
        ap.locator('.admin-console').wait_for()
        expect(ap.locator('.live-badge')).to_have_text('实时监测中')
        print('admin login + live badge OK')
        ap.wait_for_function("Number(document.querySelector('[data-kpi=\"online\"]')?.textContent.replace(/[^0-9]/g, '')) >= 1", timeout=12000)
        for key in ('users', 'messages_today', 'files', 'spaces'):
            expect(ap.locator(f'[data-kpi="{key}"]')).not_to_have_text('—')
        first_sample = ap.locator('.panel-head small').first.inner_text()
        online_before = int(ap.locator('[data-kpi="online"]').inner_text().replace(',', ''))
        original = {name: ap.get_by_label(name).input_value() for name in ('站点名称', '系统公告', '上传上限')}
        original['开放新用户注册'] = ap.get_by_label('开放新用户注册').is_checked()
        if SHOTS:
            ap.screenshot(path=os.path.join(SHOTS, 'lx-admin-dashboard.png'), full_page=True)

        normal_ctx = browser.new_context(viewport={'width': 1280, 'height': 860})
        np = normal_ctx.new_page()
        np.set_default_timeout(12000)
        np.on('pageerror', lambda error: errors.append(str(error)))
        np.goto(f'{ORIGIN}/')
        np.get_by_role('button', name='没有账号？创建一个').click()
        np.locator('.signin input').first.fill('ui_' + secrets.token_hex(4))
        np.locator('input[type=password]').fill(secrets.token_urlsafe(16))
        np.locator('.signin .enter').click()
        np.locator('.identity').wait_for()
        expect(ap.locator('[data-kpi="online"]')).to_have_text(str(online_before + 1), timeout=12000)
        ap.wait_for_function("document.querySelector('.panel-head small')?.textContent !== " + json.dumps(first_sample), timeout=12000)
        print('real-time online count and sample refresh OK')

        ap.get_by_label('站点名称').fill('洛讯测试台')
        ap.get_by_label('系统公告').fill('自动化联调公告：今晚维护')
        ap.get_by_label('开放新用户注册').uncheck()
        ap.get_by_label('上传上限').fill('100')
        ap.get_by_role('button', name='保存设置').click()
        expect(ap.locator('.notice-pop')).to_contain_text('设置已保存并即时生效')
        ap.locator('.notice-pop .notice-close').click()
        expect(ap.locator('.audit-item').first).to_contain_text('站点名称')
        expect(ap.locator('.audit-item').first).to_contain_text('洛讯测试台')
        print('settings save + audit entry OK')

        expect(np.locator('.notice-pop')).to_contain_text('自动化联调公告')
        np.locator('.notice-pop .notice-close').click()
        expect(np.locator('.rail strong')).to_have_text('洛讯测试台')
        fresh = browser.new_context(viewport={'width': 1280, 'height': 860})
        fp = fresh.new_page()
        fp.goto(f'{ORIGIN}/')
        fp.get_by_text('管理员暂未开放新用户注册').wait_for()
        expect(fp.get_by_role('button', name='没有账号？创建一个')).to_have_count(0)
        expect(fp.locator('.cover strong')).to_contain_text('洛讯测试台')
        if SHOTS:
            ap.screenshot(path=os.path.join(SHOTS, 'lx-admin-dashboard-changed.png'), full_page=True)
        print('settings propagated to ordinary workspace and login page OK')

        np.goto(f'{ORIGIN}/#/admin')
        np.get_by_role('heading', name='需要管理员权限').wait_for()
        expect(np.locator('.admin-console')).to_have_count(0)
        print('non-admin denied OK')
        fp.close()
        fresh.close()

        ap.get_by_label('站点名称').fill(original['站点名称'])
        ap.get_by_label('系统公告').fill(original['系统公告'])
        ap.get_by_label('开放新用户注册').set_checked(original['开放新用户注册'])
        ap.get_by_label('上传上限').fill(original['上传上限'])
        ap.get_by_role('button', name='保存设置').click()
        expect(ap.locator('.notice-pop')).to_contain_text('设置已保存')
        original = None
        print('settings restored OK')
        assert not errors, errors
        print('ADMIN UI CHECK OK')
    finally:
        if original is not None and ap is not None:
            try:
                ap.get_by_label('站点名称').fill(original['站点名称'])
                ap.get_by_label('系统公告').fill(original['系统公告'])
                ap.get_by_label('开放新用户注册').set_checked(original['开放新用户注册'])
                ap.get_by_label('上传上限').fill(original['上传上限'])
                ap.get_by_role('button', name='保存设置').click()
            except Exception:
                pass


if __name__ == '__main__':
    if not ADMIN or not PASSWORD:
        print('请设置 LX_ADMIN_USERNAME 与 LX_ADMIN_PASSWORD 后重试。', file=sys.stderr)
        sys.exit(2)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        try:
            run(browser)
        finally:
            browser.close()
