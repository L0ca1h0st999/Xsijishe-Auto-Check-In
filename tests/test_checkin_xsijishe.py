import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock

import requests

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from checkIn_Xsijishe import (
    ConfigError,
    Xsijishe,
    XsijisheAPIError,
    get_access_mode_desc,
    main,
    normalize_base_url,
    parse_account,
    split_account_entries,
)


class FakeResponse:
    def __init__(self, text: str, status_code: int = 200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.RequestException(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.proxies = {}

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if not self.responses:
            raise RuntimeError("No more fake responses configured")
        return self.responses.pop(0)


class ParsingTests(unittest.TestCase):
    def test_split_accounts_empty_or_none(self):
        with self.assertRaises(ConfigError):
            split_account_entries(None)
        with self.assertRaises(ConfigError):
            split_account_entries("   \n   ")

    def test_split_accounts_supports_newlines_and_ampersand(self):
        entries = split_account_entries("acc1\nacc2&&acc3\r\nacc4")
        self.assertEqual(entries, ["acc1", "acc2", "acc3", "acc4"])

    def test_parse_account_key_value_format(self):
        entry = "user=老司机; cookie=SgL6_2132_saltkey=123; SgL6_2132_auth=456;"
        acc = parse_account(entry, 1)
        self.assertEqual(acc["user"], "老司机")
        self.assertIn("SgL6_2132_saltkey=123", acc["cookie"])
        self.assertIn("SgL6_2132_auth=456", acc["cookie"])

    def test_parse_account_raw_cookie_format(self):
        entry = "SgL6_2132_saltkey=abc; SgL6_2132_auth=def"
        acc = parse_account(entry, 2)
        self.assertEqual(acc["user"], "账号2")
        self.assertEqual(acc["cookie"], entry)

    def test_parse_account_inline_user(self):
        entry = "user=张三; SgL6_2132_saltkey=abc; SgL6_2132_auth=def"
        acc = parse_account(entry, 1)
        self.assertEqual(acc["user"], "张三")
        self.assertIn("SgL6_2132_auth=def", acc["cookie"])
        self.assertNotIn("user=", acc["cookie"])

    def test_parse_account_empty_raises(self):
        with self.assertRaises(ConfigError):
            parse_account("   ", 1)


class XsijisheWorkflowTests(unittest.TestCase):
    def test_not_logged_in_raises(self):
        html = """
        <html>
        <script>var discuz_uid = '0';</script>
        <a id="JD_sign" href="member.php?mod=logging&action=login"></a>
        </html>
        """
        session = FakeSession([FakeResponse(html)])
        client = Xsijishe({"user": "测试", "cookie": "dummy=1"}, session=session)
        with self.assertRaises(XsijisheAPIError) as ctx:
            client.get_sign_page()
        self.assertIn("Cookie 已失效或未登录", str(ctx.exception))

    def test_missing_formhash_raises(self):
        html = """
        <html>
        <script>var discuz_uid = '12345';</script>
        <div class="user"><a class="author">测试员</a></div>
        </html>
        """
        session = FakeSession([FakeResponse(html)])
        client = Xsijishe({"user": "测试", "cookie": "dummy=1"}, session=session)
        with self.assertRaises(XsijisheAPIError) as ctx:
            client.get_sign_page()
        self.assertIn("无法从签到页面解析到 formhash", str(ctx.exception))

    def test_already_signed_in(self):
        html = """
        <html>
        <script>var discuz_uid = '12345';</script>
        <input type="hidden" name="formhash" value="f68bd696" />
        <input type="hidden" id="lxdays" value="124" />
        <input type="hidden" id="lxlevel" value="5" />
        <input type="hidden" id="lxreward" value="10" />
        <input type="hidden" id="lxtdays" value="250" />
        <a id="JD_sign" class="btn J_chkitot J_haveread">今日已签到</a>
        <a class="author">老司机007</a>
        </html>
        """
        session = FakeSession([FakeResponse(html)])
        client = Xsijishe({"user": "账号1", "cookie": "dummy=1"}, session=session)
        result = client.do_sign()
        self.assertIn("连续签到：124 天", result)
        self.assertIn("签到等级：Lv.5", result)
        self.assertIn("积分奖励：+10", result)
        self.assertIn("总天数：250 天", result)
        self.assertIn("今日已签到，无需重复打卡", result)

    def test_not_signed_yet_signs_successfully(self):
        page_html = """
        <html>
        <script>var discuz_uid = '12345';</script>
        <input type="hidden" name="formhash" value="f68bd696" />
        <input type="hidden" id="lxdays" value="5" />
        <input type="hidden" id="lxlevel" value="2" />
        <input type="hidden" id="lxreward" value="1" />
        <input type="hidden" id="lxtdays" value="15" />
        <a id="JD_sign" class="btn J_chkitot">点击签到</a>
        <a class="author">老司机007</a>
        </html>
        """
        sign_resp_xml = """<?xml version="1.0" encoding="utf-8"?>
        <root><![CDATA[恭喜您签到成功！获得金币 +2]]></root>
        """
        updated_page_html = """
        <html>
        <script>var discuz_uid = '12345';</script>
        <input type="hidden" name="formhash" value="f68bd696" />
        <input type="hidden" id="lxdays" value="6" />
        <input type="hidden" id="lxlevel" value="2" />
        <input type="hidden" id="lxreward" value="2" />
        <input type="hidden" id="lxtdays" value="16" />
        <a id="JD_sign" class="btn J_chkitot J_haveread">今日已签到</a>
        <a class="author">老司机007</a>
        </html>
        """
        session = FakeSession([
            FakeResponse(page_html),
            FakeResponse(sign_resp_xml),
            FakeResponse(updated_page_html),
        ])
        client = Xsijishe({"user": "账号1", "cookie": "dummy=1"}, session=session)
        result = client.do_sign(wait_after_sign=0)
        self.assertIn("连续签到：6 天", result)
        self.assertIn("签到等级：Lv.2", result)
        self.assertIn("积分奖励：+2", result)
        self.assertIn("总天数：16 天", result)
        self.assertIn("签到结果：恭喜您签到成功！获得金币 +2", result)
        self.assertEqual(len(session.calls), 3)
        # Check that formhash was passed in the sign API call
        self.assertIn("formhash=f68bd696", session.calls[1][1])


    def test_parse_account_with_proxy(self):
        entry = "user=老司机; cookie=SgL6_2132_auth=123; proxy=http://127.0.0.1:7890;"
        acc = parse_account(entry, 1)
        self.assertEqual(acc["user"], "老司机")
        self.assertEqual(acc["proxy"], "http://127.0.0.1:7890")
        self.assertIn("SgL6_2132_auth=123", acc["cookie"])
        self.assertNotIn("proxy=", acc["cookie"])

    def test_parse_account_with_worker(self):
        entry = "user=老司机; cookie=SgL6_2132_auth=123; worker=https://xsijishe.workers.dev/;"
        acc = parse_account(entry, 1)
        self.assertEqual(acc["user"], "老司机")
        self.assertEqual(acc["worker"], "https://xsijishe.workers.dev/")
        self.assertIn("SgL6_2132_auth=123", acc["cookie"])
        self.assertNotIn("worker=", acc["cookie"])

    def test_clean_sign_response_with_html_noise(self):
        noisy_html = (
            "<html><body><script>var x=1;</script><div>"
            "已签到 连续125天 1202人 1197 签到成功 获得随机奖励 345车票 和 。 已累计签到 130 天。"
            "</div><script>jQuery(function(){});</script></body></html>"
        )
        msg = Xsijishe.clean_sign_response(noisy_html)
        self.assertEqual(msg, "签到成功，获得奖励：345车票 （已累计签到 130 天）")

    def test_worker_base_url_customization(self):
        client = Xsijishe({"user": "测试", "cookie": "a=1", "worker": "https://custom.workers.dev/"})
        self.assertEqual(client.base_url, "https://custom.workers.dev")
        self.assertEqual(client.sign_page_url, "https://custom.workers.dev/plugin.php?id=k_misign:sign")
        self.assertEqual(client.sign_api_url, "https://custom.workers.dev/plugin.php?id=k_misign:sign&operation=qiandao")

    def test_normalize_base_url_various_formats(self):
        self.assertEqual(
            normalize_base_url("https://xsijishe-proxy-vercel.vercel.app/k_misign-sign.html"),
            "https://xsijishe-proxy-vercel.vercel.app",
        )
        self.assertEqual(
            normalize_base_url("https://xsijishe-proxy-vercel.vercel.app/"),
            "https://xsijishe-proxy-vercel.vercel.app",
        )
        self.assertEqual(
            normalize_base_url("xsijishe-proxy-vercel.vercel.app"),
            "https://xsijishe-proxy-vercel.vercel.app",
        )
        self.assertEqual(
            normalize_base_url(""),
            "https://xsijishe.com",
        )
        self.assertEqual(
            normalize_base_url(None),
            "https://xsijishe.com",
        )

    def test_get_access_mode_desc(self):
        self.assertIn("Vercel 反向代理", get_access_mode_desc("https://demo.vercel.app"))
        self.assertIn("Cloudflare Worker 反代", get_access_mode_desc("https://demo.workers.dev"))
        self.assertIn("反向代理", get_access_mode_desc("https://proxy.custom.com"))
        self.assertIn("直连目标站点", get_access_mode_desc("https://xsijishe.com"))

    def test_parse_account_with_vercel_url(self):
        entry = "user=老司机; cookie=SgL6_2132_auth=123; vercel_url=https://xsijishe-proxy-vercel.vercel.app/k_misign-sign.html;"
        acc = parse_account(entry, 1)
        self.assertEqual(acc["user"], "老司机")
        self.assertEqual(acc["vercel_url"], "https://xsijishe-proxy-vercel.vercel.app/k_misign-sign.html")
        self.assertIn("SgL6_2132_auth=123", acc["cookie"])
        self.assertNotIn("vercel_url=", acc["cookie"])

    def test_parse_account_with_user_agent(self):
        entry = "user=老司机; cookie=SgL6_2132_auth=123; ua=Mozilla/5.0 (CustomBrowser);"
        acc = parse_account(entry, 1)
        self.assertEqual(acc["user"], "老司机")
        self.assertEqual(acc["user_agent"], "Mozilla/5.0 (CustomBrowser)")
        self.assertIn("SgL6_2132_auth=123", acc["cookie"])
        self.assertNotIn("ua=", acc["cookie"])

        client = Xsijishe(acc)
        headers = client._headers()
        self.assertEqual(headers["User-Agent"], "Mozilla/5.0 (CustomBrowser)")

    def test_proxy_environment_does_not_break_fake_session(self):
        old_proxy = os.environ.get("HTTPS_PROXY")
        try:
            os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9999"
            session = FakeSession([FakeResponse("<html></html>")])
            client = Xsijishe({"user": "测试", "cookie": "a=1"}, session=session)
            self.assertEqual(session.proxies.get("https"), "http://127.0.0.1:9999")
        finally:
            if old_proxy is not None:
                os.environ["HTTPS_PROXY"] = old_proxy
            else:
                os.environ.pop("HTTPS_PROXY", None)

    def test_parse_account_with_mode(self):
        entry = "user=老司机; cookie=SgL6_2132_auth=123; mode=browser;"
        acc = parse_account(entry, 1)
        self.assertEqual(acc["user"], "老司机")
        self.assertEqual(acc["mode"], "browser")
        self.assertIn("SgL6_2132_auth=123", acc["cookie"])
        self.assertNotIn("mode=", acc["cookie"])

    def test_browser_mode_resolution(self):
        # Default is False
        c1 = Xsijishe({"user": "测试", "cookie": "a=1"})
        self.assertFalse(c1.use_browser)

        # Account mode=browser
        c2 = Xsijishe({"user": "测试", "cookie": "a=1", "mode": "browser"})
        self.assertTrue(c2.use_browser)

        # USE_BROWSER=true env
        with unittest.mock.patch.dict(os.environ, {"USE_BROWSER": "true"}):
            c3 = Xsijishe({"user": "测试", "cookie": "a=1"})
            self.assertTrue(c3.use_browser)

            # Account mode=http overrides env
            c4 = Xsijishe({"user": "测试", "cookie": "a=1", "mode": "http"})
            self.assertFalse(c4.use_browser)

        # SIGN_MODE=browser env
        with unittest.mock.patch.dict(os.environ, {"SIGN_MODE": "browser"}):
            c5 = Xsijishe({"user": "测试", "cookie": "a=1"})
            self.assertTrue(c5.use_browser)

    def test_browser_mode_missing_playwright_raises(self):
        client = Xsijishe({"user": "测试", "cookie": "a=1", "mode": "browser"})
        with unittest.mock.patch.dict(sys.modules, {"playwright.sync_api": None}):
            with self.assertRaises(XsijisheAPIError) as ctx:
                client.do_sign_browser()
            self.assertIn("未检测到 playwright 依赖", str(ctx.exception))

    @staticmethod
    def _mock_playwright_context(mock_playwright):
        mock_sync_api = MagicMock()
        mock_sync_api.sync_playwright.return_value.__enter__.return_value = mock_playwright
        return unittest.mock.patch.dict(
            sys.modules,
            {
                "playwright": MagicMock(),
                "playwright.sync_api": mock_sync_api,
            },
        )

    def test_do_sign_browser_already_signed(self):
        client = Xsijishe({"user": "测试", "cookie": "dummy=1", "mode": "browser"})

        mock_page = MagicMock()
        mock_page.title.return_value = "签到中心"
        mock_page.content.return_value = (
            '<html><input id="lxdays" value="10" /><input id="lxlevel" value="2" />'
            '<input id="lxreward" value="5" /><input id="lxtdays" value="20" /></html>'
        )
        mock_btn_visted = MagicMock()
        mock_btn_visted.count.return_value = 1
        mock_page.locator.side_effect = lambda sel: mock_btn_visted if ".btnvisted" in sel else MagicMock(count=lambda: 0)

        mock_context = MagicMock()
        mock_context.new_page.return_value = mock_page
        mock_browser = MagicMock()
        mock_browser.new_context.return_value = mock_context
        mock_playwright = MagicMock()
        mock_playwright.chromium.launch.return_value = mock_browser

        with self._mock_playwright_context(mock_playwright):
            result = client.do_sign_browser(wait_after_sign=0)

        self.assertIn("今日已签到，无需重复打卡", result)
        self.assertIn("连续签到：10 天", result)

    def test_do_sign_browser_button_disappears_after_click(self):
        """Simulate the exact bug: #JD_sign is replaced by .btnvisted after click."""
        client = Xsijishe({"user": "测试", "cookie": "dummy=1", "mode": "browser"})

        mock_page = MagicMock()
        mock_page.title.return_value = "签到中心"
        mock_page.content.return_value = (
            '<html><input id="lxdays" value="11" /><input id="lxlevel" value="2" />'
            '<input id="lxreward" value="5" /><input id="lxtdays" value="21" /></html>'
        )

        state = {"signed": False}

        def mock_locator(selector):
            loc = MagicMock()
            if "#JD_sign" in selector and ".haveread" not in selector:
                if not state["signed"]:
                    loc.count.return_value = 1
                    btn = MagicMock()
                    def do_click(**kwargs):
                        state["signed"] = True
                    btn.click.side_effect = do_click
                    btn.inner_text.return_value = "签到"
                    btn.get_attribute.return_value = "btn"
                    loc.first = btn
                else:
                    # After click, #JD_sign is removed from DOM!
                    loc.count.return_value = 0
                    btn = MagicMock()
                    # If inner_text is called on missing element, simulate Playwright TimeoutError
                    btn.inner_text.side_effect = TimeoutError("Timeout 30000ms exceeded. waiting for locator('#JD_sign').first")
                    loc.first = btn
                return loc
            elif ".btnvisted" in selector:
                loc.count.return_value = 1 if state["signed"] else 0
                btn = MagicMock()
                btn.inner_text.return_value = "今日已签"
                loc.first = btn
                return loc
            elif "#lxdays" in selector:
                loc.count.return_value = 1
                loc.first.get_attribute.return_value = "11"
                return loc
            loc.count.return_value = 0
            return loc

        mock_page.locator.side_effect = mock_locator
        # Simulate expect_response timing out
        mock_page.expect_response.side_effect = Exception("Timeout waiting for response")

        mock_context = MagicMock()
        mock_context.new_page.return_value = mock_page
        mock_browser = MagicMock()
        mock_browser.new_context.return_value = mock_context
        mock_playwright = MagicMock()
        mock_playwright.chromium.launch.return_value = mock_browser

        with self._mock_playwright_context(mock_playwright):
            result = client.do_sign_browser(wait_after_sign=0)

        self.assertIn("签到结果：签到成功", result)
        self.assertIn("连续签到：11 天", result)

    def test_do_sign_browser_with_reward_captured(self):
        """Simulate capturing the reward message via expect_response."""
        client = Xsijishe({"user": "测试", "cookie": "dummy=1", "mode": "browser"})

        mock_page = MagicMock()
        mock_page.title.return_value = "签到中心"
        mock_page.content.return_value = (
            '<html><input id="lxdays" value="12" /><input id="lxlevel" value="2" />'
            '<input id="lxreward" value="100" /><input id="lxtdays" value="22" /></html>'
        )

        mock_jd_sign = MagicMock()
        mock_jd_sign.count.return_value = 1
        sign_btn = MagicMock()
        mock_jd_sign.first = sign_btn

        def mock_locator(selector):
            if "#JD_sign" in selector:
                return mock_jd_sign
            elif "#lxdays" in selector:
                loc = MagicMock()
                loc.count.return_value = 1
                loc.first.get_attribute.return_value = "12"
                return loc
            loc = MagicMock()
            loc.count.return_value = 0
            return loc

        mock_page.locator.side_effect = mock_locator

        # Mock expect_response context manager
        mock_resp = MagicMock()
        mock_resp.text.return_value = "签到成功 获得随机奖励 100车票 和 。 已累计签到 22 天。"
        mock_resp_info = MagicMock()
        mock_resp_info.value = mock_resp

        class MockExpectResponse:
            def __enter__(self):
                return mock_resp_info
            def __exit__(self, *args):
                pass

        mock_page.expect_response.return_value = MockExpectResponse()

        mock_context = MagicMock()
        mock_context.new_page.return_value = mock_page
        mock_browser = MagicMock()
        mock_browser.new_context.return_value = mock_context
        mock_playwright = MagicMock()
        mock_playwright.chromium.launch.return_value = mock_browser

        with self._mock_playwright_context(mock_playwright):
            result = client.do_sign_browser(wait_after_sign=0)

        self.assertIn("签到结果：签到成功，获得奖励：100车票 （已累计签到 22 天）", result)
        self.assertIn("连续签到：12 天", result)

    def test_new_ui_not_signed_with_http_500_and_totals_label(self):
        """New UI returns HTTP 500 with valid HTML and contains '今日已签' in site totals."""
        page_html = """
        <html>
        <body>
          <a class="xsj-sign-top" data-sign-state="ready" href="plugin.php?id=k_misign:sign">
            <span data-sign-label="">去签到</span>
          </a>
          <a class="nexvwmy" href="home.php?mod=space&amp;uid=847164"><span>L0ca1h0st</span></a>
          <section class="xsj-sign-card xsj-sign-hero">
            <div class="xsj-sign-info">
              <h2>L0ca1h0st</h2>
              <span data-sign-level="">称号 · 货车司机</span>
              <span data-sign-hint="" data-max="false">再连签 166 天领 +8888 车票 · 勋章</span>
              <progress data-sign-progress="" max="100" value="10"></progress>
            </div>
            <div class="xsj-sign-numbers">
              <div><b data-sign-lasted="">199</b><small>连续签到</small></div>
              <div><b data-sign-days="">204</b><small>累计签到</small></div>
              <div><b data-sign-mdays="">21</b><small>本月签到</small></div>
            </div>
            <div class="xsj-sign-action" data-sign-action="">
              <form method="post" action="plugin.php?id=k_misign:sign&amp;operation=qiandao" data-sign-form="">
                <input type="hidden" name="formhash" value="19f05342">
                <input type="hidden" name="sign_return" value="plugin.php?id=k_misign:sign">
                <button type="submit" class="xsj-sign-cta">立即签到</button>
              </form>
              <div data-sign-result="" hidden=""><span></span></div>
            </div>
          </section>
          <section class="xsj-sign-card xsj-sign-totals">
            <div><span>今日已签</span><b data-sign-today="">35945</b></div>
            <div><span>历史最高</span><b data-sign-high="">44754</b></div>
          </section>
        </body>
        </html>
        """
        json_resp = (
            '{"code":"ok","message":"签到成功","signed":true,'
            '"days":205,"lasted":200,"mdays":22,"rank":1234,"reward":288,'
            '"todayq":35946,"highestq":44754,"lastreward":288,'
            '"progress":{"label":"称号 · 货车司机","hint":"再连签 165 天领 +8888 车票 · 勋章","max":false,"percent":11}}'
        )
        session = FakeSession([
            FakeResponse(page_html, status_code=500),
            FakeResponse(json_resp, status_code=200),
        ])
        client = Xsijishe({"user": "账号1", "cookie": "dummy=1"}, session=session)
        result = client.do_sign(wait_after_sign=0)

        self.assertEqual(len(session.calls), 2)
        method, url, kwargs = session.calls[1]
        self.assertEqual(method, "POST")
        self.assertEqual(url, "https://xsijishe.com/plugin.php?id=k_misign:sign&operation=qiandao")
        self.assertEqual(kwargs["data"], "formhash=19f05342")
        self.assertEqual(
            kwargs["headers"]["Content-Type"],
            "application/x-www-form-urlencoded; charset=UTF-8",
        )
        self.assertIn("用户：账号1 (L0ca1h0st)", result)
        self.assertIn("连续签到：200 天", result)
        self.assertIn("签到等级：称号 · 货车司机", result)
        self.assertIn("积分奖励：+288", result)
        self.assertIn("总天数：205 天", result)
        self.assertIn("本月签到：22 天", result)
        self.assertIn("今日排名：第 1234 名", result)
        self.assertIn("进度提示：再连签 165 天领 +8888 车票 · 勋章", result)
        self.assertIn("签到结果：签到成功（+288 积分，今日第 1234 名，累计 205 天）", result)

    def test_new_ui_already_signed(self):
        html = """
        <html>
        <body>
          <a class="xsj-sign-top" data-sign-state="done" href="plugin.php?id=k_misign:sign">
            <span data-sign-label="">已签 · 200天</span>
          </a>
          <a href="home.php?mod=space&amp;uid=847164">L0ca1h0st</a>
          <section class="xsj-sign-card xsj-sign-hero">
            <div class="xsj-sign-info">
              <h2>L0ca1h0st</h2>
              <span data-sign-level="">称号 · 货车司机</span>
              <span data-sign-hint="" data-max="false">再连签 165 天领 +8888 车票 · 勋章</span>
            </div>
            <div class="xsj-sign-numbers">
              <div><b data-sign-lasted="">200</b><small>连续签到</small></div>
              <div><b data-sign-days="">205</b><small>累计签到</small></div>
              <div><b data-sign-mdays="">22</b><small>本月签到</small></div>
            </div>
            <div class="xsj-sign-action" data-sign-action="">
              <div data-sign-result="" class="xsj-sign-arrived">
                <span>今日已签 · 第 50 名 · +310 积分</span>
              </div>
            </div>
          </section>
          <a href="search.php?mod=forum&amp;formhash=19f05342">search</a>
        </body>
        </html>
        """
        session = FakeSession([FakeResponse(html, status_code=500)])
        client = Xsijishe({"user": "账号1", "cookie": "dummy=1"}, session=session)
        result = client.do_sign(wait_after_sign=0)
        self.assertEqual(len(session.calls), 1)
        self.assertIn("今日已签到，无需重复打卡", result)
        self.assertIn("连续签到：200 天", result)
        self.assertIn("总天数：205 天", result)
        self.assertIn("本月签到：22 天", result)
        self.assertIn("今日排名：第 50 名", result)
        self.assertIn("积分奖励：+310", result)

    def test_new_ui_http_500_real_error_raises(self):
        session = FakeSession([FakeResponse("<html>Internal Server Error</html>", status_code=500)])
        client = Xsijishe({"user": "账号1", "cookie": "dummy=1"}, session=session)
        with self.assertRaises(XsijisheAPIError) as ctx:
            client.get_sign_page()
        self.assertIn("HTTP 500", str(ctx.exception))

    def test_new_ui_json_failure_raises(self):
        page_html = """
        <html>
          <a href="home.php?mod=space&amp;uid=123">Tester</a>
          <section class="xsj-sign-hero">
            <div class="xsj-sign-info"><h2>Tester</h2></div>
            <form data-sign-form=""><input type="hidden" name="formhash" value="abcd1234"></form>
          </section>
        </html>
        """
        fail_json = '{"code":"error","message":"今日签到已关闭","signed":false,"days":1,"lasted":1,"mdays":1,"rank":0,"reward":0}'
        session = FakeSession([FakeResponse(page_html), FakeResponse(fail_json)])
        client = Xsijishe({"user": "账号1", "cookie": "dummy=1"}, session=session)
        with self.assertRaises(XsijisheAPIError) as ctx:
            client.do_sign(wait_after_sign=0)
        self.assertIn("今日签到已关闭", str(ctx.exception))

    def test_parse_sign_json_validation(self):
        self.assertIsNone(Xsijishe.parse_sign_json("not json"))
        self.assertIsNone(Xsijishe.parse_sign_json('{"code":"ok"}'))
        self.assertIsNone(
            Xsijishe.parse_sign_json(
                '{"code":"ok","message":"","signed":true,"days":true,"lasted":1,"mdays":1,"rank":1,"reward":1}'
            )
        )
        valid = Xsijishe.parse_sign_json(
            '{"code":"already","message":"已签","signed":true,"days":10,"lasted":5,"mdays":3,"rank":100,"reward":200}'
        )
        self.assertIsNotNone(valid)
        self.assertEqual(valid["code"], "already")

    def test_do_sign_browser_new_ui_json_response(self):
        client = Xsijishe({"user": "测试", "cookie": "dummy=1", "mode": "browser"})

        html_before = (
            '<html><body>'
            '<a class="xsj-sign-top" data-sign-state="ready" href="plugin.php?id=k_misign:sign">去签到</a>'
            '<section class="xsj-sign-hero">'
            '<div class="xsj-sign-info"><h2>L0ca1h0st</h2></div>'
            '<div class="xsj-sign-action" data-sign-action="">'
            '<form data-sign-form=""><input type="hidden" name="formhash" value="19f05342">'
            '<button type="submit" class="xsj-sign-cta">立即签到</button></form>'
            '</div></section>'
            '<section class="xsj-sign-totals"><div><span>今日已签</span><b data-sign-today="">35945</b></div></section>'
            '</body></html>'
        )
        mock_page = MagicMock()
        mock_page.title.return_value = "每日签到"
        mock_page.content.return_value = html_before

        mock_new_btn = MagicMock()
        mock_new_btn.count.return_value = 1
        mock_nick = MagicMock()
        mock_nick.count.return_value = 1
        mock_nick.first.inner_text.return_value = "L0ca1h0st"

        def mock_locator(selector):
            if "data-sign-form" in selector or "xsj-sign-cta" in selector:
                return mock_new_btn
            if "xsj-sign-info h2" in selector:
                return mock_nick
            loc = MagicMock()
            loc.count.return_value = 0
            return loc

        mock_page.locator.side_effect = mock_locator

        mock_resp = MagicMock()
        mock_resp.text.return_value = (
            '{"code":"ok","message":"签到成功","signed":true,'
            '"days":205,"lasted":200,"mdays":22,"rank":888,"reward":260,'
            '"todayq":35946,"highestq":44754,"lastreward":260,'
            '"progress":{"label":"称号 · 货车司机","hint":"再连签 165 天领 +8888 车票 · 勋章","max":false,"percent":11}}'
        )
        mock_resp_info = MagicMock()
        mock_resp_info.value = mock_resp

        class MockExpectResponse:
            def __enter__(self):
                return mock_resp_info

            def __exit__(self, *args):
                pass

        mock_page.expect_response.return_value = MockExpectResponse()

        mock_context = MagicMock()
        mock_context.new_page.return_value = mock_page
        mock_browser = MagicMock()
        mock_browser.new_context.return_value = mock_context
        mock_playwright = MagicMock()
        mock_playwright.chromium.launch.return_value = mock_browser

        with self._mock_playwright_context(mock_playwright):
            result = client.do_sign_browser(wait_after_sign=0)

        self.assertIn("用户：测试 (L0ca1h0st)", result)
        self.assertIn("连续签到：200 天", result)
        self.assertIn("签到等级：称号 · 货车司机", result)
        self.assertIn("积分奖励：+260", result)
        self.assertIn("总天数：205 天", result)
        self.assertIn("本月签到：22 天", result)
        self.assertIn("今日排名：第 888 名", result)
        self.assertIn("签到结果：签到成功（+260 积分，今日第 888 名，累计 205 天）", result)

    def test_new_ui_proxy_mode_uses_origin_target_headers(self):
        """HTTP mode through a reverse proxy must still send target Origin/Referer."""
        page_html = """
        <html>
          <a href="home.php?mod=space&amp;uid=123">Tester</a>
          <section class="xsj-sign-hero">
            <div class="xsj-sign-info"><h2>Tester</h2></div>
            <form data-sign-form=""><input type="hidden" name="formhash" value="abcd1234"></form>
          </section>
        </html>
        """
        ok_json = (
            '{"code":"ok","message":"签到成功","signed":true,'
            '"days":10,"lasted":5,"mdays":3,"rank":12,"reward":200,'
            '"todayq":100,"highestq":200,"lastreward":200,'
            '"progress":{"label":"称号 · 新手司机","hint":"再连签 5 天","max":false,"percent":50}}'
        )
        session = FakeSession([FakeResponse(page_html), FakeResponse(ok_json)])
        client = Xsijishe(
            {
                "user": "账号1",
                "cookie": "dummy=1",
                "vercel_url": "https://xsijishe-proxy-vercel.vercel.app",
            },
            session=session,
        )
        result = client.do_sign(wait_after_sign=0)
        self.assertIn("签到成功", result)
        _, post_url, post_kwargs = session.calls[1]
        self.assertEqual(
            post_url,
            "https://xsijishe-proxy-vercel.vercel.app/plugin.php?id=k_misign:sign&operation=qiandao",
        )
        self.assertEqual(post_kwargs["headers"]["Origin"], "https://xsijishe.com")
        self.assertEqual(
            post_kwargs["headers"]["Referer"],
            "https://xsijishe.com/plugin.php?id=k_misign:sign",
        )

    def test_rewrite_base_href_for_proxy(self):
        html = '<html><head><base href="https://xsijishe.com/" /></head></html>'
        rewritten = Xsijishe._rewrite_base_href(html, "https://xsijishe-proxy-vercel.vercel.app")
        self.assertIn(
            '<base href="https://xsijishe-proxy-vercel.vercel.app/" />',
            rewritten,
        )

    def test_sec_ch_ua_matches_custom_user_agent(self):
        client = Xsijishe(
            {
                "user": "测试",
                "cookie": "a=1",
                "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/159.0.0.0 Safari/537.36",
            }
        )
        headers = client._headers()
        self.assertIn('"Chromium";v="159"', headers["sec-ch-ua"])
        self.assertIn('"Google Chrome";v="159"', headers["sec-ch-ua"])

    def test_is_cf_challenge_page_chinese_and_english(self):
        self.assertTrue(Xsijishe._is_cf_challenge_page("请稍候…", ""))
        self.assertTrue(Xsijishe._is_cf_challenge_page("Just a moment...", ""))
        self.assertTrue(Xsijishe._is_cf_challenge_page("首页", "<div class='challenge-platform'></div>"))
        self.assertFalse(Xsijishe._is_cf_challenge_page("每日签到 - 司机社", "<html></html>"))

    def test_do_sign_browser_reports_chinese_cf_challenge(self):
        client = Xsijishe({"user": "测试", "cookie": "dummy=1", "mode": "browser"})

        mock_page = MagicMock()
        mock_page.title.return_value = "请稍候…"
        mock_page.content.return_value = "<html><title>请稍候…</title></html>"

        mock_context = MagicMock()
        mock_context.new_page.return_value = mock_page
        mock_browser = MagicMock()
        mock_browser.new_context.return_value = mock_context
        mock_playwright = MagicMock()
        mock_playwright.chromium.launch.return_value = mock_browser

        with self._mock_playwright_context(mock_playwright):
            with unittest.mock.patch("checkIn_Xsijishe.time.sleep"):
                with self.assertRaises(XsijisheAPIError) as ctx:
                    client.do_sign_browser(wait_after_sign=0)

        self.assertIn("Cloudflare 人机质询未能自动通过", str(ctx.exception))
        self.assertIn("请稍候…", str(ctx.exception))



class MainIntegrationTests(unittest.TestCase):
    def test_main_all_success(self):
        class MockClient:
            def __init__(self, account):
                self.account = account

            def do_sign(self):
                return "✅ 签到成功"

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main("user=A; cookie=123 && user=B; cookie=456", client_factory=MockClient, skip_diagnostics=True)
        self.assertEqual(code, 0)
        output = buf.getvalue()
        self.assertIn("成功 2，失败 0", output)

    def test_main_partial_failure(self):
        calls = 0

        def factory(account):
            nonlocal calls
            calls += 1
            mock = MagicMock()
            if calls == 1:
                mock.do_sign.side_effect = XsijisheAPIError("凭据已失效")
            else:
                mock.do_sign.return_value = "✅ 签到成功"
            return mock

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main("user=A; cookie=123\nuser=B; cookie=456", client_factory=factory, skip_diagnostics=True)
        self.assertEqual(code, 1)
        output = buf.getvalue()
        self.assertIn("成功 1，失败 1", output)

    def test_main_diagnostics_output(self):
        buf = io.StringIO()
        with unittest.mock.patch("checkIn_Xsijishe.check_network_connectivity") as mock_diag:
            mock_diag.return_value = {
                "access_mode": "直连目标站点 (https://xsijishe.com)",
                "local_ip": "1.1.1.1",
                "remote_ips": "104.21.85.91",
                "tcp_status": "正常 (握手延迟: 20ms)",
                "gateway_status": "HTTP 200 正常",
            }

            class MockClient:
                def __init__(self, account):
                    pass

                def do_sign(self):
                    return "✅ 签到成功"

            with redirect_stdout(buf):
                with unittest.mock.patch.dict(os.environ, {"USE_BROWSER": "true"}):
                    main("user=A; cookie=123", client_factory=MockClient, skip_diagnostics=False)
            output = buf.getvalue()
            self.assertIn("网络环境与连通性诊断", output)
            self.assertIn("无头浏览器过盾模式 (Playwright)", output)


if __name__ == "__main__":
    unittest.main()

