"""
Peatix Authentication Module
=============================
Peatixへのログイン認証情報(Cookie/Session)を保存するスクリプト。
初回実行時、または認証期限切れ時に使用する。

Usage:
    python auth.py
"""

import os
import sys
import logging
from datetime import datetime
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

# ==========================================
# 設定
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(BASE_DIR, "state.json")
LOG_DIR = os.path.join(BASE_DIR, "log")

# ロガー設定
def setup_logger():
    """ロギングの初期化"""
    os.makedirs(LOG_DIR, exist_ok=True)
    log_file = os.path.join(LOG_DIR, f"auth_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )

def save_login_state():
    """
    Peatixにログインし、認証情報をstate.jsonに保存する。

    手順:
    1. ブラウザを起動（画面表示モード）
    2. Peatixログイン画面を開く
    3. ユーザーが手動でログイン
    4. ログイン完了後、認証情報を保存
    """
    setup_logger()
    logging.info("認証情報保存スクリプトを開始します...")

    with sync_playwright() as p:
        # ブラウザ起動（手動操作のためheadless=False）
        browser = p.chromium.launch(
            headless=False,
            args=["--start-maximized"]
        )
        context = browser.new_context(
            no_viewport=True,  # 最大化ウィンドウ対応
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        try:
            # Peatixログイン画面へ
            logging.info("Peatixログイン画面を開いています...")
            page.goto("https://peatix.com/signin", timeout=30000)
            page.wait_for_load_state("domcontentloaded")

            print("\n" + "=" * 60)
            print("【手動ログインが必要です】")
            print("=" * 60)
            print("")
            print("開いたブラウザでPeatixにログインしてください。")
            print("")
            print("ログイン方法:")
            print("  - メールアドレス + パスワード")
            print("  - Twitter/X連携")
            print("  - Facebook連携")
            print("  - Apple ID連携")
            print("")
            print("ログイン完了後（ダッシュボードが表示されたら）、")
            print("このターミナルに戻って Enter キーを押してください。")
            print("")
            print("=" * 60)

            input("\n>>> ログイン完了したら Enter を押してください: ")

            # ログイン確認
            current_url = page.url
            logging.info(f"現在のURL: {current_url}")

            if "signin" in current_url or "login" in current_url:
                logging.warning("まだログイン画面にいるようです。再度確認してください。")
                retry = input("ログインは完了しましたか？ (y/n): ")
                if retry.lower() != 'y':
                    logging.error("ログインがキャンセルされました。")
                    browser.close()
                    return False

            # ダッシュボードへのアクセス確認
            logging.info("ログイン状態を検証中...")
            page.goto("https://peatix.com/dashboard", timeout=30000)
            page.wait_for_load_state("domcontentloaded")

            if "signin" in page.url or "login" in page.url:
                logging.error("ログインに失敗しました。認証情報が保存されていません。")
                browser.close()
                return False

            # 認証情報を保存
            context.storage_state(path=STATE_FILE)
            logging.info(f"認証情報を保存しました: {STATE_FILE}")

            print("\n" + "=" * 60)
            print("認証情報の保存が完了しました！")
            print(f"保存先: {STATE_FILE}")
            print("")
            print("次回からは duplicate.py を直接実行できます。")
            print("=" * 60 + "\n")

            return True

        except PlaywrightTimeoutError as e:
            logging.error(f"タイムアウトエラー: {e}")
            return False
        except Exception as e:
            logging.error(f"予期せぬエラー: {e}")
            return False
        finally:
            browser.close()
            logging.info("ブラウザを閉じました。")


def verify_login_state():
    """
    保存済みの認証情報が有効かどうかを確認する。

    Returns:
        bool: 認証情報が有効な場合True
    """
    if not os.path.exists(STATE_FILE):
        logging.warning("state.json が見つかりません。")
        return False

    logging.info("認証情報の有効性を確認中...")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=STATE_FILE)
        page = context.new_page()

        try:
            page.goto("https://peatix.com/dashboard", timeout=30000)
            page.wait_for_load_state("domcontentloaded")

            if "signin" in page.url or "login" in page.url:
                logging.warning("認証情報が期限切れです。再ログインが必要です。")
                return False

            logging.info("認証情報は有効です。")
            return True

        except Exception as e:
            logging.error(f"認証確認中にエラー: {e}")
            return False
        finally:
            browser.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--verify":
        # 認証確認モード
        is_valid = verify_login_state()
        sys.exit(0 if is_valid else 1)
    else:
        # ログイン＆保存モード
        success = save_login_state()
        sys.exit(0 if success else 1)
