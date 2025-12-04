"""
Peatix Event Duplication Automation
====================================
Peatixのイベント複製を自動化するスクリプト。

Usage:
    python duplicate.py [--dry-run] [--event "イベント名"]

Options:
    --dry-run   実際に複製せず、対象イベントの確認のみ行う
    --event     複製対象のイベント名（部分一致）

Requirements:
    - state.json (auth.pyで生成)
    - Playwright環境

Note:
    初回実行前に auth.py でログイン認証情報を保存すること。
"""

import os
import sys
import shutil
import logging
import argparse
import random
import time
import traceback
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import Optional
from playwright.sync_api import sync_playwright, Page, TimeoutError as PlaywrightTimeoutError


# ==========================================
# 設定クラス
# ==========================================
@dataclass
class Config:
    """自動化設定"""
    # 実行モード
    headless: bool = False  # True: 画面非表示（高速）, False: 画面表示（デバッグ用）
    dry_run: bool = False   # True: 確認のみ、False: 実際に複製

    # ターゲット情報
    group_id: str = "11860952"
    search_keyword: str = "「努力」を「仕組み」に"

    # パス設定
    base_dir: str = os.path.dirname(os.path.abspath(__file__))

    @property
    def log_dir(self) -> str:
        return os.path.join(self.base_dir, "log")

    @property
    def old_log_dir(self) -> str:
        return os.path.join(self.log_dir, "old")

    @property
    def state_file(self) -> str:
        return os.path.join(self.base_dir, "state.json")

    @property
    def image_path(self) -> str:
        return os.path.join(self.base_dir, "thumbnail", self.search_keyword, "compressed_image.jpg")

    # ブラウザ設定
    user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    # 待機時間設定（秒）
    min_wait: float = 1.0
    max_wait: float = 3.0

    # タイムアウト設定（ミリ秒）
    default_timeout: int = 30000
    navigation_timeout: int = 60000


# ==========================================
# ロガー設定
# ==========================================
def setup_logger(config: Config) -> None:
    """ロギングの初期化と古いログの退避"""
    os.makedirs(config.log_dir, exist_ok=True)
    os.makedirs(config.old_log_dir, exist_ok=True)

    # 古いログファイルを退避
    for filename in os.listdir(config.log_dir):
        file_path = os.path.join(config.log_dir, filename)
        if os.path.isfile(file_path) and filename.endswith('.log'):
            try:
                dest = os.path.join(config.old_log_dir, filename)
                shutil.move(file_path, dest)
            except Exception:
                pass

    log_file = os.path.join(config.log_dir, f"duplicate_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )


def human_like_wait(min_sec: float = 1.0, max_sec: float = 3.0) -> None:
    """人間らしいランダムな待機時間"""
    wait_time = random.uniform(min_sec, max_sec)
    time.sleep(wait_time)


# ==========================================
# 自動化クラス
# ==========================================
class PeatixAutomation:
    """Peatixイベント複製の自動化"""

    def __init__(self, config: Config):
        self.config = config
        self.playwright = None
        self.browser = None
        self.context = None
        self.page: Optional[Page] = None
        self.duplicated_url: Optional[str] = None

    def start(self) -> None:
        """ブラウザの起動と初期化"""
        logging.info("ブラウザを起動しています...")

        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(
            headless=self.config.headless,
            slow_mo=100,  # 操作間の待機時間（ms）
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"]
        )

        if not os.path.exists(self.config.state_file):
            raise FileNotFoundError(
                f"認証情報ファイルが見つかりません: {self.config.state_file}\n"
                "先に auth.py を実行してログインしてください。"
            )

        self.context = self.browser.new_context(
            storage_state=self.config.state_file,
            user_agent=self.config.user_agent,
            no_viewport=True
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(self.config.default_timeout)

        logging.info("ブラウザ起動完了")

    def stop(self) -> None:
        """ブラウザの終了"""
        if self.browser:
            self.browser.close()
            logging.info("ブラウザを閉じました")
        if self.playwright:
            self.playwright.stop()

    def check_login(self) -> None:
        """ログイン状態を確認"""
        logging.info("ログイン状態を確認中...")

        self.page.goto("https://peatix.com/dashboard", timeout=self.config.navigation_timeout)
        self.page.wait_for_load_state("domcontentloaded")

        human_like_wait(self.config.min_wait, self.config.max_wait)

        if "signin" in self.page.url or "login" in self.page.url:
            raise PermissionError(
                "ログイン有効期限切れです。\n"
                "auth.py を再実行して state.json を更新してください。"
            )

        logging.info("ログイン確認OK")

    def navigate_to_target_event(self) -> None:
        """対象イベントを探して詳細ページへ遷移"""
        logging.info(f"グループ(ID:{self.config.group_id})のイベント一覧を確認中...")

        # グループの編集中タブをクリック
        draft_tab_selector = f"a.js-draft-events-link[data-pod-id='{self.config.group_id}']"

        try:
            draft_tab = self.page.locator(draft_tab_selector)
            draft_tab.wait_for(state="visible", timeout=15000)
            draft_tab.click()
        except PlaywrightTimeoutError:
            # 代替方法: グループページに直接アクセス
            logging.warning("タブが見つかりません。グループページに直接アクセスします...")
            self.page.goto(f"https://peatix.com/group/{self.config.group_id}/events")

        human_like_wait(self.config.min_wait, self.config.max_wait)

        # イベントリストの読み込み完了を待機
        self.page.wait_for_selector(".js-hosting-events, .event-list, [class*='event']", state="visible", timeout=15000)

        # 対象イベントを検索
        logging.info(f"イベント「{self.config.search_keyword}」を検索中...")

        # 複数のセレクタパターンを試行
        target_link = None
        selectors = [
            f"a:has-text('{self.config.search_keyword}')",
            f"text={self.config.search_keyword}",
            f"[class*='event'] >> text={self.config.search_keyword}"
        ]

        for selector in selectors:
            try:
                target_link = self.page.locator(selector).first
                if target_link.is_visible(timeout=5000):
                    break
            except Exception:
                continue

        if not target_link or not target_link.is_visible():
            # スクリーンショットを撮って状況を記録
            self.capture_debug_info("event_not_found")
            raise ValueError(
                f"イベント「{self.config.search_keyword}」が見つかりませんでした。\n"
                "イベント名を確認するか、グループIDが正しいか確認してください。"
            )

        logging.info("対象イベントを発見しました")

        if self.config.dry_run:
            logging.info("[DRY RUN] イベント詳細ページへの遷移をスキップします")
            return

        target_link.click()
        self.page.wait_for_load_state("domcontentloaded")
        human_like_wait(self.config.min_wait, self.config.max_wait)

        logging.info(f"イベント詳細ページ: {self.page.url}")

    def execute_duplication(self) -> None:
        """イベントの複製を実行"""
        if self.config.dry_run:
            logging.info("[DRY RUN] 複製処理をスキップします")
            return

        logging.info("複製処理を開始します...")

        # 「その他」メニューを探す（複数のセレクタパターン）
        more_menu_selectors = [
            ".icon-more",
            ".action-menu",
            ".link-actions_link_icon",
            "[class*='more']",
            "button:has-text('その他')",
            "[aria-label*='menu']"
        ]

        more_menu = None
        for selector in more_menu_selectors:
            try:
                more_menu = self.page.locator(selector).first
                if more_menu.is_visible(timeout=3000):
                    break
            except Exception:
                continue

        if not more_menu or not more_menu.is_visible():
            self.capture_debug_info("more_menu_not_found")
            raise RuntimeError("「その他」メニューが見つかりません。UI構造が変更された可能性があります。")

        more_menu.click()
        human_like_wait(0.5, 1.0)

        # 「イベントを複製」を探す
        duplicate_selectors = [
            "text=イベントを複製",
            "text=複製",
            "[class*='duplicate']",
            "a:has-text('複製')"
        ]

        duplicate_btn = None
        for selector in duplicate_selectors:
            try:
                duplicate_btn = self.page.locator(selector).first
                if duplicate_btn.is_visible(timeout=3000):
                    break
            except Exception:
                continue

        if not duplicate_btn or not duplicate_btn.is_visible():
            self.capture_debug_info("duplicate_btn_not_found")
            raise RuntimeError("「イベントを複製」ボタンが見つかりません。権限がないか、UI構造が変更された可能性があります。")

        # ダイアログ（確認画面）を自動承認
        self.page.on("dialog", lambda dialog: dialog.accept())

        duplicate_btn.click()

        logging.info("編集画面への遷移を待機中...")

        # URL変化を待機（編集画面へのリダイレクト）
        try:
            self.page.wait_for_url("**/edit/**", timeout=30000)
        except PlaywrightTimeoutError:
            # URLパターンが異なる場合の代替待機
            self.page.wait_for_load_state("networkidle", timeout=30000)

        # 編集画面の読み込み完了を確認
        self.page.wait_for_selector("text=カバー画像, text=基本情報, [class*='edit']", state="visible", timeout=20000)

        human_like_wait(self.config.min_wait, self.config.max_wait)
        logging.info("編集画面の読み込み完了")

    def update_date(self, target_date: Optional[str] = None) -> None:
        """日付を更新"""
        if self.config.dry_run:
            logging.info("[DRY RUN] 日付更新をスキップします")
            return

        logging.info("日付を更新します...")

        # 翌日の日付（デフォルト）
        if target_date is None:
            target_date = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

        try:
            # 基本情報タブが別ならクリック
            basic_info_tab = self.page.locator("text=基本情報").first
            if basic_info_tab.is_visible():
                basic_info_tab.click(force=True)
                human_like_wait(0.5, 1.0)

            # 日付入力欄を探す（複数パターン）
            date_selectors = [
                "input[name='date']",
                "input[type='date']",
                "input[name='start_date']",
                "[class*='date'] input"
            ]

            date_input = None
            for selector in date_selectors:
                try:
                    date_input = self.page.locator(selector).first
                    if date_input.is_visible(timeout=3000):
                        break
                except Exception:
                    continue

            if date_input and date_input.is_visible():
                date_input.click()
                date_input.fill(target_date)
                logging.info(f"開始日を {target_date} に設定しました")
            else:
                logging.warning("日付入力欄が見つかりませんでした（手動確認推奨）")

        except Exception as e:
            logging.warning(f"日付更新中にエラー: {e}")

    def upload_image(self) -> None:
        """カバー画像をアップロード"""
        if self.config.dry_run:
            logging.info("[DRY RUN] 画像アップロードをスキップします")
            return

        if not os.path.exists(self.config.image_path):
            logging.warning(f"画像ファイルが見つかりません: {self.config.image_path}")
            logging.warning("画像アップロードをスキップします")
            return

        logging.info(f"画像をアップロード: {self.config.image_path}")

        try:
            # ファイル入力要素を探す
            file_input_selectors = [
                "input#event-file",
                "input[type='file']",
                "input[accept*='image']"
            ]

            file_input = None
            for selector in file_input_selectors:
                try:
                    file_input = self.page.locator(selector).first
                    if file_input.count() > 0:
                        break
                except Exception:
                    continue

            if file_input:
                file_input.set_input_files(self.config.image_path)

                # アップロード完了を待機
                human_like_wait(3.0, 5.0)
                logging.info("画像アップロード完了")
            else:
                logging.warning("ファイル入力要素が見つかりませんでした")

        except Exception as e:
            logging.warning(f"画像アップロード中にエラー: {e}")

    def save_draft(self) -> None:
        """下書きとして保存"""
        if self.config.dry_run:
            logging.info("[DRY RUN] 保存処理をスキップします")
            return

        logging.info("変更を保存します...")

        # 保存ボタンを探す
        save_selectors = [
            "text=保存して次へ",
            "text=保存",
            "button:has-text('保存')",
            "[class*='save']"
        ]

        save_btn = None
        for selector in save_selectors:
            try:
                save_btn = self.page.locator(selector).first
                if save_btn.is_visible(timeout=3000):
                    break
            except Exception:
                continue

        if save_btn and save_btn.is_visible():
            save_btn.click(force=True)
            self.page.wait_for_load_state("networkidle", timeout=30000)
            logging.info("保存完了")
        else:
            logging.warning("保存ボタンが見つかりませんでした（自動保存の可能性あり）")

        # 最終的なURLを記録
        self.duplicated_url = self.page.url
        logging.info(f"複製イベントURL: {self.duplicated_url}")

    def capture_debug_info(self, prefix: str = "debug") -> None:
        """デバッグ情報（スクリーンショットとHTML）を保存"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        try:
            screen_path = os.path.join(self.config.log_dir, f"{prefix}_{timestamp}.png")
            self.page.screenshot(path=screen_path, full_page=True)
            logging.info(f"スクリーンショット保存: {screen_path}")
        except Exception as e:
            logging.warning(f"スクリーンショット保存失敗: {e}")

        try:
            html_path = os.path.join(self.config.log_dir, f"{prefix}_{timestamp}.html")
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(self.page.content())
            logging.info(f"HTML保存: {html_path}")
        except Exception as e:
            logging.warning(f"HTML保存失敗: {e}")

    def run(self) -> Optional[str]:
        """
        メイン実行フロー

        Returns:
            str: 複製されたイベントのURL（成功時）、None（失敗時）
        """
        try:
            self.start()
            self.check_login()
            self.navigate_to_target_event()
            self.execute_duplication()
            self.update_date()
            self.upload_image()
            self.save_draft()

            if self.config.dry_run:
                logging.info("=== DRY RUN 完了 ===")
            else:
                logging.info("=== 全工程が正常に完了しました ===")

            return self.duplicated_url

        except FileNotFoundError as e:
            logging.error(f"ファイルエラー: {e}")
        except PermissionError as e:
            logging.error(f"認証エラー: {e}")
        except ValueError as e:
            logging.error(f"検索エラー: {e}")
        except RuntimeError as e:
            logging.error(f"実行エラー: {e}")
        except Exception as e:
            logging.error(f"予期せぬエラー: {e}")
            logging.error(traceback.format_exc())
            if self.page:
                self.capture_debug_info("error")

        return None

        finally:
            self.stop()


def parse_args():
    """コマンドライン引数をパース"""
    parser = argparse.ArgumentParser(
        description="Peatixイベント複製自動化スクリプト"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="実際に複製せず、対象イベントの確認のみ行う"
    )
    parser.add_argument(
        "--event",
        type=str,
        default=None,
        help="複製対象のイベント名（部分一致）"
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="ヘッドレスモード（画面非表示）で実行"
    )
    parser.add_argument(
        "--group",
        type=str,
        default=None,
        help="対象グループID"
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    # 設定を構築
    config = Config()
    config.dry_run = args.dry_run
    config.headless = args.headless

    if args.event:
        config.search_keyword = args.event
    if args.group:
        config.group_id = args.group

    # ロガー初期化
    setup_logger(config)

    logging.info("=" * 50)
    logging.info("Peatix Event Duplication Automation")
    logging.info("=" * 50)
    logging.info(f"対象グループ: {config.group_id}")
    logging.info(f"検索キーワード: {config.search_keyword}")
    logging.info(f"DRYRUNモード: {config.dry_run}")
    logging.info(f"ヘッドレス: {config.headless}")
    logging.info("=" * 50)

    # 実行
    bot = PeatixAutomation(config)
    result_url = bot.run()

    if result_url:
        print(f"\n複製完了: {result_url}")
        sys.exit(0)
    else:
        print("\n複製に失敗しました。ログを確認してください。")
        sys.exit(1)
